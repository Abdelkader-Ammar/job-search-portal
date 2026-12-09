# Khedma live portal Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Serve the Khedma page on the team's real data, with new offers really scraped, classified by B's model and delivered to the page without a reload.

**Architecture:** `pipeline.py` wraps A's `refresh_data()` and B's model (imported, never edited) and keeps `jobs_classified.csv` plus an arrivals log in sync. `serve.py` (stdlib threaded HTTP server) serves `app/` and a small JSON API, and runs the pipeline in a background thread. The page polls the API.

**Tech Stack:** Python 3.14 stdlib `http.server`, pandas, B's E5-small + LogReg bundle (sentence-transformers, CPU torch), vanilla JS/CSS page, pytest.

**Spec:** `docs/superpowers/specs/2026-12-09-live-portal-design.md`

## Global Constraints

- Never edit `scraping/`, `prep/`, `ml/`, `models/`, `data/raw/`, `data/clean/` code or files by hand; only import / call them.
- `jobs_classified.csv` keeps B's format: the 12 contract columns + `category,confidence,low_confidence`; written atomically (temp file + replace).
- Category keys are B's French labels: `Développement & IT | Data & IA | Finance & Comptabilité | Commercial & Marketing | Service Client | Ingénierie & Industrie | RH & Administration | Santé | Autre`.
- Default refresh interval 45 min; first refresh 20 s after start; `--no-refresh` disables it.
- Page polls `/api/status` every 20 s.
- Work on local branch `web`; no push. `.venv/`, `.superpowers/`, `data/live/` are git-ignored.
- All UI copy in English.

## Review Focus

- A refresh that fails (no network, Farojob blocking): status shows the error, the server keeps serving the last data, the next interval retries. → test in Task 2 (`test_run_once_refresh_error_keeps_data`).
- A's merge drops ids that were already classified (dedup across sites): they disappear from `jobs_classified.csv` and are not reported as arrivals. → test in Task 2 (`test_sync_drops_removed_ids`).
- `jobs_classified.csv` missing (fresh clone): first sync classifies everything but records **no** arrivals (they are not "new"). → test in Task 2 (`test_sync_without_classified_file`).
- The page asks for arrivals with a sequence number it already has, or one larger than the server's: returns an empty list, never an error. → test in Task 3 (`test_arrivals_after_out_of_range`).
- The page reads while the pipeline writes: reads see either the old or new file, never a half-written one (atomic write + in-memory snapshot swap). → test in Task 3 (`test_jobs_snapshot_swapped_after_sync`).

---

### Task 1: Branch, environment files, page moved to `app/`

**Files:**
- Create: `.gitignore`, `requirements.txt`, `app/index.html`, `app/k.css`, `app/k.js`, `app/intros.js` (copied from `.superpowers/brainstorm/62454-1796745124/content/khedma.html`, `k.css`, `k.js`, `intros.js`)

- [ ] **Step 1:** `git checkout -b web`
- [ ] **Step 2:** `.gitignore` with `.venv/`, `.superpowers/`, `data/live/`, `__pycache__/`, `.pytest_cache/`
- [ ] **Step 3:** `requirements.txt`: `--extra-index-url https://download.pytorch.org/whl/cpu`, then `torch`, `sentence-transformers`, `scikit-learn`, `pandas`, `numpy`, `scipy`, `joblib`, `nltk`, `requests`, `beautifulsoup4`, `langdetect`, `pytest`
- [ ] **Step 4:** copy the four page files into `app/` (`khedma.html` → `app/index.html`); install pytest into `.venv`
- [ ] **Step 5:** verify B's model loads: `.venv/bin/python -c "from ml.predict import predict_with_confidence; import pandas as pd; print(predict_with_confidence(pd.DataFrame({'title':['Développeur React'],'description':['React Node.js']})))"` → prints one row with category `Développement & IT`
- [ ] **Step 6:** commit `web: app folder, requirements, gitignore`

### Task 2: `pipeline.py`

**Files:**
- Create: `pipeline.py`, `tests/test_pipeline.py`

