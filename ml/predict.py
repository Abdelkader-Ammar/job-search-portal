"""Inference interface and CLI for classifying job offers with the trained model."""

import argparse
import json
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile

import joblib
import numpy as np
import pandas as pd
from scipy.sparse import hstack

from ml.features import clean_frame


ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT / "models"
WINNER_JSON = MODELS_DIR / "winner.json"
DEFAULT_MODEL = MODELS_DIR / "classifier_bundle.joblib"
DEFAULT_INPUT = ROOT / "data" / "processed" / "jobs.csv"
DEFAULT_OUTPUT = ROOT / "data" / "processed" / "jobs_classified.csv"
DEFAULT_THRESHOLD = 0.60


def _resolve_model_path(model_path: Path | None) -> Path:
    if model_path is not None:
        return model_path
    if WINNER_JSON.exists():
        meta = json.loads(WINNER_JSON.read_text(encoding="utf-8"))
        candidate = MODELS_DIR / meta["path"]
        if candidate.exists():
            return candidate
    if DEFAULT_MODEL.exists():
        return DEFAULT_MODEL
    return MODELS_DIR / "sklearn_classifier.joblib"


@lru_cache(maxsize=2)
def _load_e5(model_name: str):
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(model_name, device="cpu")


@lru_cache(maxsize=2)
def load_model(model_path: Path | None = None):
    resolved = _resolve_model_path(model_path)
    if not resolved.exists():
        raise FileNotFoundError(f"Trained model not found at {resolved}.")
    return joblib.load(resolved)


def _predict_bundle(bundle: dict, features: pd.DataFrame):
    cleaned = clean_frame(features)
    st = _load_e5(bundle["e5_model"])
    texts = [
        f"passage: Titre: {t} | Description: {d}"
        for t, d in zip(cleaned["title"], cleaned["description"])
    ]
    emb = np.asarray(
        st.encode(texts, batch_size=32, show_progress_bar=False, normalize_embeddings=True),
        dtype=np.float32,
    )
    if bundle.get("tfidf") is not None:
        X = hstack([bundle["tfidf"].transform(cleaned), emb]).tocsr()
    else:
        X = emb

    clf = bundle["clf"]
    preds = clf.predict(X)
    probs = clf.predict_proba(X)
    confs = probs.max(axis=1)
    return preds, confs


def predict_with_confidence(
    df: pd.DataFrame,
    *,
    model_path: Path | None = None,
    threshold: float = DEFAULT_THRESHOLD,
) -> pd.DataFrame:
    """Return a DataFrame with category, confidence, and low_confidence for each row in df."""
    if df.empty:
        return pd.DataFrame(columns=["category", "confidence", "low_confidence"])

    artifact = load_model(model_path)
    features = pd.DataFrame({
        "title": df["title"].fillna("").astype(str),
        "description": df["description"].fillna("").astype(str),
    })

    if isinstance(artifact, dict) and artifact.get("type") == "e5_logreg":
        preds, confs = _predict_bundle(artifact, features)
    else:
        preds = artifact.predict(features)
        if hasattr(artifact, "predict_proba"):
            confs = artifact.predict_proba(features).max(axis=1)
        elif hasattr(artifact, "decision_function"):
            scores = artifact.decision_function(features)
            exp_s = np.exp(scores - scores.max(axis=1, keepdims=True))
            confs = (exp_s / exp_s.sum(axis=1, keepdims=True)).max(axis=1)
        else:
            confs = np.ones(len(preds), dtype=float)

    return pd.DataFrame({
        "category": list(preds),
        "confidence": np.round(confs, 4),
        "low_confidence": confs < threshold,
    }, index=df.index)


def predict(df: pd.DataFrame, *, model_path: Path | None = None) -> list[str]:
    """Return one predicted category string per input row in order."""
    return predict_with_confidence(df, model_path=model_path)["category"].tolist()


def _atomic_to_csv(df: pd.DataFrame, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=output_path.parent, delete=False
        ) as f:
            tmp_path = Path(f.name)
            df.to_csv(f, index=False)
        tmp_path.replace(output_path)
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--model", type=Path, default=None)
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    parser.add_argument("--include-confidence", action="store_true",
                        help="Include confidence and low_confidence columns in the output CSV.")
    args = parser.parse_args()

    df = pd.read_csv(args.input, dtype=str, keep_default_na=False)
    res = predict_with_confidence(df, model_path=args.model, threshold=args.threshold)
    out = df.copy()
    out["category"] = res["category"]
    if args.include_confidence:
        out["confidence"] = res["confidence"]
        out["low_confidence"] = res["low_confidence"]

    _atomic_to_csv(out, args.output)
    low_n = int(res["low_confidence"].sum())
    print(f"Classified {len(out)} offers -> {args.output} "
          f"(low_confidence < {args.threshold:.2f}: {low_n}, {low_n / max(1, len(out)):.1%})")


if __name__ == "__main__":
    main()
