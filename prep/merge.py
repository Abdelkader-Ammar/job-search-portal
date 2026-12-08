"""STEP 2 - merge the 3 cleaned files and prepare ONE dataset, ready to be labeled.

    data/clean/*.csv  ->  data/processed/jobs.csv

  1. Merge the 3 sites into one table
  2. Clean titles: remove "(H/F)", "<Company> recrute ...", "| City"
  3. Clean descriptions: remove URLs, emails, phone numbers, emojis
  4. Location -> governorate ("La Marsa" -> "Tunis", "Megrine" -> "Ben Arous")
  5. Remove unusable offers: description too short, or mostly Arabic
  6. Remove the same offer published on several sites (same title + company)

Run:  python -m prep.merge
"""
import re
from pathlib import Path

import pandas as pd

from prep.locations import to_governorate
from prep.utils import COLUMNS, ascii_key, squash_spaces

ROOT = Path(__file__).resolve().parent.parent
CLEAN_DIR = ROOT / "data" / "clean"
OUT = ROOT / "data" / "processed" / "jobs.csv"

MIN_DESC_CHARS = 100

HF_RE = re.compile(r"\(?\s*\b[hf]\s*/\s*[hf]\b\s*\)?", re.I)
RECRUTE_RE = re.compile(
    r"^.{0,80}?\brecrute(?:nt)?\b\s*:?\s*(?:(?:un|une|des|deux|trois|plusieurs|\d+)\b)?\s*(?:\(e\))?\s*", re.I)
RECRUTEMENT_RE = re.compile(r"^recrutement\s+(?:d['’]\s*(?:un|une)?|de|des)\s*(?:\(e\))?\s*", re.I)
URL_RE = re.compile(r"https?://\S+|www\.\S+", re.I)
EMAIL_RE = re.compile(r"\S+@\S+\.\w+")
PHONE_RE = re.compile(r"(?:\+?216[\s.-]?)?\b\d{2}[\s.]?\d{3}[\s.]?\d{3}\b")
EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️‍•▪►✔➢]")
ARABIC_RE = re.compile(r"[؀-ۿ]")
LETTER_RE = re.compile(r"[^\W\d_]")


def clean_title(t: str) -> str:
    t = t.split(" | ")[0]
    t = HF_RE.sub(" ", t)
    t = RECRUTEMENT_RE.sub("", RECRUTE_RE.sub("", t))
    t = squash_spaces(t).strip(" -–—:,.|")
    return t[:1].upper() + t[1:]


def clean_description(d: str) -> str:
    for rx in (URL_RE, EMAIL_RE, PHONE_RE, EMOJI_RE):
        d = rx.sub(" ", d)
    return squash_spaces(d)


def arabic_share(text: str) -> float:
    letters = LETTER_RE.findall(text)
    return len(ARABIC_RE.findall(text)) / len(letters) if letters else 0.0


def main():
    files = sorted(CLEAN_DIR.glob("*.csv"))
    if not files:
        raise SystemExit(f"No files in {CLEAN_DIR}. Run first: python -m prep.clean_sites")
    stats = {}

    # 1. merge
    df = pd.concat([pd.read_csv(f, dtype=str, keep_default_na=False) for f in files], ignore_index=True)
    stats["1. rows after merging the 3 sites"] = len(df)

    # 2. titles
    new_titles = df["title"].map(clean_title)
    stats["2. titles cleaned"] = int((new_titles != df["title"]).sum())
    df["title"] = new_titles

    # 3. descriptions
    new_desc = df["description"].map(clean_description)
    stats["3. descriptions with URL/email/phone/emoji removed"] = int((new_desc != df["description"]).sum())
    df["description"] = new_desc

    # 4. locations
    before = df["location"].replace("", pd.NA).nunique()
    df["location"] = df["location"].map(to_governorate)
    stats["4. distinct locations before -> after"] = f"{before} -> {df['location'].replace('', pd.NA).nunique()}"

    # 5. unusable offers
    too_short = df["description"].str.len() < MIN_DESC_CHARS
    arabic = df["description"].map(arabic_share) > 0.3
    stats["5a. removed: description < 100 chars"] = int(too_short.sum())
    stats["5b. removed: mostly Arabic text"] = int((arabic & ~too_short).sum())
    df = df.loc[~too_short & ~arabic]

    # 6. same offer on several sites: keep the most complete copy
    df = df.assign(_filled=(df[COLUMNS] != "").sum(axis=1), _len=df["description"].str.len())
    df = df.sort_values(["_filled", "_len"], ascending=False)
    key = df["title"].map(ascii_key) + "|" + df["company"].map(ascii_key)
    dup = key.duplicated(keep="first") & (df["company"] != "")
    stats["6. removed: same offer on several sites / reposted"] = int(dup.sum())
    df = df.loc[~dup].drop(columns=["_filled", "_len"])

    df = df.sort_values("date_posted", ascending=False)[COLUMNS]
    stats["FINAL rows ready for labeling"] = len(df)
    for site, n in df["source"].value_counts().items():
        stats[f"   from {site}"] = int(n)
    for col in ["company", "location", "contract_type", "salary", "date_posted"]:
        stats[f"   empty {col}"] = f"{(df[col] == '').mean():.0%}"

    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False, encoding="utf-8")

    width = max(map(len, stats))
    print("STEP 2 - merge + global cleaning\n")
    for k, v in stats.items():
        print(f"{k:<{width}}  {v}")
    print(f"\n-> {OUT}")


if __name__ == "__main__":
    main()
