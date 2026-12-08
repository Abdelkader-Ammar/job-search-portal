"""Phase 2 EDA & Data Understanding Audit on data/labeled/jobs_labeled.csv.

Strictly read-only on raw/labeled data; never trains models or fits modeling
vectorizers on holdout. Outputs a concise Markdown report (reports/eda_audit.md)
and CSV audit tables in reports/eda/.
"""

import os
import re
from collections import Counter, defaultdict
from pathlib import Path

import nltk
import numpy as np
import pandas as pd
from langdetect import DetectorFactory, LangDetectException, detect_langs
from sklearn.feature_extraction.text import TfidfVectorizer
from transformers import AutoTokenizer

DetectorFactory.seed = 42

ROOT = Path(__file__).resolve().parent.parent
LABELED_CSV = ROOT / "data" / "labeled" / "jobs_labeled.csv"
HOLDOUT_TXT = ROOT / "data" / "labeled" / "holdout_ids.txt"
OUT_DIR = ROOT / "reports" / "eda"
REPORT_MD = ROOT / "reports" / "eda_audit.md"

ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
CAMEMBERT_MODEL = "almanach/camembertav2-base"


def norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").casefold()).strip()


def load_french_stopwords() -> list[str]:
    try:
        from nltk.corpus import stopwords
        return sorted(set(stopwords.words("french")))
    except LookupError:
        nltk.download("stopwords", quiet=True)
        from nltk.corpus import stopwords
        return sorted(set(stopwords.words("french")))


def classify_lang(text: str) -> str:
    s = (text or "").strip()
    if not s:
        return "other"
    has_ar = bool(ARABIC_RE.search(s))
    try:
        langs = detect_langs(s)
    except LangDetectException:
        return "ar" if has_ar else "other"
    if not langs:
        return "other"
    top = langs[0]
    if has_ar and top.lang != "ar":
        return "mixed"
    if len(langs) >= 2 and langs[0].prob < 0.80 and langs[1].prob >= 0.20:
        pair = {langs[0].lang, langs[1].lang}
        if pair <= {"fr", "en", "ar"}:
            return "mixed"
    if top.lang in ("fr", "en", "ar"):
        return top.lang
    return "other"


def check_1_duplicates(df: pd.DataFrame, md: list[str]) -> None:
    df = df.copy()
    df["norm_td"] = (df["title"] + " " + df["description"]).map(norm_text)

    exact_groups = df.groupby("norm_td").filter(lambda g: len(g) > 1)
    within_dev = 0
    cross_source = 0
    dev_vs_holdout = 0
    label_conflicts = 0
    for _, grp in exact_groups.groupby("norm_td"):
        splits = set(grp["split"])
        sources = set(grp["source"])
        cats = set(grp["category"])
        if len(cats) > 1:
            label_conflicts += 1
        if "dev" in splits and "holdout" in splits:
            dev_vs_holdout += 1
        elif splits == {"dev"}:
            within_dev += 1
        if len(sources) > 1:
            cross_source += 1

    # Audit near-duplicates (cosine >= 0.90) across dev + holdout
    vec = TfidfVectorizer(lowercase=True)
    X = vec.fit_transform(df["norm_td"])
    sim = (X @ X.T).toarray()
    np.fill_diagonal(sim, 0.0)
    rows_idx, cols_idx = np.where(np.triu(sim >= 0.90, k=1))

    pairs = []
    near_within_dev = 0
    near_dev_holdout = 0
    for i, j in zip(rows_idx, cols_idx):
        r1, r2 = df.iloc[i], df.iloc[j]
        pair_type = (
            "dev_vs_holdout" if r1["split"] != r2["split"]
            else ("holdout_vs_holdout" if r1["split"] == "holdout" else "dev_vs_dev")
        )
        if pair_type == "dev_vs_dev":
            near_within_dev += 1
        elif pair_type == "dev_vs_holdout":
            near_dev_holdout += 1
        pairs.append({
            "pair_type": pair_type,
            "similarity": round(float(sim[i, j]), 4),
            "id_1": r1["id"],
            "source_1": r1["source"],
            "split_1": r1["split"],
            "cat_1": r1["category"],
            "title_1": r1["title"],
            "id_2": r2["id"],
            "source_2": r2["source"],
            "split_2": r2["split"],
            "cat_2": r2["category"],
            "title_2": r2["title"],
            "label_conflict": r1["category"] != r2["category"],
        })

    pairs_df = pd.DataFrame(pairs).sort_values("similarity", ascending=False) if pairs else pd.DataFrame(
        columns=["pair_type", "similarity", "id_1", "source_1", "split_1", "cat_1", "title_1",
                 "id_2", "source_2", "split_2", "cat_2", "title_2", "label_conflict"]
    )
    pairs_df.to_csv(OUT_DIR / "near_duplicate_pairs.csv", index=False, encoding="utf-8")

    md.append("## 1. Duplicate & Leakage Audit (Exact + Near-Duplicate)\n")
    md.append(f"- **Exact `title + description` duplicate groups:** {exact_groups['norm_td'].nunique()} "
              f"(within `dev`: {within_dev}, `dev` vs `holdout`: {dev_vs_holdout}, across sources: {cross_source}, "
              f"label conflicts: {label_conflicts}).")
    md.append(f"- **Near-duplicate pairs (TF-IDF cosine >= 0.90):** {len(pairs_df)} total "
              f"(`dev` vs `dev`: {near_within_dev}, `dev` vs `holdout`: {near_dev_holdout}, "
              f"label conflicts: {int(pairs_df['label_conflict'].sum()) if len(pairs_df) else 0}).")
    md.append("- Audit table: [near_duplicate_pairs.csv](eda/near_duplicate_pairs.csv)\n")


