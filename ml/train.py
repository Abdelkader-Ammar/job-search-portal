"""Phase 3 & 4: CRISP-DM 3-Iteration Modeling, OOF Error Analysis, and Blind Holdout Evaluation."""

from pathlib import Path
import time

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.sparse import hstack
from sklearn.calibration import CalibratedClassifierCV
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.model_selection import StratifiedKFold
from sklearn.naive_bayes import ComplementNB
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import FunctionTransformer
from sklearn.svm import LinearSVC

from ml.features import (
    SentenceEmbedder,
    clean_frame,
    load_fr_en_stopwords,
    raw_concat,
)

ROOT = Path(__file__).resolve().parent.parent
LABELED_CSV = ROOT / "data" / "labeled" / "jobs_labeled.csv"
HOLDOUT_TXT = ROOT / "data" / "labeled" / "holdout_ids.txt"
MODEL_OUT = ROOT / "models" / "classifier.joblib"
REPORTS_DIR = ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"

TOKEN_PATTERN = r"(?u)\b[\w+#./-]{1,}\b"
E5_MODEL = "intfloat/multilingual-e5-small"


def build_iter2_features(fr_en_stops: list[str], title_w: float = 2.0, char_w: float = 1.0):
    return ColumnTransformer(
        transformers=[
            (
                "title_word",
                TfidfVectorizer(
                    lowercase=True,
                    stop_words=fr_en_stops,
                    sublinear_tf=True,
                    min_df=2,
                    ngram_range=(1, 2),
                    token_pattern=TOKEN_PATTERN,
                ),
                "title",
            ),
            (
                "title_char",
                TfidfVectorizer(
                    lowercase=True,
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    sublinear_tf=True,
                    min_df=2,
                ),
                "title",
            ),
            (
                "desc_word",
                TfidfVectorizer(
                    lowercase=True,
                    stop_words=fr_en_stops,
                    sublinear_tf=True,
                    min_df=2,
                    ngram_range=(1, 2),
                    max_features=20000,
                ),
                "description",
            ),
        ],
        transformer_weights={"title_word": title_w, "title_char": char_w, "desc_word": 1.0},
    )


def evaluate_cv(
    name: str,
    iteration: str,
    make_pipe,
    X_dev: pd.DataFrame,
    y_dev: np.ndarray,
    cv: StratifiedKFold,
    classes: list[str],
):
    """Run 5-fold CV, returning summary metrics, OOF predictions, and OOF probabilities."""
    n = len(y_dev)
    oof_pred = np.empty(n, dtype=object)
    oof_proba = np.zeros((n, len(classes)), dtype=float)
    fold_macros = []
    fold_weighteds = []
    fold_accs = []

    t0 = time.perf_counter()
    for tr_idx, va_idx in cv.split(X_dev, y_dev):
        pipe = make_pipe()
        pipe.fit(X_dev.iloc[tr_idx], y_dev[tr_idx])
        preds = pipe.predict(X_dev.iloc[va_idx])
        oof_pred[va_idx] = preds

        if hasattr(pipe, "predict_proba"):
            proba = pipe.predict_proba(X_dev.iloc[va_idx])
            col_map = [list(pipe.classes_).index(c) for c in classes]
            oof_proba[va_idx] = proba[:, col_map]
        else:
            for row_i, pred in zip(va_idx, preds):
                oof_proba[row_i, classes.index(pred)] = 1.0

        fold_macros.append(f1_score(y_dev[va_idx], preds, average="macro", zero_division=0))
        fold_weighteds.append(f1_score(y_dev[va_idx], preds, average="weighted", zero_division=0))
        fold_accs.append(accuracy_score(y_dev[va_idx], preds))

    elapsed = time.perf_counter() - t0
    oof_macro = f1_score(y_dev, oof_pred, average="macro", zero_division=0)
    oof_weighted = f1_score(y_dev, oof_pred, average="weighted", zero_division=0)
    oof_acc = accuracy_score(y_dev, oof_pred)
    per_class = f1_score(y_dev, oof_pred, labels=classes, average=None, zero_division=0)

    row = {
        "iteration": iteration,
        "model": name,
        "oof_macro_f1": round(float(oof_macro), 4),
        "fold_macro_mean": round(float(np.mean(fold_macros)), 4),
        "fold_macro_std": round(float(np.std(fold_macros)), 4),
        "oof_weighted_f1": round(float(oof_weighted), 4),
        "oof_accuracy": round(float(oof_acc), 4),
        "fit_cv_sec": round(elapsed, 1),
    }
    for cls_name, score in zip(classes, per_class):
        row[f"f1_{cls_name}"] = round(float(score), 4)

    print(
        f"[{iteration}] {name:<44} | OOF Macro-F1={oof_macro:.4f} "
        f"({np.mean(fold_macros):.4f}±{np.std(fold_macros):.4f}) | "
        f"Data&IA={row['f1_Data & IA']:.3f} Santé={row['f1_Santé']:.3f} "
        f"SvcCli={row['f1_Service Client']:.3f} ({elapsed:.1f}s)",
        flush=True,
    )
    return row, oof_pred, oof_proba


