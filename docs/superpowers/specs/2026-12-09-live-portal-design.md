# Khedma live portal: design (member C)

## Why
The portal mockup (map, list, filters, desk, intro) runs on hard-coded data: my own keyword categories,
and 24 offers held back and replayed as fake "new offers". For the 10 Dec demo it must show the team's
real output: A's scraped offers, B's model categories, and new offers that really arrive from the sites.

## Goals
- The site shows `jobs_classified.csv` (A's offers + B's `category`), nothing hard-coded.
- New offers really arrive: a background job runs A's `refresh_data()` periodically, classifies only the
  new offers with B's model, and the page picks them up without a reload.
- The desk shows the model's real probability for each of the 9 categories for each new offer.
- One command starts everything: `python serve.py`.

## Non-goals
- No change to A's or B's code (`scraping/`, `prep/`, `ml/`, `models/`); we only import it.
- No security hardening, accounts or database (localhost classroom demo).
- No Streamlit (the repo plan's suggestion is replaced by the custom page).

## Approach (chosen: 1)
1. **Small stdlib Python server + background refresh loop** (chosen). Serves the page and a JSON API;
   the page polls every ~20 s.
2. Pipeline writes a JSON file, the page re-reads it: simpler, but the page can't show when the last
   and next checks happen.
3. Streamlit: loses the design.

## How it works
- `pipeline.py` (CLI + functions, also runnable alone: `python pipeline.py`, `python pipeline.py --loop 45`)
  1. `refresh_data()` from `scraping.run_all` (A) → updates `data/processed/jobs.csv`.
  2. Compares ids with `data/processed/jobs_classified.csv`: new ids are classified, ids that A's merge
     dropped are removed.
  3. Classification reuses B's bundle through `ml.predict` (`load_model`, `_load_e5`, `ml.features.clean_frame`)
     and calls `predict_proba` to get all 9 probabilities (B's `predict_with_confidence` only returns the top
     one). Category and confidence are the same as B's code would give.
  4. Writes `jobs_classified.csv` atomically, in the same format as `ml/predict.py --include-confidence`.
  5. Records the new offers, with their probabilities and arrival time, in `data/live/arrivals.json`.
- `serve.py` (stdlib `http.server`, threaded): serves `app/`, plus
  - `GET /api/jobs`: every offer (compact JSON: the fields the page uses + category + confidence + full description)
  - `GET /api/status`: last check, next check, running or not, new offers per site in the last check, last error, arrival sequence number
  - `GET /api/arrivals?after=N`: offers that arrived after sequence N, with their 9 probabilities
  - background thread: one refresh shortly after start, then every `--interval` minutes (default 45,
    since Farojob blocks clients that call too often). `--no-refresh` for an offline demo with the existing CSV.
- Page (`app/`): loads `/api/jobs`, polls `/api/status`; each new arrival goes through the desk with its
  real probabilities and lands on the map / list. Between checks the desk says when the last check ran and
  when the next one is due. Field names keep B's French labels as keys, displayed in English.

## Removed hard-coded parts
Keyword categories, the 24 held-back offers and the 6-second replay, the "provisional fields" notes,
the hand-exported `jobs.json`, the `?only=` test switch.

## Constraints
- Local `.venv` (deletable). CPU PyTorch. If PyTorch is unavailable, fall back to B's
  `sklearn_classifier.joblib` (TF-IDF + LinearSVC) and say so in `/api/status`.
- Commits on a local `web` branch, no push. `.superpowers/`, `.venv/`, `data/live/` go in `.gitignore`.

## Left to the builder
Polling interval, exact desk idle copy, what to do when a refresh fails (show it in the desk and retry at the next interval).
