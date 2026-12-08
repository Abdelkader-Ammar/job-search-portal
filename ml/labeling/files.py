"""CSV and holdout files shared by the two labeling commands."""

import csv
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile


ROOT = Path(__file__).resolve().parents[2]
WORK_DIR = ROOT / "data" / "labeled"
OFFER_COLUMNS = ("id", "source", "title", "description")
HOLDOUT_FILE = "holdout_ids.txt"
PILOT_FILE = "pilot_input.csv"
PILOT_SIZE = 39


def read_offers(path, columns=OFFER_COLUMNS):
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        missing = set(columns).difference(reader.fieldnames or ())
        if missing:
            raise ValueError(f"{path}: missing columns: {', '.join(sorted(missing))}")
        offers = list(reader)

    ids = set()
    for line, offer in enumerate(offers, start=2):
        if None in offer or any(offer[column] is None for column in columns):
            raise ValueError(f"{path}: malformed CSV row {line}")
        offer_id = offer["id"]
        if not offer_id.strip() or offer_id in ids:
            raise ValueError(f"{path}: empty or duplicate offer ID at row {line}")
        ids.add(offer_id)
    return offers


def read_holdout(path):
    ids = path.read_text(encoding="utf-8").splitlines()
    if not ids or any(not offer_id.strip() for offer_id in ids) or len(ids) != len(set(ids)):
        raise ValueError(f"{path}: expected a list of unique, non-empty offer IDs")
    return ids


@contextmanager
def lock_work_dir(work_dir):
    lock = work_dir / ".labeling.lock"
    try:
        with lock.open("x"):
            pass
    except FileExistsError:
        raise ValueError(f"Another labeling run holds {lock}.") from None
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


@contextmanager
def atomic_write(path):
    temporary_path = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False
        ) as file:
            temporary_path = Path(file.name)
            yield file
        temporary_path.replace(path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def write_offers(path, columns, offers):
    with atomic_write(path) as file:
        writer = csv.DictWriter(file, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(offers)
