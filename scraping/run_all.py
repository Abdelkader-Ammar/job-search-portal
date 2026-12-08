"""Run every scraper in parallel (one thread per site, so each site keeps its own delay).

    python -m scraping.run_all                       # all sites, 60 listing pages each
    python -m scraping.run_all --sites keejob --max-pages 2
"""
import argparse
from concurrent.futures import ThreadPoolExecutor

from scraping import farojob, keejob, tanitjobs

SITES = {"keejob": keejob, "tanitjobs": tanitjobs, "farojob": farojob}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sites", nargs="+", choices=SITES, default=list(SITES))
    p.add_argument("--max-pages", type=int, default=60, help="listing pages per site")
    p.add_argument("--delay", type=float, default=1.0, help="seconds between requests to the same site")
    args = p.parse_args(argv)

    with ThreadPoolExecutor(max_workers=len(args.sites)) as pool:
        futures = {s: pool.submit(SITES[s].scrape, args.max_pages, args.delay) for s in args.sites}
        for site, fut in futures.items():
            try:
                fut.result()
            except Exception as e:
                print(f"[{site}] FAILED: {e}")


if __name__ == "__main__":
    main()
