# Raw data

Job offers scraped on 8 Dec 2026 with `python -m scraping.run_all`.
Values are saved **exactly as each website shows them** (not cleaned).

## Files

| File | Rows | How it was scraped |
|---|---|---|
| `keejob.csv` | 841 | JSON-LD (`JobPosting`) + page labels for contract and salary |
| `tanitjobs.csv` | 1267 | JSON-LD (`JobPosting`) + page labels for contract and salary |
| `farojob.csv` | 342 | HTML (no `JobPosting`): listing cards + offer page |

## Columns (same in all 3 files)

| Column | Meaning |
|---|---|
| `id` | `<site>-<site's offer number>` |
| `title` | job title |
| `company` | hiring company |
| `location` | city / area |
| `sector` | sector given by the site |
| `contract_type` | contract type (CDI, CDD, SIVP…) |
| `salary` | salary text |
| `date_posted` | publication date |
| `description` | full offer text |
| `url` | link to the offer |
| `source` | `keejob`, `tanitjobs` or `farojob` |
| `scraped_at` | when we scraped it |

## Issues to fix in cleaning

- **Dates in 3 formats:** `2026-12-08` (Keejob), `2026-11-09T08:56:13+01:00` (Tanitjobs), `17 novembre 2026` (Farojob)
- **HTML tags in descriptions** (Keejob, Farojob)
- **Several contract types in one cell:** `CDI\nSIVP`, `CDI, Temps plein, SIVP`…
- **Salary placeholders:** `Non communiqué`, `Confidentiel`
- **Farojob sector stored as CSS class names:** `job_category-call-center`
- **Reposts:** the same offer published twice with different ids
- **Missing values:** Farojob has no salary or contract type; many Keejob/Tanitjobs offers have no salary
