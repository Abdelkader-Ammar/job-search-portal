"""Tanitjobs scraper (https://www.tanitjobs.com).

Listing:  /jobs/?page=N                   -> links like /job/2082986/<slug>/
Offer:    JSON-LD JobPosting (title, company, date, location, sector, description)
          + labels on the page: "Type d'emploi désiré", "Rémunération proposée"
"""
import re

from scraping.common import job_posting_ld, label_value, ld_get, run_site, soup, text_of, walk_listing

SOURCE = "tanitjobs"
BASE = "https://www.tanitjobs.com"
LIST_URL = BASE + "/jobs/?page={page}"
OFFER_RE = re.compile(r'href="(https://www\.tanitjobs\.com/job/(\d+)/[^"?]+/)"')


def list_pages(fetcher, max_pages):
    seen = set()

    def extract(html):  # past the last page the site repeats the same offers
        urls = [u for u in dict.fromkeys(m.group(1) for m in OFFER_RE.finditer(html))
                if u not in seen]
        seen.update(urls)
        return urls

    yield from walk_listing(fetcher, SOURCE, lambda p: LIST_URL.format(page=p), extract, max_pages)


def parse_offer(url, html):
    page = soup(html)
    ld = job_posting_ld(page)
    return {
        "id": f"{SOURCE}-{re.search(r'/job/(\d+)/', url).group(1)}",
        "title": ld_get(ld, "title") or text_of(page.h1),
        "company": ld_get(ld, "hiringOrganization", "name"),
        "location": ld_get(ld, "jobLocation", "address", "addressLocality"),
        "sector": ld_get(ld, "occupationalCategory"),
        "contract_type": label_value(page, "Type d'emploi"),
        "salary": label_value(page, "Rémunération proposée"),
        "date_posted": ld_get(ld, "datePosted"),
        "description": ld_get(ld, "description"),  # raw, as given by the site
        "url": url,
    }


def scrape(max_pages=60, delay=1.0):
    return run_site(SOURCE, list_pages, parse_offer, max_pages, delay)


if __name__ == "__main__":
    scrape()