def check_2_source_and_boilerplate(dev: pd.DataFrame, md: list[str]) -> None:
    ct_counts = pd.crosstab(dev["source"], dev["category"], margins=True)
    ct_pct = (pd.crosstab(dev["source"], dev["category"], normalize="index") * 100).round(1)
    ct_counts.to_csv(OUT_DIR / "source_category_counts.csv", encoding="utf-8")
    ct_pct.to_csv(OUT_DIR / "source_category_pct.csv", encoding="utf-8")

    # Sentence / chunk repetition across dev
    sentence_counts = Counter()
    for desc in dev["description"]:
        seen = set()
        for part in re.split(r"(?<=[.!?])\s+|\s{2,}|\s*[•▪►✔➢|]\s*", desc):
            s = re.sub(r"\s+", " ", part).strip()
            if len(s) >= 25 and s not in seen:
                seen.add(s)
                sentence_counts[s] += 1

    top20 = pd.DataFrame(
        [{"count": c, "pct_dev": round(100 * c / len(dev), 1), "sentence": s}
         for s, c in sentence_counts.most_common(20)]
    )
    top20.to_csv(OUT_DIR / "top_repeated_lines.csv", index=False, encoding="utf-8")

    md.append("## 2. Source × Category Cross-Tab & Boilerplate (`dev` only)\n")
    md.append("### Row-normalized percentages (`source` → `category` %)\n")
    md.append(ct_pct.to_markdown() + "\n")
    md.append("### Top 10 most repeated sentences/clauses across `dev`\n")
    md.append(top20.head(10).to_markdown(index=False) + "\n")
    md.append("- Full tables: [source_category_counts.csv](eda/source_category_counts.csv), "
              "[source_category_pct.csv](eda/source_category_pct.csv), "
              "[top_repeated_lines.csv](eda/top_repeated_lines.csv)\n")


