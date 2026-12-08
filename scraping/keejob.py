"""Keejob scraper (https://www.keejob.com).

Listing:  /offres-emploi/?page=N          -> links like /offres-emploi/250667/<slug>/
Offer:    JSON-LD JobPosting (title, company, date, location, description)
          + labels on the page: "Type de contrat", "Salaire proposé", "Secteur:"
"""
import re

from scraping.common import job_posting_ld, label_value, ld_get, run_site, soup, text_of, walk_listing

SOURCE = "keejob"
BASE = "https://www.keejob.com"
LIST_URL = BASE + "/offres-emploi/?page={page}"
OFFER_RE = re.compile(r'href="(/offres-emploi/(\d+)/[^"?]+/)')


def list_pages(fetcher, max_pages):
    seen = set()

    def extract(html):
        urls = [u for u in dict.fromkeys(BASE + m.group(1) for m in OFFER_RE.finditer(html))
                if u not in seen]
        seen.update(urls)
        return urls

    yield from walk_listing(fetcher, SOURCE, lambda p: LIST_URL.format(page=p), extract, max_pages)


def parse_offer(url, html):
    page = soup(html)
    ld = job_posting_ld(page)
    site_id = ld_get(ld, "identifier", "value") or re.search(r"/(\d+)/", url).group(1)
    return {
        "id": f"{SOURCE}-{site_id}",
        "title": ld_get(ld, "title") or text_of(page.h1),
        "company": ld_get(ld, "hiringOrganization", "name"),
        "location": ld_get(ld, "jobLocation", "address", "addressLocality"),
        "sector": label_value(page, "Secteur:"),
        "contract_type": label_value(page, "Type de contrat"),
        "salary": label_value(page, "Salaire proposé"),
        "date_posted": ld_get(ld, "datePosted"),
        "description": ld_get(ld, "description"),  # raw HTML, as given by the site
        "url": url,
    }


def scrape(max_pages=60, delay=1.0):
    return run_site(SOURCE, list_pages, parse_offer, max_pages, delay)


if __name__ == "__main__":
    scrape()
