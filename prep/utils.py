"""Small text helpers shared by the two cleaning steps."""
import re
import unicodedata
import warnings

from bs4 import BeautifulSoup, MarkupResemblesLocatorWarning

warnings.filterwarnings("ignore", category=MarkupResemblesLocatorWarning)

COLUMNS = [
    "id", "title", "company", "location", "sector", "contract_type", "salary",
    "date_posted", "description", "url", "source", "scraped_at",
]

TAG_RE = re.compile(r"<[a-zA-Z/!][^>]*>")


def has_html(s: str) -> bool:
    return bool(TAG_RE.search(s or ""))


def strip_html(s: str) -> str:
    """'<p>Nous <b>recrutons</b></p>' -> 'Nous recrutons'."""
    if not s:
        return ""
    if has_html(s):
        s = BeautifulSoup(s, "html.parser").get_text(" ")
    return s


def squash_spaces(s: str) -> str:
    """Collapse newlines / tabs / repeated spaces into single spaces."""
    return re.sub(r"\s+", " ", s or "").strip()


def ascii_key(s: str) -> str:
    """Lowercase, no accents, only letters/digits/spaces: used to compare strings."""
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