def evaluate_precomputed_cv(
    name: str,
    iteration: str,
    X_emb: np.ndarray,
    X_dev: pd.DataFrame,
    y_dev: np.ndarray,
    cv: StratifiedKFold,
    classes: list[str],
    *,
    fr_en_stops: list[str] | None = None,
    title_w: float = 2.0,
    char_w: float = 1.0,
    C: float = 2.0,
    stack_tfidf: bool = False,
):
    """Fast 5-fold CV for frozen embeddings (and optional stacked Iter-2 TF-IDF)."""
    n = len(y_dev)
    oof_pred = np.empty(n, dtype=object)
    oof_proba = np.zeros((n, len(classes)), dtype=float)
    fold_macros = []

    t0 = time.perf_counter()
    cleaned = clean_frame(X_dev) if stack_tfidf else None
    for tr_idx, va_idx in cv.split(X_dev, y_dev):
        if stack_tfidf:
            tfidf = build_iter2_features(fr_en_stops, title_w=title_w, char_w=char_w)
            X_tr_tf = tfidf.fit_transform(cleaned.iloc[tr_idx])
            X_va_tf = tfidf.transform(cleaned.iloc[va_idx])
            X_tr = hstack([X_tr_tf, X_emb[tr_idx]]).tocsr()
            X_va = hstack([X_va_tf, X_emb[va_idx]]).tocsr()
        else:
            X_tr = X_emb[tr_idx]
            X_va = X_emb[va_idx]

        clf = LogisticRegression(class_weight="balanced", C=C, max_iter=1000, random_state=42)
        clf.fit(X_tr, y_dev[tr_idx])
        preds = clf.predict(X_va)
        proba = clf.predict_proba(X_va)
        oof_pred[va_idx] = preds
        col_map = [list(clf.classes_).index(c) for c in classes]
        oof_proba[va_idx] = proba[:, col_map]
        fold_macros.append(f1_score(y_dev[va_idx], preds, average="macro", zero_division=0))

    elapsed = time.perf_counter() - t0
    oof_macro = f1_score(y_dev, oof_pred, average="macro", zero_division=0)
    oof_weighted = f1_score(y_dev, oof_pred, average="weighted", zero_division=0)
    oof_acc = accuracy_score(y_dev, oof_pred)
    per_class = f1_score(y_dev, oof_pred, labels=classes, average=None, zero_division=0)

    row = {
        "iteration": iteration,
        "model": name,
        "oof_macro_f1": round(float(oof_macro), 4),
        "fold_macro_mean": round(float(np.mean(fold_macros)), 4),
        "fold_macro_std": round(float(np.std(fold_macros)), 4),
        "oof_weighted_f1": round(float(oof_weighted), 4),
        "oof_accuracy": round(float(oof_acc), 4),
        "fit_cv_sec": round(elapsed, 1),
    }
    for cls_name, score in zip(classes, per_class):
        row[f"f1_{cls_name}"] = round(float(score), 4)

    print(
        f"[{iteration}] {name:<44} | OOF Macro-F1={oof_macro:.4f} "
        f"({np.mean(fold_macros):.4f}±{np.std(fold_macros):.4f}) | "
        f"Data&IA={row['f1_Data & IA']:.3f} Santé={row['f1_Santé']:.3f} "
        f"SvcCli={row['f1_Service Client']:.3f} ({elapsed:.1f}s)",
        flush=True,
    )
    return row, oof_pred, oof_proba


