"""Live pipeline for the portal: refresh offers, classify only the new ones, log arrivals.

    python pipeline.py               # one run: scrape new offers + classify + sync
    python pipeline.py --loop 45     # repeat every 45 minutes
    python pipeline.py --no-refresh  # classify / sync only (no network)

Outputs:
    data/processed/jobs_classified.csv  jobs.csv columns + category, confidence, low_confidence
    data/live/arrivals.json             {"seq": n, "items": [{seq, id, arrived_at, probs}]}
"""
import argparse
import contextlib
import io
import json
import os
import re
import sys
import time
import warnings
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent

# B's label order (clf.classes_ of models/classifier_bundle.joblib).
CATEGORIES = [
    "Autre",
    "Commercial & Marketing",
    "Data & IA",
    "Développement & IT",
    "Finance & Comptabilité",
    "Ingénierie & Industrie",
    "RH & Administration",
    "Santé",
    "Service Client",
]
LABEL_COLUMNS = ["category", "confidence", "low_confidence"]
MAX_ARRIVALS = 200
E5_MODEL = "intfloat/multilingual-e5-small"  # B's bundle["e5_model"]


@dataclass(frozen=True)
class Paths:
    jobs_csv: Path
    classified_csv: Path
    arrivals_json: Path


DEFAULT_PATHS = Paths(
    ROOT / "data" / "processed" / "jobs.csv",
    ROOT / "data" / "processed" / "jobs_classified.csv",
    ROOT / "data" / "live" / "arrivals.json",
)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def _empty_result(index) -> pd.DataFrame:
    return pd.DataFrame({"category": pd.Series(dtype=object, index=index),
                         "confidence": pd.Series(dtype=float, index=index),
                         "low_confidence": pd.Series(dtype=bool, index=index),
                         "probs": pd.Series(dtype=object, index=index)})


def _hf_hub_cache() -> Path:
    """Same resolution order as huggingface_hub.constants.HF_HUB_CACHE (without importing it)."""
    for var in ("HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE"):
        if os.environ.get(var):
            return Path(os.path.expandvars(os.environ[var])).expanduser()
    if os.environ.get("HF_HOME"):
        home = Path(os.path.expandvars(os.environ["HF_HOME"])).expanduser()
    else:
        home = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")).expanduser() / "huggingface"
    return home / "hub"


def _model_is_cached(model_name: str) -> bool:
    snapshots = _hf_hub_cache() / f"models--{model_name.replace('/', '--')}" / "snapshots"
    return any(snapshots.glob("*/config.json"))


