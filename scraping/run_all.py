"""Run every scraper in parallel (one thread per site, so each site keeps its own delay).

    python -m scraping.run_all                       # full scrape: all sites, 60 listing pages each
    python -m scraping.run_all --sites keejob --max-pages 2
    python -m scraping.run_all --refresh             # real-time update: new offers + clean + merge

For the pipeline / website (member C):

    from scraping.run_all import scrape_new, refresh_data
    scrape_new()      # {"keejob": 4, "tanitjobs": 7, "farojob": 0}  new offers added to data/raw/
    refresh_data()    # scrape_new() + prep.clean_sites + prep.merge -> data/processed/jobs.csv
"""
import argparse
from concurrent.futures import ThreadPoolExecutor

from scraping import farojob, keejob, tanitjobs

SITES = {"keejob": keejob, "tanitjobs": tanitjobs, "farojob": farojob}


def scrape_new(sites=None, max_pages=3, delay=1.0) -> dict[str, int]:
    """Fetch only the offers published since the last run.

    Sites list their newest offers first, so the first few listing pages are enough,
    and offers already in data/raw/ are skipped. Returns {site: number of new offers}.
    A site that fails gives 0; it never stops the other sites.
    """
    sites = sites or list(SITES)
    new = {}
    with ThreadPoolExecutor(max_workers=len(sites)) as pool:
        futures = {s: pool.submit(SITES[s].scrape, max_pages, delay) for s in sites}
        for site, fut in futures.items():
            try:
                new[site] = fut.result()
            except Exception as e:
                print(f"[{site}] FAILED: {e}")
                new[site] = 0
    return new


def refresh_data(sites=None, max_pages=3, delay=1.0) -> dict[str, int]:
    """Full update for the portal: new offers -> per-site cleaning -> merge.

    Updates data/raw/, data/clean/ and data/processed/jobs.csv.
    Returns {site: number of new offers}; if all are 0 the cleaning is skipped.
    """
    from prep import clean_sites, merge

    new = scrape_new(sites, max_pages, delay)
    if sum(new.values()):
        clean_sites.main()
        merge.main()
    else:
        print("No new offers: data/processed/jobs.csv unchanged")
    return new


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sites", nargs="+", choices=SITES, default=list(SITES))
    p.add_argument("--max-pages", type=int, default=None,
                   help="listing pages per site (default: 60, or 3 with --refresh)")
    p.add_argument("--delay", type=float, default=1.0, help="seconds between requests to the same site")
    p.add_argument("--refresh", action="store_true", help="only new offers, then clean + merge")
    args = p.parse_args(argv)

    if args.refresh:
        new = refresh_data(args.sites, args.max_pages or 3, args.delay)
    else:
        new = scrape_new(args.sites, args.max_pages or 60, args.delay)
    print(f"\nNew offers: {new}")


if __name__ == "__main__":
    main()
