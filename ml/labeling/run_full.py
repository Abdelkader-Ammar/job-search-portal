"""Generate Gemini suggestions for the development offers in jobs.csv."""

import argparse
from collections import Counter, deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from heapq import heappop, heappush
from pathlib import Path
from time import monotonic, sleep

from .files import HOLDOUT_FILE, ROOT, WORK_DIR, lock_work_dir, read_holdout, read_offers, write_offers
from .gemini import DIRECT_BASE, FLASH_LITE_MODEL, MODEL, GeminiError, load_keys, request_text
from .openrouter import NEMOTRON_MODEL, classify_openrouter_batch, load_openrouter_keys
from .prepare import description_group
from .suggest import (
    DEFAULT_BATCH_SIZE,
    REVIEW_COLUMNS,
    REVIEW_FILE,
    make_payload,
    read_saved_reviews,
    review_row,
    validate_suggestions,
)


FULL_REVIEW_FILE = "jobs_review.csv"
FULL_REVIEW_COLUMNS = (*REVIEW_COLUMNS, "gemini_model")
MAX_WORKERS = 16
DEFAULT_WORKERS = 8
MAX_RETRIES = 2
MAX_RATE_RETRIES = 4
MAX_KEY_DELAY = 300
RATE_LIMIT_DELAY = 60
KEY_REUSE_DELAY = 12
OPENROUTER_REUSE_DELAY = 3
TEMPORARY_STATUS = {408, 500, 502, 503, 504}


class ModelKeysUnavailable(GeminiError):
    """Every configured key is unavailable for this model after retries."""


def development_offers(input_path, holdout_path):
    offers = read_offers(input_path)
    holdout_ids = set(read_holdout(holdout_path))
    groups = {offer["id"]: description_group(offer) for offer in offers}
    if not holdout_ids.issubset(groups):
        raise ValueError("The input snapshot is missing reserved test IDs. Use the original input.")
    holdout_groups = {groups[offer_id] for offer_id in holdout_ids}
    return [offer for offer in offers if groups[offer["id"]] not in holdout_groups]


def classify_batch(key, batch, model=MODEL):
    if isinstance(key, tuple):
        _, worker_model, api_key, effort = key
        suggestions = classify_openrouter_batch(api_key, batch, model=worker_model, reasoning_effort=effort)
        used_model = worker_model
    else:
        url = f"{DIRECT_BASE}/models/{model}:generateContent"
        text = request_text(url, make_payload(batch), key)
        suggestions = validate_suggestions(text, batch)
        used_model = model
    return [
        {**review_row(offer, suggestions[offer["id"]]), "gemini_model": used_model}
        for offer in batch
    ]