def classify(df: pd.DataFrame) -> pd.DataFrame:
    """Classify offers with B's model; returns category, confidence, low_confidence, probs."""
    global CATEGORIES
    if df.empty:
        return _empty_result(df.index)

    # huggingface_hub reads HF_HUB_OFFLINE when it is first imported (by sentence-transformers,
    # inside ml.predict._load_e5), so it must be set before that. Only go offline when the
    # model is already cached, so that a fresh clone can still download it once.
    if _model_is_cached(E5_MODEL):
        os.environ.setdefault("HF_HUB_OFFLINE", "1")

    with warnings.catch_warnings():
        try:  # B pickled with an older scikit-learn; the model still loads fine.
            from sklearn.exceptions import InconsistentVersionWarning
            warnings.simplefilter("ignore", InconsistentVersionWarning)
        except ImportError:
            pass
        from ml.features import clean_frame
        from ml.predict import DEFAULT_THRESHOLD, _load_e5, load_model

        artifact = load_model()
        features = pd.DataFrame({
            "title": df["title"].fillna("").astype(str),
            "description": df["description"].fillna("").astype(str),
        }, index=df.index)

        if isinstance(artifact, dict) and artifact.get("type") == "e5_logreg":
            # Same feature steps as ml.predict._predict_bundle, but keep the full probabilities.
            from scipy.sparse import hstack

            cleaned = clean_frame(features)
            st = _load_e5(artifact["e5_model"])
            texts = [f"passage: Titre: {t} | Description: {d}"
                     for t, d in zip(cleaned["title"], cleaned["description"])]
            emb = np.asarray(
                st.encode(texts, batch_size=32, show_progress_bar=False, normalize_embeddings=True),
                dtype=np.float32,
            )
            if artifact.get("tfidf") is not None:
                X = hstack([artifact["tfidf"].transform(cleaned), emb]).tocsr()
            else:
                X = emb
            clf = artifact["clf"]
            classes = list(clf.classes_)
            probs = clf.predict_proba(X)
        else:
            classes = list(artifact.classes_)
            if hasattr(artifact, "predict_proba"):
                probs = artifact.predict_proba(features)
            elif hasattr(artifact, "decision_function"):
                scores = artifact.decision_function(features)
                exp_s = np.exp(scores - scores.max(axis=1, keepdims=True))
                probs = exp_s / exp_s.sum(axis=1, keepdims=True)
            else:
                preds = artifact.predict(features)
                probs = np.array([[1.0 if c == p else 0.0 for c in classes] for p in preds])

    CATEGORIES = classes
    probs = np.asarray(probs, dtype=float)
    confs = probs.max(axis=1)
    return pd.DataFrame({
        "category": [classes[i] for i in probs.argmax(axis=1)],
        "confidence": np.round(confs, 4),
        "low_confidence": confs < DEFAULT_THRESHOLD,
        "probs": [{c: round(float(p), 4) for c, p in zip(classes, row)} for row in probs],
    }, index=df.index)


def _load_arrivals(path: Path) -> dict | None:
    """Return the arrivals log, or None when it is missing or unreadable / corrupt."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data["items"]
        if not isinstance(items, list):
            return None
        return {"seq": int(data["seq"]), "items": items}
    except (OSError, ValueError, TypeError, KeyError):
        return None


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
            tmp_path = Path(f.name)
            f.write(text)
        tmp_path.replace(path)
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def sync(jobs_csv: Path, classified_csv: Path, arrivals_json: Path, classify_fn=classify) -> dict:
    """Make classified_csv match jobs_csv, classifying only ids it has not seen yet.

    New ids are appended to the arrivals log, except on the very first run
    (no classified file yet), which only bootstraps the classification.
    """
    from ml.predict import _atomic_to_csv

    jobs = _read_csv(jobs_csv)
    bootstrap = not classified_csv.exists()
    if bootstrap:
        stored = pd.DataFrame(columns=["id"] + LABEL_COLUMNS)
    else:
        stored = _read_csv(classified_csv)
    stored = stored.drop_duplicates("id").set_index("id")

    job_ids = set(jobs["id"])
    is_new = ~jobs["id"].isin(stored.index)
    removed = int((~stored.index.isin(job_ids)).sum())

    out = jobs.copy()
    for col in LABEL_COLUMNS:
        values = stored[col] if col in stored.columns else pd.Series(dtype=object)
        out[col] = jobs["id"].map(values).astype(object)

    new_rows = jobs[is_new]
    result = classify_fn(new_rows) if len(new_rows) else _empty_result(new_rows.index)
    for col in LABEL_COLUMNS:
        out.loc[is_new, col] = result[col].astype(object)

    # Read the log before touching the CSV; a missing or corrupt log restarts at seq 0.
    arrivals = _load_arrivals(arrivals_json)
    log_ok = arrivals is not None
    if not log_ok:
        arrivals = {"seq": 0, "items": []}

    _atomic_to_csv(out, classified_csv)

    if len(new_rows) and not bootstrap:
        now = _now()
        for job_id, probs in zip(new_rows["id"], result["probs"]):
            arrivals["seq"] += 1
            arrivals["items"].append({"seq": arrivals["seq"], "id": job_id,
                                      "arrived_at": now, "probs": probs})
        arrivals["items"] = arrivals["items"][-MAX_ARRIVALS:]
        _atomic_write_text(arrivals_json, json.dumps(arrivals, ensure_ascii=False))
    elif not log_ok:
        _atomic_write_text(arrivals_json, json.dumps(arrivals, ensure_ascii=False))

    return {"added": int(len(new_rows)), "removed": removed, "total": int(len(out))}


def _row_count(path: Path) -> int:
    """Rows in the last good classified CSV (0 if it is missing or unreadable)."""
    try:
        return int(len(_read_csv(path)))
    except (OSError, ValueError, pd.errors.ParserError):
        return 0


class _Tee(io.TextIOBase):
    """Writes to the real stream (so logs still appear) and keeps a copy."""

    def __init__(self, real):
        self.real, self.copy = real, io.StringIO()

    def write(self, text):
        self.copy.write(text)
        return self.real.write(text)

    def flush(self):
        self.real.flush()


_FAILED_LINE = re.compile(r"\[(?P<site>[^\]]+)\]\s*FAILED:?\s*(?P<reason>.*)")
WARNING_REASON_LEN = 80


def _site_warnings(text: str) -> list[str]:
    """'[farojob] FAILED: HTTP 403' lines printed by A's scraper -> ['farojob: HTTP 403']."""
    out = []
    for line in text.splitlines():
        if "FAILED" not in line:
            continue
        m = _FAILED_LINE.search(line)
        if m:
            out.append(f"{m['site']}: {m['reason'].strip()[:WARNING_REASON_LEN]}")
        else:
            out.append(line.strip()[:WARNING_REASON_LEN])
    return out


