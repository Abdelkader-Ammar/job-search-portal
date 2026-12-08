"""Find NEAR-duplicate offers (almost the same text) for an honest model evaluation.

    data/processed/jobs.csv  ->  data/processed/dup_groups.csv

Output: ONLY the offers that have a near-twin: id, dup_group, best_similarity, title, company.
dup_group = 1, 2, 3... (same number = same group, 1 is the biggest).
best_similarity = score with its closest twin (1.00 = same text).
An offer that is NOT in this file has no twin.

Run ONCE on the merged dataset, before training. Not part of the refresh pipeline:
near-duplicates are often real, different jobs (same text, other shop), so the
website keeps them all. Only the model training uses the groups.

  1. TF-IDF: each offer (title + description) becomes a vector of word weights
  2. Cosine similarity between every pair of offers (1 = same text, 0 = nothing in common)
  3. Pairs with similarity >= 0.9 are linked; linked offers share one dup_group number
     (if A ~ B and B ~ C, then A, B, C are in the same group)
  4. For the train/test split, an offer not in the file counts as its own group (use its id)

Why: if "Vendeur Zara Sfax" is in the train set and its twin "Vendeur Zara Sousse"
is in the test set, the model gets the test offer right by memory -> inflated score
(data leakage). Member B keeps each group on ONE side of the split (GroupShuffleSplit).

Run:  python -m prep.near_duplicates
"""
from pathlib import Path

import pandas as pd
from scipy.sparse.csgraph import connected_components
from sklearn.feature_extraction.text import TfidfVectorizer

ROOT = Path(__file__).resolve().parent.parent
JOBS = ROOT / "data" / "processed" / "jobs.csv"
OUT = ROOT / "data" / "processed" / "dup_groups.csv"

THRESHOLD = 0.9


def main():
    df = pd.read_csv(JOBS, dtype=str, keep_default_na=False)

    # 1. TF-IDF (vectors are normalized, so a dot product = cosine similarity)
    X = TfidfVectorizer().fit_transform(df["title"] + " " + df["description"])

    # 2. cosine similarity between every pair, keep only pairs >= threshold
    sim = X @ X.T
    sim.setdiag(0)
    sim.data[sim.data < THRESHOLD] = 0
    sim.eliminate_zeros()

    # 3. linked offers -> same group
    _, comp = connected_components(sim, directed=False)
    df["_comp"] = comp
    df["best_similarity"] = sim.max(axis=1).toarray().ravel().round(2)

    # keep only the offers that have a twin; number the groups 1, 2, 3... (biggest first)
    twins = df[df.groupby("_comp")["id"].transform("size") > 1].copy()
    order = twins["_comp"].value_counts().index
    twins["dup_group"] = twins["_comp"].map({c: i for i, c in enumerate(order, 1)})

    out = twins.sort_values(["dup_group", "best_similarity"], ascending=[True, False])
    out = out[["id", "dup_group", "best_similarity", "title", "company"]]
    out.to_csv(OUT, index=False, encoding="utf-8-sig")

    # print every group
    print(f"Near-duplicates: TF-IDF + cosine similarity >= {THRESHOLD}\n")
    for g, sub in out.groupby("dup_group"):
        print(f"Group {g}  {len(sub)} offers  |  {sub['company'].iloc[0]}")
        for _, r in sub.iterrows():
            print(f"     {r['best_similarity']:.2f}  {r['title'][:60]}")
        print()
    print(f"{len(df)} offers: {len(out)} have a near-twin ({out['dup_group'].nunique()} groups), "
          f"{len(df) - len(out)} have none (not in the file)")
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
