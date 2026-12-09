# Khedma خدمة: Tunisian Job Search Portal

![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-data-150458?logo=pandas&logoColor=white)
![BeautifulSoup](https://img.shields.io/badge/BeautifulSoup-scraping-4B8BBE)
![scikit-learn](https://img.shields.io/badge/scikit--learn-ML-F7931E?logo=scikitlearn&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-CPU-EE4C2C?logo=pytorch&logoColor=white)
![Sentence Transformers](https://img.shields.io/badge/Sentence--Transformers-E5--small-FFD21E?logo=huggingface&logoColor=black)
![CRISP-DM](https://img.shields.io/badge/method-CRISP--DM-2E7D32)

Khedma collects job offers from the 3 main Tunisian job sites (**Keejob**, **Tanitjobs**, **Farojob**), sorts each one into a job domain with a machine learning model, and shows them on a live map of Tunisia. New offers appear on the page by themselves while it is open.

University ML mini-project (RT44, Sujet 3: Job Search Portal), built by a team of 3 following the **CRISP-DM** method.

![Khedma portal](docs/khedma.png)

## How it works

```
 Keejob, Tanitjobs, Farojob
          │  scraping (requests + BeautifulSoup)
          ▼
 data/raw/        2450 offers, kept exactly as the sites show them
          │  step 1: clean each site (HTML, dates, contracts, salaries, reposts)
          ▼
 data/clean/      2422 offers
          │  step 2: merge + clean titles, descriptions, cities, duplicates across sites
          ▼
 data/processed/  2345 offers  ──►  model (E5-small + Logistic Regression)  ──►  category
          │
          ▼
 Khedma page (map, filters, live arrivals), refreshed every 45 minutes
```

## The data

| Site | Raw | Clean | Final |
|---|---|---|---|
| Keejob | 841 | 823 | 801 |
| Tanitjobs | 1267 | 1258 | 1220 |
| Farojob | 342 | 341 | 324 |
| **Total** | **2450** | **2422** | **2345** |

- **12 columns** shared by all sites: `id, title, company, location, sector, contract_type, salary, date_posted, description, url, source, scraped_at`
- Keejob and Tanitjobs are read from the page's JSON-LD `JobPosting` block; Farojob from its HTML
- Duplicates are handled in 5 levels: same URL, same id, identical text, same title + company on two sites, and near-twins found with TF-IDF + cosine similarity (kept apart in the train/test split to avoid data leakage)
- Cities are mapped to the 24 governorates (95% of offers)
- Each data folder has its own README: [raw](data/raw/README.md), [clean](data/clean/README.md), [processed](data/processed/README.md)

## The model

Each offer goes into one of **9 domains**:

| Domain | Labeled offers |
|---|---|
| Ingénierie & Industrie | 699 |
| Commercial & Marketing | 599 |
| Finance & Comptabilité | 226 |
| Autre | 219 |
| RH & Administration | 187 |
| Développement & IT | 118 |
| Service Client | 85 |
| Santé | 66 |
| Data & IA | 31 |

- **Labeling:** 2230 offers, first suggested by Gemini, then checked by hand. 80 offers were set aside and labeled only by a human, for the final test.
- **Input:** title + description of the offer.
- **3 iterations:** TF-IDF + LogReg / LinearSVC / Naive Bayes, then a weighted title + description TF-IDF, then **multilingual E5-small sentence embeddings**.
- **Winner:** `E5-small + Logistic Regression`.

| Evaluation | Accuracy | Macro-F1 |
|---|---|---|
| 5-fold cross-validation (2150 offers) | 0.854 | 0.785 |
| Blind holdout (80 hand-labeled offers) | **0.913** | **0.914** |

All 7 holdout errors had a confidence below 0.60, so the page can mark uncertain predictions. Full comparison: [reports/model_comparison.md](reports/model_comparison.md).

<p>
  <img src="reports/figures/holdout_confusion_matrix.png" width="49%" alt="Holdout confusion matrix">
  <img src="reports/figures/per_class_f1.png" width="49%" alt="F1 per domain">
</p>

## Run it

```bash
pip install -r requirements.txt
python serve.py                 # http://127.0.0.1:8000, checks for new offers every 45 min
python serve.py --no-refresh    # offline demo, no scraping
```

The first run downloads the E5-small model (about 470 MB). Other useful commands:

```bash
python -m scraping.run_all --refresh   # fetch new offers, clean and merge
python pipeline.py                     # refresh + classify the new offers
python ml/train.py                     # retrain and compare the models
pytest -q                              # tests
```

## Project structure

```
scraping/   one scraper per site + run_all.py (full scrape or refresh)
prep/       clean_sites.py (step 1), merge.py (step 2), near_duplicates.py
data/       raw/ → clean/ → processed/, plus labeled/ for training
ml/         labeling, features, train.py, predict.py
models/     trained classifier
reports/    model comparison, EDA, figures
app/        the Khedma page (HTML, CSS, JS)
serve.py    local server + live API
pipeline.py refresh → classify new offers → update the page
```

## CRISP-DM

| Phase | Where |
|---|---|
| Business Understanding | goal: one place to find Tunisian job offers by domain |
| Data Understanding | `data/raw/README.md`, `reports/eda_audit.md` |
| Data Preparation | `prep/`, `data/clean/README.md`, `data/processed/README.md` |
| Modeling | `ml/train.py`, 3 iterations |
| Evaluation | `reports/model_comparison.md`, blind holdout |
| Deployment | `serve.py`, `pipeline.py`, `app/` |

## Limits

- LinkedIn and Facebook are not scraped: they need a login and block scrapers.
- Farojob blocks clients that call it too often, so the refresh runs every 45 minutes.
- Salary is missing in 71% of offers, because most companies don't publish it.
