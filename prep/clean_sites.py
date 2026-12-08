"""STEP 1 - clean each site's raw file on its own.

    data/raw/<site>.csv  ->  data/clean/<site>.csv

For every site:
  1. HTML tags and extra spaces removed from all text columns
  2. Dates -> YYYY-MM-DD   ("2 octobre 2026", "2026-11-09T08:56:13+01:00" -> "2026-11-09")
  3. Contract -> CDI / CDD / SIVP / Stage / Freelance / ""
  4. Salary placeholders ("Non communiqué", "Confidentiel"...) -> ""
  5. Duplicates inside the site removed (same id, then same title+company+description = repost)

Run:  python -m prep.clean_sites
"""
import re
from pathlib import Path

import pandas as pd

from prep.utils import COLUMNS, ascii_key, has_html, squash_spaces, strip_html

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
CLEAN_DIR = ROOT / "data" / "clean"

TEXT_COLUMNS = ["title", "company", "location", "sector", "contract_type", "salary", "description"]

FRENCH_MONTHS = {
    "janvier": 1, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7,
    "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "decembre": 12,
}

NO_SALARY = {"", "non communique", "confidentiel", "a negocier", "a discuter", "selon profil", "selon experience"}


def to_iso_date(value: str) -> str:
    value = (value or "").strip()
    m = re.match(r"(\d{4}-\d{2}-\d{2})", value)
    if m:
        return m.group(1)
    m = re.search(r"(\d{1,2})\s+([a-z]+)\s+(\d{4})", ascii_key(value))
    if m and m.group(2) in FRENCH_MONTHS:
        return f"{int(m.group(3)):04d}-{FRENCH_MONTHS[m.group(2)]:02d}-{int(m.group(1)):02d}"
    return ""


def to_contract(value: str) -> str:
    v = ascii_key(value)
    for key, label in [("sivp", "SIVP"), ("cdi", "CDI"), ("cdd", "CDD"), ("stage", "Stage"),
                       ("freelance", "Freelance"), ("independant", "Freelance")]:
        if re.search(rf"\b{key}\b", v):
            return label
    return ""


def to_salary(value: str) -> str:
    return "" if ascii_key(value) in NO_SALARY else value


def farojob_sector(value: str) -> str:
    """'job_category-genie-electrique job_category-energie' -> 'genie electrique, energie'."""
    return ", ".join(c.replace("job_category-", "").replace("-", " ") for c in value.split())


def clean_site(path: Path) -> dict:
    source = path.stem
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    stats = {"source": source, "raw rows": len(df)}

    # 1. HTML + spaces
    stats["descriptions with HTML tags"] = int(df["description"].map(has_html).sum())
    for col in TEXT_COLUMNS:
        df[col] = df[col].map(strip_html).map(squash_spaces)
    if source == "farojob":
        df["sector"] = df["sector"].map(farojob_sector)

    # 2. dates
    dates = df["date_posted"].map(to_iso_date)
    stats["dates reformatted"] = int((dates != df["date_posted"]).sum())
    stats["dates unreadable"] = int(((dates == "") & (df["date_posted"] != "")).sum())
    df["date_posted"] = dates

    # 3. contract
    raw_contracts = df["contract_type"].copy()
    df["contract_type"] = df["contract_type"].map(to_contract)
    stats["contract values before"] = int(raw_contracts.replace("", pd.NA).nunique())
    stats["contract values after"] = int(df["contract_type"].replace("", pd.NA).nunique())

    # 4. salary placeholders
    salaries = df["salary"].map(to_salary)
    stats["salary placeholders emptied"] = int(((salaries == "") & (df["salary"] != "")).sum())
    df["salary"] = salaries

    # 5. duplicates inside the site
    n = len(df)
    df = df.drop_duplicates(subset="id", keep="last")
    stats["duplicate ids removed"] = n - len(df)
    n = len(df)
    key = df["title"].map(ascii_key) + "|" + df["company"].map(ascii_key) + "|" + df["description"].map(ascii_key)
    df = df.loc[~key.duplicated(keep="first")]
    stats["reposts removed (same title+company+text)"] = n - len(df)

    stats["clean rows"] = len(df)
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    df[COLUMNS].to_csv(CLEAN_DIR / path.name, index=False, encoding="utf-8")
    return stats


def main():
    files = sorted(RAW_DIR.glob("*.csv"))
    if not files:
        raise SystemExit(f"No raw files in {RAW_DIR}. Run: python -m scraping.run_all")
    table = pd.DataFrame([clean_site(f) for f in files]).set_index("source").T
    print("STEP 1 - per-site cleaning\n")
    print(table.to_string())
    print(f"\n-> {CLEAN_DIR}\\<site>.csv")


if __name__ == "__main__":
    main()