def _call_and_watch(fn):
    """Call fn() while echoing its stdout / stderr; return (result, warning lines)."""
    out, err = _Tee(sys.stdout), _Tee(sys.stderr)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            result = fn()
    finally:
        warnings_ = _site_warnings(out.copy.getvalue() + "\n" + err.copy.getvalue())
    return result, warnings_


def run_once(refresh: bool = True, paths: Paths = DEFAULT_PATHS, refresh_fn=None,
             classify_fn=classify) -> dict:
    """One pipeline pass. Never raises: failures are reported in "ok" / "error".

    A's scraper catches a site's error, prints "[site] FAILED: ..." and carries on, so those
    lines are collected into "warnings" (e.g. ["farojob: HTTP 403"]); the run itself stays ok.
    """
    status = {"ok": False, "new_by_site": {}, "added": 0, "removed": 0, "total": 0,
              "error": None, "finished_at": None, "warnings": []}
    try:
        if refresh:
            if refresh_fn is None:
                from scraping.run_all import refresh_data as refresh_fn
            counts, status["warnings"] = _call_and_watch(refresh_fn)
            status["new_by_site"] = dict(counts or {})
        status.update(sync(paths.jobs_csv, paths.classified_csv, paths.arrivals_json,
                           classify_fn=classify_fn))
        status["ok"] = True
    except (Exception, SystemExit) as e:  # A's prep code may sys.exit(); keep last good data
        status["error"] = str(e) or type(e).__name__
        status["total"] = _row_count(paths.classified_csv)
    status["finished_at"] = _now()
    return status


def _report(status: dict) -> str:
    head = f"[{status['finished_at']}] " + ("ok" if status["ok"] else f"FAILED: {status['error']}")
    sites = ", ".join(f"{s} {n}" for s, n in status["new_by_site"].items())
    warn = "; ".join(status.get("warnings") or [])
    return (f"{head} | new by site: {sites or '-'} | "
            f"added {status['added']}, removed {status['removed']}, total {status['total']}"
            + (f" | warnings: {warn}" if warn else ""))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--loop", type=float, metavar="MIN", default=None,
                   help="repeat forever, waiting MIN minutes between runs")
    p.add_argument("--no-refresh", action="store_true", help="skip scraping; classify / sync only")
    args = p.parse_args(argv)

    while True:
        status = run_once(refresh=not args.no_refresh)
        print(_report(status), flush=True)
        if args.loop is None:
            return 0 if status["ok"] else 1
        time.sleep(args.loop * 60)


if __name__ == "__main__":
    raise SystemExit(main())
