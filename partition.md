# Job Search Portal: work split (3 members)

**Subject 3: Job Search Portal.** Scrape Tunisian job sites, classify each offer into a job domain with ML, and show everything on a website. We follow the **CRISP-DM** methodology.

**Presentation: Thursday 10 December 2026.** We have 2 days, so we keep it simple and make it work end to end.

---

## 1. The big picture

```
 Member A                       Member B                         Member C
 ─────────                      ─────────                        ─────────
 [Job sites]                    labeled data                     jobs_classified.csv
     │                              │                                 │
 scraping + cleaning            train / evaluate                  Streamlit portal
     │                              │                             + pipeline.py (refresh loop)
     ▼                              ▼
 data/processed/jobs.csv  ──►  ml/predict.py  ──►  data/processed/jobs_classified.csv  ──►  app
```

The three parts only communicate through **CSV files in a fixed format** (section 2). So each person can build and test their part alone, using a small fake CSV until the real data arrives.

**In one sentence each:** A **collects** the offers, B **teaches the computer to sort them**, and C **shows them on a website that updates itself**.

### What does the model do?

**It reads a job offer and says which domain it belongs to.**

```
Input:  "Développeur Full Stack — React, Node.js, MongoDB…"
Output: Développement & IT
```

Why not just use the "sector" field that the sites already give?
- each site uses different names ("Informatique", "IT / Télécom", "Développement"…), and many offers have it empty or wrong
- the professor's brief explicitly asks for an ML classification

Thanks to the model, every offer from every site ends up with **the same clean set of categories**. That's what makes the website's "filter by domain" work.

### Is the scraped data used to train the model? Yes, twice

1. A scrapes, say, 600 offers. They have a title, description and so on, but **no domain label**.
2. B takes about 300 of them and **labels them by hand** ("this one is Finance, this one is Data & IA…"). Those become the **training data**.
3. The model learns which words go with which domain ("React", "Java" → IT; "comptabilité", "fiscal" → Finance).
4. The trained model then labels **all** offers automatically: the remaining ones and every new offer scraped later.

So A's data is used **first to train the model**, and **then as the offers shown on the website**. The `description` column matters most. If it's empty or bad, the model can't learn.

### What does C do, in simple terms?

C builds **the part people actually see**, and makes everything **run by itself**.
- **The website:** a job seeker picks "Data & IA" and "Tunis" and sees matching offers with a link to apply, plus a page of charts. It's built with Streamlit, which is a website written in plain Python with no HTML needed.
- **Automatic refresh ("real-time"):** `pipeline.py` runs A's scraping and cleaning, then B's model, again and again (for example every hour). New offers appear on the site without anyone doing anything.
- **Coordinator:** C merges everyone's work on GitHub and assembles the final slides.

## 2. The data contract (everyone must respect this)

All CSVs are UTF-8 and comma-separated, with these columns:

| column | example | notes |
|---|---|---|
| `id` | `keejob-12345` | `<source>-<site id>`, must be unique |
| `title` | `Développeur Full Stack React` | |
| `company` | `Exemple SARL` | empty if unknown |
| `location` | `Tunis` | |
| `sector` | `Informatique` | sector given by the site, empty if none |
| `contract_type` | `CDI` | CDI / CDD / SIVP / Stage / Freelance / empty |
| `salary` | `1500-2000 TND` | raw text, empty if none |
| `date_posted` | `2026-12-07` | ISO `YYYY-MM-DD` |
| `description` | full text | used by the ML model |
| `url` | link to the offer | |
| `source` | `keejob` | `keejob` / `farojob` / `tanitjobs` |
| `scraped_at` | `2026-12-08T14:30:00` | ISO datetime |

The ML step adds one column, **`category`**, with one of these labels. The list is fixed; don't change it without telling the others:

```
Développement & IT | Data & IA | Finance & Comptabilité | Commercial & Marketing |
Service Client | Ingénierie & Industrie | RH & Administration | Santé | Autre
```