def save_confusion_matrix(y_true, y_pred, classes, path: Path, title: str):
    cm = confusion_matrix(y_true, y_pred, labels=classes)
    fig, ax = plt.subplots(figsize=(9, 7.5))
    im = ax.imshow(cm, cmap="Blues")
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    ax.set_xticks(range(len(classes)))
    ax.set_yticks(range(len(classes)))
    ax.set_xticklabels(classes, rotation=40, ha="right", fontsize=8.5)
    ax.set_yticklabels(classes, fontsize=8.5)
    ax.set_xlabel("Predicted category")
    ax.set_ylabel("True category")
    ax.set_title(title)

    thresh = cm.max() / 2.0 if cm.max() else 0.0
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            val = cm[i, j]
            ax.text(
                j, i, str(val),
                ha="center", va="center",
                color="white" if val > thresh else "black",
                fontsize=8,
            )
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def save_per_class_f1_chart(classes, f1_scores, path: Path, title: str):
    order = np.argsort(f1_scores)
    ordered_cls = [classes[i] for i in order]
    ordered_vals = [f1_scores[i] for i in order]

    fig, ax = plt.subplots(figsize=(8.5, 4.8))
    bars = ax.barh(ordered_cls, ordered_vals, color="#2b6cb0")
    ax.set_xlim(0, 1.08)
    ax.set_xlabel("OOF F1 score")
    ax.set_title(title)
    for bar, val in zip(bars, ordered_vals):
        ax.text(val + 0.015, bar.get_y() + bar.get_height() / 2, f"{val:.3f}", va="center", fontsize=8.5)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_OUT.parent.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(LABELED_CSV, dtype=str, keep_default_na=False)
    holdout_ids = set(HOLDOUT_TXT.read_text(encoding="utf-8").splitlines())
    dev_df = df[~df["id"].isin(holdout_ids)].reset_index(drop=True)
    holdout_df = df[df["id"].isin(holdout_ids)].reset_index(drop=True)

    # Strictly use only title and description (never source, never holdout)
    X_dev = dev_df[["title", "description"]].copy()
    y_dev = dev_df["category"].to_numpy()
    X_holdout = holdout_df[["title", "description"]].copy()
    y_holdout = holdout_df["category"].to_numpy()

    classes = sorted(np.unique(y_dev).tolist())
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    fr_en_stops = load_fr_en_stopwords()

    results = []
    oof_store = {}

    # ------------------------------------------------------------------
    # Iteration 1: Baseline 3-Model Comparison (Raw TF-IDF)
    # ------------------------------------------------------------------
    print("=== Iteration 1: Baseline 3-Model Comparison (Raw TF-IDF) ===", flush=True)
    iter1_specs = [
        ("Raw TF-IDF + LogReg (default)", lambda: Pipeline([
            ("concat", FunctionTransformer(raw_concat, validate=False)),
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2))),
            ("clf", LogisticRegression(max_iter=1000, random_state=42)),
        ])),
        ("Raw TF-IDF + LinearSVC (calibrated)", lambda: Pipeline([
            ("concat", FunctionTransformer(raw_concat, validate=False)),
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2))),
            ("clf", CalibratedClassifierCV(LinearSVC(random_state=42), cv=3)),
        ])),
        ("Raw TF-IDF + ComplementNB", lambda: Pipeline([
            ("concat", FunctionTransformer(raw_concat, validate=False)),
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2))),
            ("clf", ComplementNB()),
        ])),
    ]
    for name, fn in iter1_specs:
        row, pred, proba = evaluate_cv(name, "Iter 1", fn, X_dev, y_dev, cv, classes)
        results.append(row)
        oof_store[(row["iteration"], row["model"])] = (pred, proba, None)

    # ------------------------------------------------------------------
    # Iteration 2: EDA-Driven Feature Engineering & Imbalance Handling
    # ------------------------------------------------------------------
    print("\n=== Iteration 2: Feature Engineering + Balanced Weights ===", flush=True)
    iter2_configs = [
        ("ColTFIDF(2:1) + LogReg(bal, C=1.0)", 2.0, 1.0, "logreg", 1.0),
        ("ColTFIDF(2:1) + LogReg(bal, C=2.0)", 2.0, 1.0, "logreg", 2.0),
        ("ColTFIDF(3:1) + LogReg(bal, C=2.0)", 3.0, 1.5, "logreg", 2.0),
        ("ColTFIDF(3:1) + LogReg(bal, C=4.0)", 3.0, 1.5, "logreg", 4.0),
        ("ColTFIDF(3:1) + LinearSVC(bal, C=1.0)", 3.0, 1.5, "svc", 1.0),
    ]
    for name, tw, cw, kind, C_val in iter2_configs:
        def make_iter2(tw=tw, cw=cw, kind=kind, C_val=C_val):
            clf = (
                LogisticRegression(class_weight="balanced", C=C_val, max_iter=1000, random_state=42)
                if kind == "logreg"
                else CalibratedClassifierCV(LinearSVC(class_weight="balanced", C=C_val, random_state=42), cv=3)
            )
            return Pipeline([
                ("clean", FunctionTransformer(clean_frame, validate=False)),
                ("feats", build_iter2_features(fr_en_stops, title_w=tw, char_w=cw)),
                ("clf", clf),
            ])

        row, pred, proba = evaluate_cv(name, "Iter 2", make_iter2, X_dev, y_dev, cv, classes)
        results.append(row)
        oof_store[(row["iteration"], row["model"])] = (pred, proba, make_iter2)

    # ------------------------------------------------------------------
    # Iteration 3: Multilingual Semantic Representation (CPU E5-small)
    # ------------------------------------------------------------------
    print(f"\n=== Iteration 3: Multilingual Embeddings ({E5_MODEL}) ===", flush=True)
    t_emb = time.perf_counter()
    embedder = SentenceEmbedder(model_name=E5_MODEL, batch_size=32)
    X_dev_clean = clean_frame(X_dev)
    X_dev_emb = embedder.transform(X_dev_clean)
    print(f"Encoded {len(X_dev)} dev rows with {E5_MODEL} in {time.perf_counter() - t_emb:.1f}s.", flush=True)

    best_iter2 = max((r for r in results if r["iteration"] == "Iter 2"), key=lambda r: r["oof_macro_f1"])
    best_tw, best_cw = (3.0, 1.5) if "3:1" in best_iter2["model"] else (2.0, 1.0)

    iter3_specs = [
        ("E5-small + LogReg(bal, C=2.0)", False, 2.0),
        ("E5-small + LogReg(bal, C=4.0)", False, 4.0),
        (f"E5-small + ColTFIDF({int(best_tw)}:1) + LogReg(bal, C=2.0)", True, 2.0),
        (f"E5-small + ColTFIDF({int(best_tw)}:1) + LogReg(bal, C=4.0)", True, 4.0),
    ]
    for name, stack_tf, C_val in iter3_specs:
        row, pred, proba = evaluate_precomputed_cv(
            name, "Iter 3", X_dev_emb, X_dev, y_dev, cv, classes,
            fr_en_stops=fr_en_stops, title_w=best_tw, char_w=best_cw,
            C=C_val, stack_tfidf=stack_tf,
        )
        results.append(row)

        def make_iter3(stack_tf=stack_tf, C_val=C_val):
            if stack_tf:
                feats = FeatureUnion([
                    ("tfidf", build_iter2_features(fr_en_stops, title_w=best_tw, char_w=best_cw)),
                    ("emb", SentenceEmbedder(model_name=E5_MODEL, batch_size=32)),
                ])
            else:
                feats = SentenceEmbedder(model_name=E5_MODEL, batch_size=32)
            return Pipeline([
                ("clean", FunctionTransformer(clean_frame, validate=False)),
                ("feats", feats),
                ("clf", LogisticRegression(class_weight="balanced", C=C_val, max_iter=1000, random_state=42)),
            ])

        oof_store[(row["iteration"], row["model"])] = (pred, proba, make_iter3)

    # ------------------------------------------------------------------
    # Select Winner by OOF Macro-F1 & Run Error Analysis
    # ------------------------------------------------------------------
    comp_df = pd.DataFrame(results)
    comp_df.to_csv(REPORTS_DIR / "model_comparison.csv", index=False, encoding="utf-8")

    winner_row = max(results, key=lambda r: r["oof_macro_f1"])
    win_pred, win_proba, make_winner = oof_store[(winner_row["iteration"], winner_row["model"])]

    save_confusion_matrix(
        y_dev, win_pred, classes,
        FIGURES_DIR / "oof_confusion_matrix.png",
        f"OOF Confusion Matrix — {winner_row['model']} (Macro-F1={winner_row['oof_macro_f1']:.3f})",
    )
    win_per_class = [winner_row[f"f1_{c}"] for c in classes]
    save_per_class_f1_chart(
        classes, win_per_class,
        FIGURES_DIR / "per_class_f1.png",
        f"OOF Per-Class F1 — {winner_row['model']}",
    )

    # Export 30 highest-confidence OOF misclassifications
    max_conf = win_proba.max(axis=1)
    err_mask = win_pred != y_dev
    err_df = dev_df.loc[err_mask, ["id", "source", "title", "description"]].copy()
    err_df["true_category"] = y_dev[err_mask]
    err_df["pred_category"] = win_pred[err_mask]
    err_df["confidence"] = np.round(max_conf[err_mask], 4)
    err_df["has_outsourcia"] = (err_df["title"] + " " + err_df["description"]).str.contains(
        "outsourcia", case=False, regex=False
    )
    err_df = err_df.sort_values("confidence", ascending=False).head(30)
    err_df["description"] = err_df["description"].str.slice(0, 260)
    err_df.to_csv(REPORTS_DIR / "oof_errors.csv", index=False, encoding="utf-8")

    outsourcia_svc_fp = int(
        ((err_df["pred_category"] == "Service Client") & err_df["has_outsourcia"]).sum()
    )

    # ------------------------------------------------------------------
    # Refit Winner on 100% of dev & Single Blind Holdout Evaluation
    # ------------------------------------------------------------------
    print(f"\n=== Refitting Winner on 100% of dev ({len(X_dev)} rows): {winner_row['model']} ===", flush=True)
    winner_pipe = make_winner()
    winner_pipe.fit(X_dev, y_dev)
    joblib.dump(winner_pipe, MODEL_OUT)
    print(f"Saved model -> {MODEL_OUT}", flush=True)

    hold_pred = winner_pipe.predict(X_holdout)
    hold_acc = accuracy_score(y_holdout, hold_pred)
    hold_weighted = f1_score(y_holdout, hold_pred, average="weighted", zero_division=0)
    hold_macro = f1_score(y_holdout, hold_pred, average="macro", zero_division=0)
    hold_report = classification_report(y_holdout, hold_pred, labels=classes, zero_division=0, digits=4)

    # Save concise Markdown comparison + holdout report
    summary_cols = [
        "iteration", "model", "oof_macro_f1", "fold_macro_mean", "fold_macro_std",
        "oof_weighted_f1", "oof_accuracy", "f1_Data & IA", "f1_Santé", "f1_Service Client",
    ]
    md = [
        "# Phase 3 & 4 Model Comparison & Blind Holdout Evaluation\n",
        f"- **Development set (`dev`):** {len(dev_df)} rows (5-fold Stratified CV, random_state=42)",
        f"- **Blind holdout (`holdout`):** {len(holdout_df)} rows (evaluated once after model selection)\n",
        "## Stratified 5-Fold OOF Comparison (Iterations 1 → 2 → 3)\n",
        comp_df[summary_cols].to_markdown(index=False) + "\n",
        f"## Selected Winner: `{winner_row['model']}` ({winner_row['iteration']})\n",
        f"- **OOF Macro-F1:** {winner_row['oof_macro_f1']:.4f} "
        f"(fold mean {winner_row['fold_macro_mean']:.4f} ± {winner_row['fold_macro_std']:.4f})",
        f"- **OOF Weighted-F1:** {winner_row['oof_weighted_f1']:.4f} | **OOF Accuracy:** {winner_row['oof_accuracy']:.4f}",
        f"- **Top-30 OOF errors:** [oof_errors.csv](oof_errors.csv) "
        f"(`Outsourcia` boilerplate false positives on `Service Client` in top-30 errors: **{outsourcia_svc_fp}**)",
        "- **Figures:** [oof_confusion_matrix.png](figures/oof_confusion_matrix.png), "
        "[per_class_f1.png](figures/per_class_f1.png)\n",
        "## Single Blind Holdout Evaluation (`n=80`)\n",
        "> **Note:** `Data & IA` has only **n=1** sample in the 80-row holdout set, so 5-fold CV OOF Macro-F1 on `dev` is the primary metric.\n",
        f"- **Holdout Accuracy:** {hold_acc:.4f}",
        f"- **Holdout Weighted-F1:** {hold_weighted:.4f}",
        f"- **Holdout Macro-F1:** {hold_macro:.4f}\n",
        "```text",
        hold_report.rstrip(),
        "```\n",
    ]
    (REPORTS_DIR / "model_comparison.md").write_text("\n".join(md), encoding="utf-8")

    print("\n=== Blind Holdout Results (n=80) ===")
    print(f"Accuracy={hold_acc:.4f} | Weighted-F1={hold_weighted:.4f} | Macro-F1={hold_macro:.4f}")
    print(hold_report)


if __name__ == "__main__":
    main()