def collect_suggestions(batches, keys, workers, stats, model=MODEL,
                        openrouter_keys=(), openrouter_model=NEMOTRON_MODEL,
                        reasoning_effort="xhigh"):
    """Schedule one request at a time per key and yield completed batches."""
    pending = deque((batch, 0) for batch in batches)
    slots = list(keys) + [
        ("openrouter", openrouter_model, key, reasoning_effort) for key in openrouter_keys
    ]
    ready = deque(slots)
    cooling = []
    key_limits = Counter()
    in_flight = {}
    failed_ids = []
    stop_error = None
    consecutive_errors = 0
    pool_workers = workers + len(openrouter_keys)

    with ThreadPoolExecutor(max_workers=max(1, pool_workers)) as executor:
        while pending or in_flight:
            while cooling and cooling[0][0] <= monotonic():
                ready.append(heappop(cooling)[1])
            while stop_error is None and pending and ready and len(in_flight) < pool_workers:
                key = ready.popleft()
                batch, retries = pending.popleft()
                future = executor.submit(classify_batch, key, batch, model)
                in_flight[future] = (key, batch, retries)

            if not in_flight:
                if stop_error is not None:
                    break
                if not cooling:
                    stop_error = ModelKeysUnavailable(
                        f"No usable keys remain for {model}: {stats['zero_quota']} with zero quota, "
                        f"{stats['daily_quota']} with exhausted daily quota, "
                        f"{stats['unavailable_keys']} otherwise unavailable."
                    )
                    break
                delay = max(0, cooling[0][0] - monotonic())
                print(f"All usable keys are cooling down; next attempt in {delay:.0f}s.", flush=True)
                sleep(delay)
                continue

            done, _ = wait(in_flight, return_when=FIRST_COMPLETED)
            for future in done:
                key, batch, retries = in_flight.pop(future)
                try:
                    rows = future.result()
                except GeminiError as error:
                    if error.rotate_key or error.status == 404:
                        pending.appendleft((batch, retries))
                        if error.status == 429:
                            stats["rate_limits"] += 1
                        if error.zero_quota:
                            stats["zero_quota"] += 1
                        elif error.daily_quota:
                            stats["daily_quota"] += 1
                        elif (error.status == 429 and key_limits[key] < MAX_RATE_RETRIES
                              and error.retry_after <= MAX_KEY_DELAY):
                            delay = max(error.retry_after, min(MAX_KEY_DELAY, RATE_LIMIT_DELAY * 2**key_limits[key]))
                            key_limits[key] += 1
                            heappush(cooling, (monotonic() + delay, key))
                        else:
                            stats["unavailable_keys"] += 1
                        continue

                    consecutive_errors += 1
                    if error.status in TEMPORARY_STATUS:
                        delay = max(5, error.retry_after)
                        if delay <= MAX_KEY_DELAY:
                            heappush(cooling, (monotonic() + delay, key))
                        else:
                            stats["unavailable_keys"] += 1
                    else:
                        ready.append(key)

                    if error.status is not None and error.status not in TEMPORARY_STATUS:
                        stop_error = error
                    elif consecutive_errors >= max(12, 2 * pool_workers):
                        stop_error = GeminiError(f"Repeated API errors without a successful batch: {error}")
                    elif error.status is None and not error.connection_error and len(batch) > 1:
                        pending.extendleft(([offer], 0) for offer in reversed(batch))
                        stats["split_batches"] += 1
                    elif retries < MAX_RETRIES:
                        pending.append((batch, retries + 1))
                    else:
                        failed_ids.extend(offer["id"] for offer in batch)
                        print(f"Could not finish {len(batch)} offer(s): {error}", flush=True)
                else:
                    reuse_delay = OPENROUTER_REUSE_DELAY if isinstance(key, tuple) else KEY_REUSE_DELAY
                    heappush(cooling, (monotonic() + reuse_delay, key))
                    key_limits.pop(key, None)
                    consecutive_errors = 0
                    stats["saved_batches"] += 1
                    yield rows

    if stop_error is not None:
        raise stop_error
    if failed_ids:
        examples = ", ".join(failed_ids[:5])
        raise GeminiError(f"{len(failed_ids)} offers remain after retries, including {examples}.")


def write_reviews(output, offers, saved):
    write_offers(output, FULL_REVIEW_COLUMNS, (saved[offer["id"]] for offer in offers if offer["id"] in saved))


def label_remaining(model, offers, saved, output, keys, workers, batch_size,
                    openrouter_keys=(), openrouter_model=NEMOTRON_MODEL,
                    reasoning_effort="xhigh"):
    remaining = [offer for offer in offers if offer["id"] not in saved]
    extra = (
        f" + {len(openrouter_keys)} OpenRouter workers ({openrouter_model}, effort={reasoning_effort})"
        if openrouter_keys else ""
    )
    print(f"{model}: {len(saved)}/{len(offers)} saved. Sending {len(remaining)} offers in batches of up to "
          f"{batch_size} using {workers} Gemini workers ({len(keys)} keys){extra}.", flush=True)
    batches = (remaining[index:index + batch_size] for index in range(0, len(remaining), batch_size))
    stats = Counter()
    next_report = len(saved) + batch_size
    start = monotonic()
    for rows in collect_suggestions(
        batches, keys, workers, stats, model,
        openrouter_keys=openrouter_keys, openrouter_model=openrouter_model,
        reasoning_effort=reasoning_effort,
    ):
        saved.update((row["id"], row) for row in rows)
        write_reviews(output, offers, saved)
        if len(saved) >= next_report or len(saved) == len(offers):
            print(f"{model}: saved {len(saved)}/{len(offers)} ({monotonic() - start:.0f}s; "
                  f"{stats['rate_limits']} rate limits, {stats['split_batches']} split batches).", flush=True)
            next_report = len(saved) + 90