def check_3_language(dev: pd.DataFrame, md: list[str]) -> None:
    title_langs = dev["title"].map(classify_lang)
    desc_langs = dev["description"].map(classify_lang)
    combined_lang = [
        t if t == d else "mixed"
        for t, d in zip(title_langs, desc_langs)
    ]

    lang_df = pd.DataFrame({
        "category": dev["category"],
        "title_lang": title_langs,
        "desc_lang": desc_langs,
        "row_lang": combined_lang,
    })

    def pct_table(series_col: str) -> pd.DataFrame:
        ct = pd.crosstab(lang_df["category"], lang_df[series_col], normalize="index") * 100
        for col in ("fr", "en", "ar", "mixed", "other"):
            if col not in ct.columns:
                ct[col] = 0.0
        return ct[["fr", "en", "ar", "mixed", "other"]].round(1)

    row_pct = pct_table("row_lang")
    overall = (lang_df["row_lang"].value_counts(normalize=True) * 100).round(1).to_dict()
    row_pct.to_csv(OUT_DIR / "language_by_category.csv", encoding="utf-8")

    md.append("## 3. Language Detection by Category (`dev` only)\n")
    md.append(f"- **Overall (`title` + `description` agreement):** "
              + ", ".join(f"`{k}`: {overall.get(k, 0.0)}%" for k in ("fr", "en", "ar", "mixed", "other")))
    md.append("\n### Per-category language breakdown (%)\n")
    md.append(row_pct.to_markdown() + "\n")
    md.append("- Full table: [language_by_category.csv](eda/language_by_category.csv)\n")


def check_4_signal_and_extremes(dev: pd.DataFrame, md: list[str]) -> None:
    fr_stops = load_french_stopwords()
    categories = sorted(dev["category"].unique())

    tfidf_rows = []
    for field in ("title", "description"):
        vec = TfidfVectorizer(
            lowercase=True,
            stop_words=fr_stops,
            ngram_range=(1, 2),
            min_df=2,
            max_features=10000,
        )
        X = vec.fit_transform(dev[field])
        terms = vec.get_feature_names_out()
        for cat in categories:
            mask = (dev["category"] == cat).to_numpy()
            mean_scores = X[mask].mean(axis=0).A1
            top_idx = mean_scores.argsort()[::-1][:15]
            tfidf_rows.append({
                "field": field,
                "category": cat,
                "top_15_terms": ", ".join(terms[i] for i in top_idx),
            })

    tfidf_df = pd.DataFrame(tfidf_rows)
    tfidf_df.to_csv(OUT_DIR / "top_tfidf_terms.csv", index=False, encoding="utf-8")

    # Leakage keyword scan
    leak_terms = [
        "tanitjobs", "keejob", "farojob", "accueil", "offres d'emploi",
        "développement & it", "data & ia", "finance & comptabilité",
        "commercial & marketing", "service client", "ingénierie & industrie",
        "rh & administration",
    ]
    combined = (dev["title"] + " " + dev["description"]).str.casefold()
    leak_hits = {term: int(combined.str.contains(re.escape(term), regex=True).sum()) for term in leak_terms}
    nonzero_leaks = {k: v for k, v in leak_hits.items() if v > 0}

    # Length extremes
    dev_ext = dev.copy()
    dev_ext["title_len"] = dev_ext["title"].str.len()
    dev_ext["desc_len"] = dev_ext["description"].str.len()
    shortest_titles = dev_ext.nsmallest(10, "title_len")[["id", "source", "category", "title_len", "title"]]
    shortest_descs = dev_ext.nsmallest(10, "desc_len")[["id", "source", "category", "desc_len", "title", "description"]]
    longest_descs = dev_ext.nlargest(5, "desc_len")[["id", "source", "category", "desc_len", "title", "description"]]

    ext_rows = []
    for kind, sub in [("shortest_title", shortest_titles), ("shortest_desc", shortest_descs), ("longest_desc", longest_descs)]:
        for _, r in sub.iterrows():
            ext_rows.append({
                "extreme": kind,
                "id": r["id"],
                "source": r["source"],
                "category": r["category"],
                "length": r.get("title_len", r.get("desc_len")),
                "title": r["title"],
                "description_preview": r.get("description", "")[:220],
            })
    pd.DataFrame(ext_rows).to_csv(OUT_DIR / "length_extremes.csv", index=False, encoding="utf-8")

    md.append("## 4. Clean Signal, Verbatim Leakage & Length Extremes (`dev` only)\n")
    md.append("### Top 15 TF-IDF terms (`title` after NLTK French stopword removal)\n")
    md.append(tfidf_df[tfidf_df["field"] == "title"][["category", "top_15_terms"]].to_markdown(index=False) + "\n")
    md.append("### Top 15 TF-IDF terms (`description` after NLTK French stopword removal)\n")
    md.append(tfidf_df[tfidf_df["field"] == "description"][["category", "top_15_terms"]].to_markdown(index=False) + "\n")
    md.append(f"- **Verbatim site/category leakage hits:** {nonzero_leaks or 'None'}\n")
    md.append("### 10 shortest titles\n")
    md.append(shortest_titles.to_markdown(index=False) + "\n")
    md.append("### 10 shortest descriptions (preview)\n")
    sd_view = shortest_descs.copy()
    sd_view["description"] = sd_view["description"].str.slice(0, 120)
    md.append(sd_view.to_markdown(index=False) + "\n")
    md.append("### 5 longest descriptions (preview)\n")
    ld_view = longest_descs.copy()
    ld_view["description"] = ld_view["description"].str.slice(0, 120)
    md.append(ld_view.to_markdown(index=False) + "\n")


