"""Shared scraping tools: download pages politely, find values in them, save RAW rows.

The scrapers do NOT clean anything: every value is stored exactly as the website shows it
(dates like "2 octobre 2026", salaries like "Non communiqué", descriptions with HTML tags...).
All cleaning happens later in prep/.
"""
import json
import re
import time
import warnings
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests
from bs4 import BeautifulSoup, MarkupResemblesLocatorWarning, XMLParsedAsHTMLWarning

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)
warnings.filterwarnings("ignore", category=MarkupResemblesLocatorWarning)

COLUMNS = [
    "id", "title", "company", "location", "sector", "contract_type", "salary",
    "date_posted", "description", "url", "source", "scraped_at",
]

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    ),
    "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
}


class Fetcher:
    """Downloads pages, waiting `delay` seconds between two requests, with retries."""

    def __init__(self, delay: float = 1.0, retries: int = 3, timeout: int = 30):
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        self.delay = delay
        self.retries = retries
        self.timeout = timeout
        self._last = 0.0

    def get(self, url: str) -> str | None:
        for attempt in range(1, self.retries + 1):
            wait = self.delay - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            try:
                r = self.session.get(url, timeout=self.timeout)
                if r.status_code == 404:
                    print(f"    [404] {url}")
                    return None
                r.raise_for_status()
                r.encoding = "utf-8"
                return r.text
            except requests.RequestException as e:
                print(f"    [retry {attempt}/{self.retries}] {url}: {e}")
                time.sleep(2 * attempt)
        return None


def soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "html.parser")


def text_of(el) -> str:
    """Visible text of an HTML element, as shown on the page (no cleaning)."""
    return el.get_text("\n", strip=True) if el is not None else ""


def job_posting_ld(page: BeautifulSoup) -> dict:
    """The schema.org JobPosting block (JSON-LD) hidden in the page for Google, or {}."""
    for tag in page.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "", strict=False)
        except json.JSONDecodeError:
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data])
        for it in items:
            if isinstance(it, dict) and it.get("@type") == "JobPosting":
                return it
    return {}


def ld_get(ld: dict, *path) -> str:
    """Safe nested lookup in the JSON-LD: ld_get(ld, "hiringOrganization", "name")."""
    node = ld
    for key in path:
        if isinstance(node, list):
            node = node[0] if node else {}
        node = node.get(key, "") if isinstance(node, dict) else ""
    if isinstance(node, list):
        node = ", ".join(map(str, node))
    return "" if isinstance(node, dict) else str(node)


def label_value(page: BeautifulSoup, label: str) -> str:
    """Value written next to a label on the page, e.g. "Type de contrat" -> "CDI"."""
    pattern = re.compile(r"^\s*" + re.escape(label), re.I)
    for el in page.find_all(["h3", "dt", "span", "strong", "th"]):
        if pattern.match(el.get_text(" ", strip=True)):
            nxt = el.find_next_sibling()
            if nxt is not None:
                return text_of(nxt)
            # "<p><span>Secteur:</span> value</p>": the value is the rest of the parent's text
            return pattern.sub("", el.parent.get_text(" ", strip=True), count=1).strip()
    return ""


def walk_listing(fetcher, source, url_for_page, extract_urls, max_pages, max_failures=3):
    """Go through listing pages 1, 2, 3... and yield the offer links found on them.

    Stops at the first page that downloads fine but has no new offers (end of the list).
    A page that fails to download is skipped; only `max_failures` failures in a row stop it.
    """
    failures = 0
    for page in range(1, max_pages + 1):
        html = fetcher.get(url_for_page(page))
        if html is None:
            failures += 1
            print(f"[{source}] page {page}: download failed ({failures}/{max_failures})")
            if failures >= max_failures:
                break
            continue
        failures = 0
        urls = extract_urls(html)
        print(f"[{source}] page {page}: {len(urls)} new offers")
        if not urls:
            break
        yield from urls


def raw_path(source: str) -> Path:
    return RAW_DIR / f"{source}.csv"


def already_scraped_urls(source: str) -> set[str]:
    path = raw_path(source)
    if not path.exists():
        return set()
    return set(pd.read_csv(path, dtype=str, keep_default_na=False, usecols=["url"])["url"])


def append_raw(rows: list[dict], source: str) -> None:
    """Append rows to data/raw/<source>.csv as they are (no deduplication, no cleaning)."""
    if not rows:
        return
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    path = raw_path(source)
    pd.DataFrame(rows, columns=COLUMNS).to_csv(
        path, mode="a", header=not path.exists(), index=False, encoding="utf-8")


def run_site(source: str, list_pages, parse_offer, max_pages: int, delay: float,
             save_every: int = 50) -> int:
    """Main loop for one site: listing pages -> offer links -> download -> extract -> save.

    Offers already in the raw file are not downloaded again, so a second run only
    fetches the new offers (that is what makes the periodic "real-time" refresh cheap).
    Returns the number of new offers saved.
    """
    fetcher = Fetcher(delay=delay)
    known = already_scraped_urls(source)
    pending, done, n_new, n_fail = [], set(), 0, 0
    print(f"[{source}] {len(known)} offers already in the raw file")
    for url in list_pages(fetcher, max_pages):
        if url in known or url in done:
            continue
        done.add(url)
        html = fetcher.get(url)
        if not html:
            n_fail += 1
            continue
        try:
            row = parse_offer(url, html)
        except Exception as e:  # one broken page must not stop the whole run
            print(f"    [parse error] {url}: {e}")
            n_fail += 1
            continue
        if not row or not row.get("title"):
            n_fail += 1
            continue
        row["source"] = source
        row["scraped_at"] = datetime.now().replace(microsecond=0).isoformat()
        pending.append(row)
        n_new += 1
        if len(pending) >= save_every:
            append_raw(pending, source)
            pending = []
            print(f"[{source}] {n_new} new offers saved so far")
    append_raw(pending, source)
    print(f"[{source}] done: {n_new} new, {n_fail} failed -> {raw_path(source)}")
    return n_new
