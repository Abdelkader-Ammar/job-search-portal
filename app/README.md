# Khedma page

The Khedma page shows the job offers scraped by member A (`scraping/`, `prep/`)
and classified by member B's model (`ml/`, `models/`). It picks up new offers
while it is open.

## Setup

    python -m venv .venv
    .venv/bin/pip install -r requirements.txt

`requirements.txt` pulls CPU-only PyTorch through an extra index. The first
classification downloads the E5-small model (about 470 MB), once.

## Run

    .venv/bin/python serve.py

Then open http://127.0.0.1:8000. Flags:

- `--port N`: port to listen on (default 8000).
- `--interval MIN`: minutes between checks for new offers (default 45).
  Farojob blocks clients that call it too often, so do not set this low.
- `--no-refresh`: no scraping, serve the existing CSV (offline demo).

## How it works

- Every interval the server runs `pipeline.run_once()`.
- That calls A's `refresh_data()` to scrape.
- Only the new offers are classified by B's model, which gives all 9 probabilities.
- `data/processed/jobs_classified.csv` is updated and the new offers are
  appended to `data/live/arrivals.json`.
- The page polls `/api/status` every 20 s and plays new offers through the desk.

## Pipeline alone

    .venv/bin/python pipeline.py                 # one run
    .venv/bin/python pipeline.py --loop 2700     # repeat, SECONDS between runs (2700 = 45 min)
    .venv/bin/python pipeline.py --no-refresh    # classify and sync only, no scraping

## API

- `/api/jobs`: all classified offers and the update time.
- `/api/status`: running flag, last run, next run, interval, seq, model, total.
- `/api/arrivals?after=N`: offers that arrived with seq greater than N.

## Tests

    .venv/bin/pytest -q

## URL switches (demo)

- `?nointro`: skip the opening animation.
- `?slow=N`: play the intro N times slower, for checking it.