**Interfaces:**
- Produces:
  - `CATEGORIES: list[str]` (the 9 keys, B's order from `clf.classes_` when loaded)
  - `classify(df: pd.DataFrame) -> pd.DataFrame` with columns `category, confidence, low_confidence, probs` (`probs`: dict category→float, 4 decimals), same index as `df`. Uses `ml.predict.load_model()`; for `type == "e5_logreg"` bundles it repeats B's `_predict_bundle` feature steps (`clean_frame`, `_load_e5`, optional tfidf `hstack`) and calls `clf.predict_proba`; otherwise `artifact.predict_proba` / softmax of `decision_function`. Threshold 0.60 (`ml.predict.DEFAULT_THRESHOLD`).
  - `sync(jobs_csv: Path, classified_csv: Path, arrivals_json: Path, classify_fn=classify) -> dict` returns `{"added": int, "removed": int, "total": int}`.
  - `run_once(refresh: bool = True, paths: Paths = DEFAULT_PATHS, refresh_fn=None, classify_fn=classify) -> dict` returns `{"ok": bool, "new_by_site": dict[str,int], "added": int, "removed": int, "total": int, "error": str|None, "finished_at": iso str}`. `refresh_fn` defaults to `scraping.run_all.refresh_data`.
  - Arrivals file `data/live/arrivals.json`: `{"seq": int, "items": [{"seq": int, "id": str, "arrived_at": iso, "probs": {cat: float}}]}`, keeps the last 200 items.
  - CLI: `python pipeline.py` (one run), `python pipeline.py --loop 45`, `python pipeline.py --no-refresh` (classify / sync only).

- [ ] **Step 1: failing tests** in `tests/test_pipeline.py`, using tmp CSVs (3 rows in contract format) and a fake `classify_fn` returning category `Autre`, confidence 0.9, probs `{"Autre": 0.9, ...}`:
  - `test_sync_adds_new_ids`: classified has ids a,b; jobs has a,b,c → `added == 1`, classified file has 3 rows with `category` column, arrivals `seq == 1` and its item id `c`.
  - `test_sync_drops_removed_ids`: classified a,b,c; jobs a,b → `removed == 1`, file has 2 rows, arrivals unchanged.
  - `test_sync_without_classified_file`: no classified file, jobs a,b → file has 2 rows, `arrivals["items"] == []`.
  - `test_sync_keeps_existing_categories`: existing row a with category `Santé` stays `Santé` (not re-classified).
  - `test_run_once_refresh_error_keeps_data`: `refresh_fn` raises `RuntimeError("offline")` → `ok is False`, `error == "offline"`, classified file unchanged.
- [ ] **Step 2:** `.venv/bin/pytest tests/test_pipeline.py -q` → fails (no module `pipeline`)
- [ ] **Step 3:** implement `pipeline.py` per the interfaces (reads CSVs with `dtype=str, keep_default_na=False`; reuse `ml.predict._atomic_to_csv` for writing)
- [ ] **Step 4:** tests pass
- [ ] **Step 5:** real check: `.venv/bin/python pipeline.py --no-refresh` → prints `added 0, removed 0, total 2345`; and one `classify()` call on 3 real rows returns probs summing to ~1.0
- [ ] **Step 6:** commit `web: pipeline (refresh + classify new offers + arrivals log)`

### Task 3: `serve.py`

**Files:**
- Create: `serve.py`, `tests/test_serve.py`

**Interfaces:**
- Consumes: `pipeline.run_once`, `pipeline.DEFAULT_PATHS`
- Produces:
  - `job_record(row: dict) -> dict` compact keys used by the page: `i` id, `t` title, `c` company, `l` location, `s` source, `k` contract_type, `p` salary, `d` date_posted, `u` url, `g` category, `f` confidence (float), `D` description, `x` first 420 chars of description.
  - `class State`: holds `jobs` (list of records, swapped as a whole after each sync), `status` dict, `arrivals` dict; `reload()` re-reads the CSV and arrivals file.
  - Routes: `GET /` and static files from `app/`; `GET /api/jobs` → `{"jobs": [...], "updated": iso}`; `GET /api/status` → `{"running": bool, "last": run_once result|None, "next_at": iso|None, "interval_min": int, "seq": int, "model": str}`; `GET /api/arrivals?after=N` → `{"seq": int, "items": [{...job_record, "seq", "arrived_at", "probs"}]}`.
  - CLI: `python serve.py [--port 8000] [--interval 45] [--no-refresh]`.
- [ ] **Step 1: failing tests** in `tests/test_serve.py` (start the server on port 0 in a thread with `--no-refresh` and tmp data):
  - `test_jobs_endpoint`: `/api/jobs` returns 3 jobs, first has keys `i,t,g,f,D`.
  - `test_arrivals_after_out_of_range`: `after=999` and `after=-5` → 200 with `items == []` for 999 and all items for -5.
  - `test_status_no_refresh`: `running is False`, `next_at is None`.
  - `test_jobs_snapshot_swapped_after_sync`: after writing a 4th row and calling `state.reload()`, `/api/jobs` returns 4.
- [ ] **Step 2:** tests fail; **Step 3:** implement; **Step 4:** tests pass
- [ ] **Step 5:** `.venv/bin/python serve.py --no-refresh` and open `http://localhost:8000` → page renders (still old data source until Task 4)
- [ ] **Step 6:** commit `web: server with jobs, status and arrivals API`

### Task 4: Page on real data

**Files:**
- Modify: `app/k.js`, `app/index.html`, `app/intros.js`

- [ ] **Step 1:** data load from `/api/jobs`; delete the keyword rules (`KW`), the 24 held-back `incoming` offers, `liveLoop` replay, `?only=` switch and the "provisional fields" footer note (footer becomes "Collected from Keejob, Tanitjobs and Farojob, sorted by our model.")
- [ ] **Step 2:** poll `/api/status` every 20 s; when `seq` grows, fetch `/api/arrivals?after=<last seq>` and queue the items through the desk; the meter fills with the item's real `probs` (top category + %).
- [ ] **Step 3:** desk idle line from status: `Last check 12 min ago · next at 14:30` / `Checking the three sites…` while `running` / `Last check failed: <error> · retrying at 14:30`; the "N waiting" label shows the queue length.
- [ ] **Step 4:** offer panel shows the model confidence under the field chip ("Model: 87% sure").
- [ ] **Step 5:** verify in Brave (`serve.py --no-refresh`): map, list, filters, offer panel, intro all work; then manually append an arrival (run `pipeline.sync` with one removed-then-restored id) and watch it go through the desk within 20 s. No console errors.
- [ ] **Step 6:** commit `web: page reads the live API, hard-coded data removed`

### Task 5: Real end-to-end run

- [ ] **Step 1:** `.venv/bin/python serve.py` (with refresh); wait for the first refresh; `/api/status` shows `last.ok == true` and `new_by_site`
- [ ] **Step 2:** check in Brave that any real new offers went through the desk and land on the map
- [ ] **Step 3:** short `app/README.md`: how to run (`pip install -r requirements.txt`, `python serve.py`, flags)
- [ ] **Step 4:** commit `web: run instructions`