**Fake sample to start with.** Save it as `data/sample/jobs_sample.csv`:

```csv
id,title,company,location,sector,contract_type,salary,date_posted,description,url,source,scraped_at,category
keejob-0001,Développeur Full Stack React,Exemple Tech,Tunis,Informatique,CDI,2000-2800 TND,2026-12-07,"React, Node.js et MongoDB pour notre équipe produit.",https://example.com/1,keejob,2026-12-08T10:00:00,Développement & IT
farojob-0002,Data Scientist Junior,Demo Analytics,Sfax,Informatique,CDD,,2026-12-06,"Machine learning en Python (scikit-learn, pandas).",https://example.com/2,farojob,2026-12-08T10:00:00,Data & IA
tanitjobs-0003,Comptable Confirmé,Fictive Industries,Sousse,Finance,CDI,1500 TND,2026-12-05,"Comptabilité générale, déclarations fiscales, Sage.",https://example.com/3,tanitjobs,2026-12-08T10:00:00,Finance & Comptabilité
keejob-0004,Téléconseiller Francophone,Sample Call Center,Tunis,Centre d'appel,CDI,1100 TND,2026-12-07,"Appels entrants, conseil et fidélisation clients.",https://example.com/4,keejob,2026-12-08T10:00:00,Service Client
farojob-0005,Chargé Marketing Digital,Placeholder Agency,Ariana,Marketing,SIVP,,2026-12-04,"Facebook Ads, Google Ads, community management.",https://example.com/5,farojob,2026-12-08T10:00:00,Commercial & Marketing
```

## 3. Who does what

### Member A: Data (scraping + cleaning)
**CRISP phases:** Data Understanding, Data Preparation
- **Folders:** `scraping/`, `prep/`
- **Scraping:** one scraper per site (`scraping/keejob.py`, `farojob.py`, `tanitjobs.py`). Each writes `data/raw/<source>.csv` in the contract format.
  - Use `requests` + `BeautifulSoup` first. Use `playwright` only if a site blocks plain requests or needs JavaScript.
  - Start with the easiest site. Add a delay between requests. Skip LinkedIn and Facebook (they need a login).
  - `python -m scraping.run_all` runs all the scrapers.
- **Cleaning:** `prep/clean.py` merges the raw files, removes duplicates (same title + company), normalizes dates, locations and contract types, and writes `data/processed/jobs.csv`.
- **Exploration:** `notebooks/eda.ipynb` with charts on offers per site and per day, top companies, locations and salaries. These go in the slides.
- **Priority:** push a first raw dump (even about 50 offers from one site) **as soon as possible**, because B needs real text to label.
- **Done when:** at least **300 clean offers** exist, every column is present, `id` is unique, dates are ISO, and the exploration charts are saved.

### Member B: ML (labeling + model)
**CRISP phases:** Modeling, Evaluation
- **Folders:** `ml/`, `data/labeled/`
- **Labeling:** build `data/labeled/jobs_labeled.csv`.
  - Pre-label offers with keyword rules on the title, then **check and correct by hand** at least 300 offers.
  - Until A's data arrives, practice on the sample file, or scrape about 50 offers quickly yourself.
- **Training:** `ml/train.py` uses input text `title + description (+ sector)`. Train a **TF-IDF + Logistic Regression baseline**, then **Random Forest** and **XGBoost**, and save the best model to `models/classifier.joblib`.
- **Prediction:** `ml/predict.py` reads `data/processed/jobs.csv` and writes `data/processed/jobs_classified.csv`. It also exposes `predict(df) -> list[str]`.
- **Evaluation:** train/test split, a comparison table (accuracy, macro-F1) and a confusion matrix saved to `reports/figures/`.
  - Evaluate on **hand-checked** labels only. Keyword-generated labels would inflate the scores.
- **Optional:** CamemBERT, only after everything above works.
- **Done when:** `python ml/predict.py` works on any contract-format CSV, and the results table and figures are ready.

