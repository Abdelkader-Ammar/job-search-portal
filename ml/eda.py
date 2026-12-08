"""Exploratory Data Analysis on data/labeled/jobs_labeled.csv."""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

ROOT = Path(__file__).resolve().parent.parent
LABELED_CSV = ROOT / "data" / "labeled" / "jobs_labeled.csv"
HOLDOUT_TXT = ROOT / "data" / "labeled" / "holdout_ids.txt"
FIG_DIR = ROOT / "reports" / "figures"


def main():
    df = pd.read_csv(LABELED_CSV, dtype=str, keep_default_na=False)
    holdout_ids = set(HOLDOUT_TXT.read_text(encoding="utf-8").splitlines())
    df["split"] = df["id"].isin(holdout_ids).map({True: "holdout", False: "dev"})

    print(f"Total labeled rows: {len(df)} (dev={(df['split']=='dev').sum()}, holdout={(df['split']=='holdout').sum()})")
    print(f"Unique IDs: {df['id'].nunique()}")

    print("\n--- Category distribution (dev vs holdout) ---")
    ct = pd.crosstab(df["category"], df["split"])[["dev", "holdout"]]
    ct["total"] = ct["dev"] + ct["holdout"]
    ct["dev_%"] = (100 * ct["dev"] / ct["dev"].sum()).round(1)
    ct = ct.sort_values("dev", ascending=False)
    print(ct.to_string())

    dev_counts = ct["dev"]
    print(f"\nClass imbalance ratio (max/min dev): {dev_counts.max()}/{dev_counts.min()} = {dev_counts.max()/dev_counts.min():.1f}x")

    print("\n--- Source distribution ---")
    print(pd.crosstab(df["source"], df["split"])[["dev", "holdout"]].to_string())

    df["title_len"] = df["title"].str.len()
    df["desc_len"] = df["description"].str.len()
    df["desc_words"] = df["description"].str.split().str.len()
    print("\n--- Text length stats ---")
    print(df[["title_len", "desc_len", "desc_words"]].describe().round(1).to_string())

    print("\n--- Missing optional fields (%) ---")
    for col in ("company", "location", "sector", "contract_type", "salary"):
        print(f"  {col}: {(df[col] == '').mean():.1%}")

    print("\n--- Top 6 TF-IDF terms per category (dev) ---")
    dev_df = df[df["split"] == "dev"]
    vec = TfidfVectorizer(lowercase=True, max_features=5000, ngram_range=(1, 2), min_df=2)
    X = vec.fit_transform(dev_df["title"] + " " + dev_df["description"])
    terms = vec.get_feature_names_out()
    for cat in ct.index:
        mask = (dev_df["category"] == cat).to_numpy()
        mean_tfidf = X[mask].mean(axis=0).A1
        top_idx = mean_tfidf.argsort()[::-1][:6]
        print(f"  {cat:<24}: {', '.join(terms[i] for i in top_idx)}")

    FIG_DIR.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(9, 5))
    ct["dev"].sort_values().plot.barh(ax=ax, color="#2b6cb0")
    ax.set_xlabel("Number of dev offers")
    ax.set_title(f"Labeled Development Set Category Distribution (n={len(dev_df)})")
    for p in ax.patches:
        ax.annotate(f"{int(p.get_width())}", (p.get_width() + 5, p.get_y() + p.get_height() / 2), va="center")
    ax.set_xlim(0, ct["dev"].max() * 1.12)
    fig.tight_layout()
    fig_path = FIG_DIR / "category_distribution.png"
    fig.savefig(fig_path, dpi=150)
    plt.close(fig)
    print(f"\nSaved chart -> {fig_path}")


if __name__ == "__main__":
    main()
