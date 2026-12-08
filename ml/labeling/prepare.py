"""Reserve the blind test set and prepare a development-only labeling pilot."""

import argparse
import random
import re
import unicodedata
from collections import Counter
from pathlib import Path

from .files import (
    HOLDOUT_FILE,
    OFFER_COLUMNS,
    PILOT_FILE,
    PILOT_SIZE,
    ROOT,
    WORK_DIR,
    atomic_write,
    lock_work_dir,
    read_holdout,
    read_offers,
    write_offers,
)


HOLDOUT_COUNTS = {"tanitjobs": 42, "keejob": 27, "farojob": 11}
SEED = 42
CLINICAL_COUNT = 3
CLINICAL_SEARCH = re.compile(
    r"^(?:infirmi\w*|sage femme|kinesitherapeu\w*|medecin (?:generaliste|specialiste|urgentiste)|aide soign\w*)\b"
)

# Searches make the pilot varied. They do not assign labels or go to Gemini.
ROLE_SEARCHES = (
    r"\b(?:data (?:scientist|analyst\w*|engineer|science)|machine learning|intelligence artificielle|ingenieur ia|business intelligence|decisionnel)\b",
    r"\b(?:developpeu\w*|devops|cybersecurite|informatique|systemes et reseaux)\b",
    r"\b(?:comptab\w*|financ\w*|auditeur\w*|fiscal\w*)\b",
    r"\b(?:commerci\w*|marketing|prospection|vendeu\w*|vente)\b",
    r"\b(?:teleconseill\w*|service clients?|support clients?|centre d appels?|sav)\b",
    r"\b(?:maintenance|production|industri\w*|genie civil|automaticien\w*)\b",
    r"\b(?:ressources humaines|administrati\w*|rh|recruteu\w*|assistant\w* de direction)\b",
    r"\b(?:infirmi\w*|pharmaci\w*|medical\w*|sage femme|medecin\w*)\b",
    r"\b(?:cuisini\w*|chauffeur\w*|serveu\w*|gardien\w*|magasinier\w*)\b",
)
BOUNDARY_SEARCHES = (
    r"\b(?:teleprospect\w*|technico commercial|recouvrement|chauffeur vendeur|maintenance informatique)\b",
    r"\b(?:prospection|commerci\w*|administrati\w*|pfe)\b.*\b(?:data|ia|intelligence artificielle)\b",
)


def normalized_words(text):
    folded = unicodedata.normalize("NFKD", text.casefold())
    without_accents = "".join(char for char in folded if not unicodedata.combining(char))
    return " ".join(re.findall(r"\w+", without_accents))


def description_group(offer):
    return normalized_words(offer["description"]) or f"id:{offer['id']}"


def take_distinct(offers, groups, used_groups, count):
    """Take up to count offers without reusing an identical description."""
    selected = []
    for offer in offers:
        if len(selected) == count:
            break
        group = groups[offer["id"]]
        if group in used_groups:
            continue
        used_groups.add(group)
        selected.append(offer)
    return selected


def select_holdout(offers, groups):
    holdout = []
    used_groups = set()
    for source, count in HOLDOUT_COUNTS.items():
        pool = (offer for offer in offers if offer["source"] == source)
        selected = take_distinct(pool, groups, used_groups, count)
        if len(selected) != count:
            raise ValueError(f"Not enough distinct {source} offers to reserve {count} for testing")
        holdout.extend(offer["id"] for offer in selected)
    return holdout


def select_pilot(offers, groups, holdout_ids):
    used_groups = {groups[offer_id] for offer_id in holdout_ids}
    by_title = [(offer, normalized_words(offer["title"])) for offer in offers]
    selected = []
    for pattern in (*BOUNDARY_SEARCHES, *ROLE_SEARCHES):
        search = re.compile(pattern)
        pool = (offer for offer, title in by_title if search.search(title))
        selected.extend(take_distinct(pool, groups, used_groups, 3))
    for source in HOLDOUT_COUNTS:
        pool = (offer for offer in offers if offer["source"] == source)
        selected.extend(take_distinct(pool, groups, used_groups, 1))
    initial_size = PILOT_SIZE - CLINICAL_COUNT
    selected.extend(take_distinct(offers, groups, used_groups, initial_size - len(selected)))
    # Mix the search groups so adjacent rows do not suggest the same label.
    random.Random(SEED).shuffle(selected)
    # Medical titles can be sales roles, so also sample direct patient-care jobs.
    clinical = (offer for offer, title in by_title if CLINICAL_SEARCH.search(title))
    selected.extend(take_distinct(clinical, groups, used_groups, CLINICAL_COUNT))
    selected.extend(take_distinct(offers, groups, used_groups, PILOT_SIZE - len(selected)))
    if len(selected) != PILOT_SIZE:
        raise ValueError(f"Not enough non-holdout offers for the {PILOT_SIZE}-offer pilot")
    return selected


def prepare(input_path, work_dir):
    holdout_path = work_dir / HOLDOUT_FILE
    pilot_path = work_dir / PILOT_FILE
    if pilot_path.exists():
        read_holdout(holdout_path)
        print(f"Pilot already prepared: {pilot_path}")
        return

    offers = sorted(read_offers(input_path), key=lambda offer: offer["id"])
    random.Random(SEED).shuffle(offers)
    groups = {offer["id"]: description_group(offer) for offer in offers}
    if holdout_path.exists():
        holdout_ids = read_holdout(holdout_path)
        if set(holdout_ids).difference(groups):
            raise ValueError("The input snapshot is missing reserved test IDs. Use the original input.")
    else:
        holdout_ids = select_holdout(offers, groups)
        with atomic_write(holdout_path) as file:
            file.writelines(f"{offer_id}\n" for offer_id in holdout_ids)

    pilot = select_pilot(offers, groups, holdout_ids)
    write_offers(pilot_path, OFFER_COLUMNS, pilot)
    print(f"Reserved {len(holdout_ids)} test IDs: {holdout_path}")
    sources = Counter(offer["source"] for offer in pilot)
    print(f"Prepared {len(pilot)} pilot offers ({dict(sources)}): {pilot_path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/processed/jobs.csv")
    parser.add_argument("--work-dir", type=Path, default=WORK_DIR)
    args = parser.parse_args()
    try:
        args.work_dir.mkdir(parents=True, exist_ok=True)
        with lock_work_dir(args.work_dir):
            prepare(args.input, args.work_dir)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