def run_full(input_path, work_dir, keys_file, workers, batch_size, *, model=MODEL, fallback_lite=False,
             openrouter_keys_file=None, openrouter_model=NEMOTRON_MODEL, reasoning_effort="xhigh"):
    offers = development_offers(input_path, work_dir / HOLDOUT_FILE)
    offers_by_id = {offer["id"]: offer for offer in offers}
    output = work_dir / FULL_REVIEW_FILE
    saved = read_saved_reviews(output, offers_by_id)
    pilot = read_saved_reviews(work_dir / REVIEW_FILE, offers_by_id)
    original_count = len(saved)
    for offer_id, row in pilot.items():
        saved.setdefault(offer_id, row)
    # The pilot and all checkpoints predating this column used regular Flash.
    legacy_rows = [row for row in saved.values() if "gemini_model" not in row]
    for row in legacy_rows:
        row["gemini_model"] = MODEL
    if any(not row["gemini_model"] for row in saved.values()):
        raise ValueError(f"{output}: an existing suggestion is missing its model.")
    if not output.exists() or len(saved) != original_count or legacy_rows:
        write_reviews(output, offers, saved)

    if len(saved) == len(offers):
        print(f"All {len(offers)} eligible offers already saved: {output}")
        return

    keys = load_keys(keys_file) if workers > 0 else []
    workers = min(workers, len(keys))
    openrouter_keys = load_openrouter_keys(openrouter_keys_file) if openrouter_keys_file is not None else ()
    if not keys and not openrouter_keys:
        raise ValueError("Configure at least one Gemini worker or OpenRouter key file.")
    try:
        label_remaining(
            model, offers, saved, output, keys, workers, batch_size,
            openrouter_keys=openrouter_keys, openrouter_model=openrouter_model,
            reasoning_effort=reasoning_effort,
        )
    except ModelKeysUnavailable as error:
        if not fallback_lite or model == FLASH_LITE_MODEL:
            raise
        print(f"{error} Switching remaining offers to {FLASH_LITE_MODEL}.", flush=True)
        label_remaining(
            FLASH_LITE_MODEL, offers, saved, output, keys, workers, batch_size,
            openrouter_keys=openrouter_keys, openrouter_model=openrouter_model,
            reasoning_effort=reasoning_effort,
        )
    print(f"Saved {len(saved)} eligible offers to {output}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/processed/jobs.csv")
    parser.add_argument("--work-dir", type=Path, default=WORK_DIR)
    parser.add_argument("--keys-file", type=Path, default=ROOT / "apikeys.csv")
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS)
    parser.add_argument("--batch-size", type=int, choices=(1, 2, 3), default=DEFAULT_BATCH_SIZE)
    parser.add_argument("--openrouter-keys-file", type=Path,
                        help="Optional CSV of OpenRouter API keys; launches one Nemotron worker per key.")
    parser.add_argument("--openrouter-model", default=NEMOTRON_MODEL)
    parser.add_argument("--reasoning-effort", choices=("minimal", "low", "medium", "high", "xhigh", "max"),
                        default="xhigh")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--model", choices=(MODEL, FLASH_LITE_MODEL), default=MODEL,
                           help="Use only this model for unsaved offers (default: regular Flash).")
    selection.add_argument("--fallback-lite", action="store_true",
                           help="Try Flash-Lite only after all configured keys are unavailable for regular Flash.")
    args = parser.parse_args()
    if not 0 <= args.workers <= MAX_WORKERS:
        parser.error(f"--workers must be between 0 and {MAX_WORKERS}")
    if not (args.work_dir / HOLDOUT_FILE).is_file():
        parser.exit(1, "Prepare the blind test IDs first with python -m ml.labeling.prepare.\n")
    try:
        with lock_work_dir(args.work_dir):
            run_full(args.input, args.work_dir, args.keys_file, args.workers, args.batch_size,
                     model=args.model, fallback_lite=args.fallback_lite,
                     openrouter_keys_file=args.openrouter_keys_file,
                     openrouter_model=args.openrouter_model,
                     reasoning_effort=args.reasoning_effort)
    except (OSError, ValueError, GeminiError) as error:
        parser.exit(1, f"{error} Saved rows are retained; rerun to resume.\n")


if __name__ == "__main__":
    main()
