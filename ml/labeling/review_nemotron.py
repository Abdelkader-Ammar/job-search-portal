"""Run Nemotron (OpenRouter, xhigh effort) on abstentions and holdout offers for review."""

import argparse
from collections import Counter
from pathlib import Path

from .files import HOLDOUT_FILE, OFFER_COLUMNS, ROOT, WORK_DIR, read_holdout, read_offers, write_offers
from .openrouter import NEMOTRON_MODEL, load_openrouter_keys
from .run_full import FULL_REVIEW_COLUMNS, FULL_REVIEW_FILE, collect_suggestions
from .suggest import REVIEW_COLUMNS, read_saved_reviews


HOLDOUT_REVIEW_FILE = "holdout_review.csv"
ABSTENTIONS_FILE = "abstentions_nemotron.csv"


def run_nemotron_pool(offers, output_path, existing_by_id, keys, workers, batch_size, effort):
    pending = [offer for offer in offers if offer["id"] not in existing_by_id]
    if not pending:
        print(f"All {len(offers)} offers already saved: {output_path}")
        return existing_by_id

    print(f"Sending {len(pending)} offers to {NEMOTRON_MODEL} (effort={effort}) "
          f"with {len(keys)} OpenRouter workers...", flush=True)
    batches = (pending[i:i + batch_size] for i in range(0, len(pending), batch_size))
    stats = Counter()
    for rows in collect_suggestions(
        batches, [], 0, stats,
        openrouter_keys=keys,
        openrouter_model=NEMOTRON_MODEL,
        reasoning_effort=effort,
    ):
        existing_by_id.update((row["id"], row) for row in rows)
        ordered = [existing_by_id[o["id"]] for o in offers if o["id"] in existing_by_id]
        write_offers(output_path, FULL_REVIEW_COLUMNS, ordered)
        print(f"Saved {len(existing_by_id)}/{len(offers)}: {output_path}", flush=True)
    return existing_by_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/processed/jobs.csv")
    parser.add_argument("--work-dir", type=Path, default=WORK_DIR)
    parser.add_argument("--openrouter-keys-file", type=Path, default=ROOT / "openrouter-keys.csv")
    parser.add_argument("--batch-size", type=int, choices=(1, 2, 3), default=3)
    parser.add_argument("--reasoning-effort", default="xhigh")
    parser.add_argument("--target", choices=("abstentions", "holdout", "both"), default="both")
    args = parser.parse_args()

    keys = load_openrouter_keys(args.openrouter_keys_file)

    if args.target in ("abstentions", "both"):
        full_review = read_offers(args.work_dir / FULL_REVIEW_FILE, FULL_REVIEW_COLUMNS)
        abstained = [
            {col: row[col] for col in OFFER_COLUMNS}
            for row in full_review
            if not row["suggested_category"].strip()
        ]
        abst_path = args.work_dir / ABSTENTIONS_FILE
        abst_by_id = {o["id"]: o for o in abstained}
        existing_abst = read_saved_reviews(abst_path, abst_by_id)
        run_nemotron_pool(
            abstained, abst_path, existing_abst, keys, len(keys),
            args.batch_size, args.reasoning_effort,
        )

    if args.target in ("holdout", "both"):
        all_jobs = {row["id"]: row for row in read_offers(args.input)}
        holdout_ids = read_holdout(args.work_dir / HOLDOUT_FILE)
        holdout_offers = [
            {col: all_jobs[oid][col] for col in OFFER_COLUMNS}
            for oid in holdout_ids
        ]
        holdout_path = args.work_dir / HOLDOUT_REVIEW_FILE
        holdout_by_id = {o["id"]: o for o in holdout_offers}
        existing_holdout = read_saved_reviews(holdout_path, holdout_by_id)
        run_nemotron_pool(
            holdout_offers, holdout_path, existing_holdout, keys, len(keys),
            args.batch_size, args.reasoning_effort,
        )


if __name__ == "__main__":
    main()
