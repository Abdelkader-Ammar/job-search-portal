"""Farojob scraper (https://www.farojob.net). WordPress site, no JSON-LD.

Listing:  /jobs/page/N/  -> one card per offer with company, location, date, categories
Offer:    title (<h1>) and description ([itemprop=description])

Offer pages also show "related job" cards using the same CSS classes as the offer, so the
metadata is read from the listing card and only the title/description from the offer page.
"""
from scraping.common import run_site, soup, text_of, walk_listing

SOURCE = "farojob"
BASE = "https://www.farojob.net"
LIST_URL = BASE + "/jobs/page/{page}/"

_cards: dict[str, dict] = {}  # offer url -> values read from its listing card


def _parse_card(article):
    link = article.select_one('a[href^="https://www.farojob.net/jobs/"]')
    if not link:
        return None
    classes = article.get("class", [])
    return link["href"], {
        "post_id": next((c[5:] for c in classes if c.startswith("post-")), ""),
        "company": text_of(article.select_one(".job-company")),
        "location": text_of(article.select_one(".job-location")),
        # categories only exist as CSS classes: "job_category-genie-electrique ..."
        "sector": " ".join(c for c in classes if c.startswith("job_category-")),
        "date_posted": text_of(article.select_one(".job-date__posted")),
    }


def list_pages(fetcher, max_pages):
    def extract(html):
        urls = []
        for art in soup(html).find_all("article", class_="noo_job"):
            parsed = _parse_card(art)
            if parsed and parsed[0] not in _cards:
                _cards[parsed[0]] = parsed[1]
                urls.append(parsed[0])
        return urls

    def url_for(page):
        return BASE + "/jobs/" if page == 1 else LIST_URL.format(page=page)

    yield from walk_listing(fetcher, SOURCE, url_for, extract, max_pages)


def parse_offer(url, html):
    page = soup(html)
    card = _cards.get(url, {})
    body_classes = page.body.get("class", []) if page.body else []
    post_id = next((c[7:] for c in body_classes if c.startswith("postid-")), "") or card.get("post_id")
    desc = page.select_one("[itemprop=description]") or page.select_one(".job-desc")
    return {
        "id": f"{SOURCE}-{post_id or url.rstrip('/').split('/')[-1]}",
        "title": text_of(page.h1),
        "company": card.get("company", ""),
        "location": card.get("location", ""),
        "sector": card.get("sector", ""),
        "contract_type": "",  # Farojob does not show a contract type
        "salary": "",         # Farojob does not show salaries
        "date_posted": card.get("date_posted", ""),
        "description": str(desc) if desc else "",  # raw HTML of the description block
        "url": url,
    }


def scrape(max_pages=60, delay=1.0):
    return run_site(SOURCE, list_pages, parse_offer, max_pages, delay)


if __name__ == "__main__":
    scrape()
