# Member B: Gemini labeling

Run from the repository root. The scripts use Python's standard library.

```sh
python -m ml.labeling.prepare
python -m ml.labeling.suggest --keys-file apikeys.csv
```

`prepare.py` draws 80 test IDs from `data/processed/jobs.csv` and saves them in
`data/labeled/holdout_ids.txt`. It creates `data/labeled/pilot_input.csv` with 39
development offers across the three sites, including borderline roles. The pilot
excludes test IDs and offers with the same normalized descriptions. Keep these
test IDs for human-only evaluation labeling.

`suggest.py` sends the pilot IDs, titles, and descriptions to `gemini-3.5-flash`
using the nine categories listed in the main README. It writes
`data/labeled/pilot_review.csv` an entire validated batch at a time. Rerun the
same command to resume an interrupted run; saved rows and existing human labels
are preserved. Use `--batch-size 1` if a response hits its output limit.

`gemini.py` reads the `api_key` column of the local, git-ignored key file in
direct mode. It cycles through distinct Google keys batch by batch and skips a
rejected or rate-limited key for the rest of that run. Omit `--keys-file` to use
the local proxy at `127.0.0.1:8787`, which handles its own credentials.

## Full development set

```sh
python -m ml.labeling.run_full --keys-file apikeys.csv --model gemini-3.5-flash-lite --openrouter-keys-file openrouter-keys.csv --reasoning-effort xhigh
```

The full run reads `data/processed/jobs.csv` and writes
`data/labeled/jobs_review.csv` with the pilot columns plus `gemini_model`. It excludes
reserved test IDs and any offers whose normalized descriptions match those test
offers. It copies saved pilot suggestions and only sends rows still missing
from the full review file. Each completed batch is saved before continuing.

The command above uses only Flash-Lite, including on resume. Saved suggestions
keep their original model. Without a model option, the runner uses regular Flash;
`--fallback-lite` starts with regular Flash and switches only if all keys are
unavailable for it after retries. The model is recorded even for abstentions.

The direct API runner sends up to three offers per request with eight workers
by default. It spaces out requests on each key, skips credentials for which
Gemini reports zero or exhausted daily quota, and retries temporary rate limits
with backoff. It splits an incomplete response into smaller requests and limits
retries. Rerun the same command to resume. Wait for the run to finish before
editing `jobs_review.csv`.

## Review

1. Open `data/labeled/pilot_review.csv` after suggestions finish. Read the offer
   and check `suggested_category` and `gemini_reason`.
2. Enter your verified label in `category`. A blank `suggested_category` with
   a reason is an abstention. Use `Autre` for a clear role outside the taxonomy.
3. Note recurring disagreements so the rubric in `suggest.py` can be refined
   before labeling the rest of the development set.
