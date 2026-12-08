"""Export confirmed labels into data/labeled/jobs_labeled.csv in the 13-column data contract."""

import argparse
import random
from collections import Counter, defaultdict
from pathlib import Path

from .files import HOLDOUT_FILE, ROOT, WORK_DIR, read_holdout, read_offers, write_offers
from .run_full import FULL_REVIEW_COLUMNS, FULL_REVIEW_FILE
from .suggest import CATEGORY_GUIDE


PROCESSED_COLUMNS = (
    "id", "title", "company", "location", "sector", "contract_type",
    "salary", "date_posted", "description", "url", "source", "scraped_at",
)
LABELED_COLUMNS = (*PROCESSED_COLUMNS, "category")
DEFAULT_OUT = WORK_DIR / "jobs_labeled.csv"
DEFAULT_DUP_GROUPS = ROOT / "data" / "processed" / "dup_groups.csv"


def _load_dup_groups(path: Path | None) -> dict[str, str]:
    if path is None or not path.exists():
        return {}
    rows = read_offers(path, ("id", "dup_group"))
    return {row["id"]: row["dup_group"] for row in rows if row["dup_group"].strip()}


def _pick_label(row, *, accept_suggested=False):
    label = row["category"].strip()
    if label:
        return label
    if accept_suggested:
        return row["suggested_category"].strip()
    return ""


def export_labeled(
    input_path: Path,
    work_dir: Path,
    output_path: Path,
    *,
    dup_groups_path: Path | None = DEFAULT_DUP_GROUPS,
    dedup_dev: bool = True,
    dev_sample_size: int = 240,
    accept_suggested_dev: bool = False,
    accept_suggested_holdout: bool = False,
    seed: int = 42,
):
    raw_jobs = {row["id"]: row for row in read_offers(input_path, PROCESSED_COLUMNS)}
    holdout_ids = read_holdout(work_dir / HOLDOUT_FILE)
    holdout_set = set(holdout_ids)
    dup_map = _load_dup_groups(dup_groups_path)
    holdout_dup_groups = {dup_map[oid] for oid in holdout_ids if oid in dup_map}

    dev_rows = read_offers(work_dir / FULL_REVIEW_FILE, FULL_REVIEW_COLUMNS)
    abst_path = work_dir / "abstentions_nemotron.csv"
    abst_by_id = (
        {row["id"]: row for row in read_offers(abst_path, FULL_REVIEW_COLUMNS)}
        if abst_path.exists() else {}
    )
    holdout_review_path = work_dir / "holdout_review.csv"
    holdout_by_id = (
        {row["id"]: row for row in read_offers(holdout_review_path, FULL_REVIEW_COLUMNS)}
        if holdout_review_path.exists() else {}
    )

    dev_labeled = []
    seen_dev_groups = set()
    skipped_holdout_twins = 0
    skipped_dev_twins = 0
    for row in dev_rows:
        oid = row["id"]
        if oid in holdout_set:
            continue
        grp = dup_map.get(oid)
        if grp and grp in holdout_dup_groups:
            skipped_holdout_twins += 1
            continue
        label = _pick_label(row, accept_suggested=accept_suggested_dev)
        if not label and oid in abst_by_id:
            label = _pick_label(abst_by_id[oid], accept_suggested=accept_suggested_dev)
        if label in CATEGORY_GUIDE:
            if dedup_dev and grp:
                if grp in seen_dev_groups:
                    skipped_dev_twins += 1
                    continue
                seen_dev_groups.add(grp)
            dev_labeled.append((oid, label))

    if dup_map:
        print(f"Near-duplicate cleanup: removed {skipped_holdout_twins} holdout-group twins, "
              f"{skipped_dev_twins} within-dev twins.")

    if dev_sample_size and len(dev_labeled) > dev_sample_size:
        by_cat = defaultdict(list)
        for oid, cat in dev_labeled:
            by_cat[cat].append((oid, cat))
        rng = random.Random(seed)
        for items in by_cat.values():
            rng.shuffle(items)
        picked = []
        # Guarantee up to 25 per rare/common category first, then fill proportionally
        min_per_cat = max(1, min(25, dev_sample_size // len(by_cat)))
        leftovers = []
        for cat in sorted(by_cat):
            items = by_cat[cat]
            picked.extend(items[:min_per_cat])
            leftovers.extend(items[min_per_cat:])
        rng.shuffle(leftovers)
        needed = max(0, dev_sample_size - len(picked))
        picked.extend(leftovers[:needed])
        dev_selected = picked[:dev_sample_size]
    else:
        dev_selected = dev_labeled

    holdout_selected = []
    for oid in holdout_ids:
        row = holdout_by_id.get(oid)
        if row is None:
            continue
        label = _pick_label(row, accept_suggested=accept_suggested_holdout)
        if label in CATEGORY_GUIDE:
            holdout_selected.append((oid, label))

    combined = dev_selected + holdout_selected
    out_rows = []
    for oid, label in combined:
        base = dict(raw_jobs[oid])
        base["category"] = label
        out_rows.append(base)

    write_offers(output_path, LABELED_COLUMNS, out_rows)
    print(f"Exported {len(out_rows)} rows ({len(dev_selected)} dev + {len(holdout_selected)} holdout) -> {output_path}")
    print("Dev categories:", dict(Counter(cat for _, cat in dev_selected)))
    print("Holdout categories:", dict(Counter(cat for _, cat in holdout_selected)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/processed/jobs.csv")
    parser.add_argument("--work-dir", type=Path, default=WORK_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--dup-groups", type=Path, default=DEFAULT_DUP_GROUPS)
    parser.add_argument("--no-dedup-dev", action="store_true",
                        help="Keep multiple dev rows per dup_group (holdout twins are still excluded).")
    parser.add_argument("--dev-sample-size", type=int, default=240,
                        help="Number of dev rows to sample (0 = keep all labeled dev rows).")
    parser.add_argument("--accept-suggested-dev", action="store_true",
                        help="Fall back to suggested_category when human category is blank (dev).")
    parser.add_argument("--accept-suggested-holdout", action="store_true",
                        help="Fall back to suggested_category when human category is blank (holdout).")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    export_labeled(
        args.input,
        args.work_dir,
        args.output,
        dup_groups_path=args.dup_groups,
        dedup_dev=not args.no_dedup_dev,
        dev_sample_size=args.dev_sample_size,
        accept_suggested_dev=args.accept_suggested_dev,
        accept_suggested_holdout=args.accept_suggested_holdout,
        seed=args.seed,
    )


if __name__ == "__main__":
    main()