def check_5_tokens_and_rare(dev: pd.DataFrame, md: list[str]) -> None:
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    tokenizer = AutoTokenizer.from_pretrained(CAMEMBERT_MODEL)
    texts = [f"Titre: {t} | Description: {d}" for t, d in zip(dev["title"], dev["description"])]
    encodings = tokenizer(texts, truncation=False, add_special_tokens=True)
    lengths = np.array([len(ids) for ids in encodings["input_ids"]])

    pcts = {
        "median (p50)": int(np.percentile(lengths, 50)),
        "p90": int(np.percentile(lengths, 90)),
        "p95": int(np.percentile(lengths, 95)),
        "p99": int(np.percentile(lengths, 99)),
        "max": int(lengths.max()),
        "pct_over_512": round(float((lengths > 512).mean() * 100), 1),
    }

    rare_parts = [
        dev[dev["category"] == "Data & IA"],
        dev[dev["category"] == "Santé"].sample(n=min(20, (dev["category"] == "Santé").sum()), random_state=42),
        dev[dev["category"] == "Service Client"].sample(n=min(20, (dev["category"] == "Service Client").sum()), random_state=42),
    ]
    rare_df = pd.concat(rare_parts, ignore_index=True)[
        ["id", "source", "category", "title", "description"]
    ]
    rare_df["human_verified_category"] = ""
    rare_df.to_csv(OUT_DIR / "rare_class_review.csv", index=False, encoding="utf-8")

    md.append(f"## 5. Token Lengths (`{CAMEMBERT_MODEL}`) & Rare-Class Export (`dev` only)\n")
    md.append(
        f"- **Token percentiles** on `Titre: {{title}} | Description: {{description}}`: "
        + ", ".join(f"{k}: **{v}**" for k, v in pcts.items())
    )
    md.append(
        f"- **Rare-class review CSV:** exported {len(rare_df)} rows "
        f"(all {(dev['category'] == 'Data & IA').sum()} `Data & IA`, 20 `Santé`, 20 `Service Client`) "
        "to [rare_class_review.csv](eda/rare_class_review.csv).\n"
    )


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(LABELED_CSV, dtype=str, keep_default_na=False)
    holdout_ids = set(HOLDOUT_TXT.read_text(encoding="utf-8").splitlines())
    df["split"] = df["id"].isin(holdout_ids).map({True: "holdout", False: "dev"})
    dev = df[df["split"] == "dev"].copy()

    md = [
        "# Phase 2 EDA & Data Understanding Audit\n",
        f"- Dataset: `data/labeled/jobs_labeled.csv` (**{len(df)}** rows: **{len(dev)}** `dev`, **{(df['split'] == 'holdout').sum()}** `holdout`).\n",
    ]
    check_1_duplicates(df, md)
    check_2_source_and_boilerplate(dev, md)
    check_3_language(dev, md)
    check_4_signal_and_extremes(dev, md)
    check_5_tokens_and_rare(dev, md)

    REPORT_MD.write_text("\n".join(md), encoding="utf-8")
    print(f"Wrote EDA audit report -> {REPORT_MD}")
    print(f"Wrote CSV audit tables -> {OUT_DIR}")


if __name__ == "__main__":
    main()