### Member C: Website + integration
**CRISP phases:** Business Understanding, Deployment
- **Folders/files:** `app/`, `pipeline.py`, `requirements.txt`
- **Portal:** `app/app.py` (Streamlit) reads `data/processed/jobs_classified.csv` and shows:
  - offer cards (title, company, location, salary, date, link to the original offer)
  - filters: category, source, location, contract type, date range, keyword search
  - a stats page: offers per category, per source, per day
  - the "last updated" time, taken from `scraped_at`
  - Build all of this on the sample file first.
- **Real-time:** `pipeline.py` runs scrape → clean → predict. `python pipeline.py --loop 60` repeats it every 60 minutes, and the app reloads the CSV each time.
- **Repo owner:** creates the repo, reviews and merges pull requests, and keeps `requirements.txt` up to date.
- **Slides:** builds the deck around the 6 CRISP-DM phases and collects A's and B's figures. Prepares a **backup demo** (a pre-scraped CSV and screenshots) in case the sites or the Wi-Fi fail on Thursday.
- **Done when:** a fresh clone, then `pip install -r requirements.txt`, then `python pipeline.py`, then `streamlit run app/app.py` works, and the slides are ready.

**Everyone writes the slides for their own CRISP phases. C assembles them.**

## 4. How we prove we followed CRISP-DM

The professor will look for two things: **proof for each of the 6 phases**, and evidence that we **went back** to an earlier phase at least once. Real CRISP-DM loops; it isn't a straight line.

The slides follow the 6 phases, one or two slides each, and every slide shows a concrete result:

| Phase | What we show | Who |
|---|---|---|
| **1. Business Understanding** | The problem (job offers scattered across many sites), the users (job seekers), the goal (one portal with offers sorted by domain), and the success measure (for example, at least 80% of offers sorted correctly) | C |
| **2. Data Understanding** | Sites scraped and how, number of offers, available fields, what's missing (for example, X% have no salary), exploration charts | A |
| **3. Data Preparation** | Duplicates removed, dates and cities normalized, text cleaned, how the labels were made, before/after numbers | A (+ B for labeling) |
| **4. Modeling** | TF-IDF, then the 3 models we tried, and why | B |
| **5. Evaluation** | Comparison table (accuracy, F1), confusion matrix, which categories get confused, whether we hit the phase 1 goal | B |
| **6. Deployment** | Live demo of the portal and the automatic refresh | C |

**The extra point:** one "iteration" slide. For example: "In Evaluation, *Data & IA* was often confused with *Développement & IT*, so we went back to Data Preparation, labeled more examples and adjusted the categories, and the score went from X to Y."

**Everyone writes these moments down when they happen** (a few lines in the group chat is enough: what you saw, what you changed, the numbers before and after). That's our proof that we actually used the method.

## 5. Timeline

| When | A | B | C |
|---|---|---|---|
| **Tue 8 Dec** | First site scraped, raw dump pushed | Labeling rules written, pipeline running on the sample | Repo created, app running on the sample |
| **Wed 9 Dec, noon** | 300+ clean offers | 300 labeled, baseline trained | Filters and stats done, `pipeline.py` written |
| **Wed 9 Dec, evening** | Exploration charts | Model comparison and figures | Full integration with real data, slides assembled |
| **Thu 10 Dec, morning** | Rehearsal, backup demo, **code frozen** | | |

## 6. Git workflow

```bash
git clone https://github.com/Abdelkader-Ammar/job-search-portal.git
cd job-search-portal
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt

git checkout -b data            # A: data   |   B: ml   |   C: app
# ... work ...
git add <your files>
git commit -m "data: keejob scraper"
git push -u origin data         # then open a Pull Request on GitHub
```

Rules:
- **Only edit your own folders.** That way there are no merge conflicts.
- Don't commit `.venv/` or large files. Small CSVs are fine.
- If you need to change the data contract, tell the group first.
