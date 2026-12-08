# Cleaned data (per site)

Each raw file from `data/raw/` cleaned **separately** with `python -m prep.clean_sites`.
Same 12 columns as the raw files (see `data/raw/README.md`). The sites are not merged yet.

## What changed

| | Farojob | Keejob | Tanitjobs |
|---|---|---|---|
| Raw rows | 342 | 841 | 1267 |
| HTML removed from descriptions | 340 | 841 | 0 |
| Dates converted to `YYYY-MM-DD` | 342 | 0 (already OK) | 1267 |
| Different contract values (before → after) | 0 → 0 | 34 → 5 | 83 → 5 |
| Salary placeholders emptied | 0 | 371 | 324 |
| Duplicate ids removed | 0 | 0 | 0 |
| Reposts removed | 1 | 18 | 9 |
| **Clean rows** | **341** | **823** | **1258** |

## Rules applied

- **Text:** HTML tags removed, extra spaces and line breaks collapsed
- **Dates:** `17 novembre 2026` and `2026-11-09T08:56:13+01:00` become `2026-11-17` and `2026-11-09`
- **Contract:** one value from `CDI`, `CDD`, `SIVP`, `Stage`, `Freelance` or empty. When several are listed, SIVP wins, then CDI, CDD, Stage, Freelance. "Temps plein" alone gives an empty value (it's working hours, not a contract)
- **Salary:** `Non communiqué`, `Confidentiel`… become empty
- **Farojob sector:** `job_category-call-center` becomes `call center`
- **Duplicates:** same `id`, or reposts with the same title + company + description (compared in lowercase, without accents or punctuation). The date is ignored, so an offer republished later counts as a duplicate

## Examples

| Field | Raw | Clean |
|---|---|---|
| date (Tanitjobs) | `2026-12-08T11:36:36+01:00` | `2026-12-08` |
| date (Farojob) | `13 novembre 2026` | `2026-11-13` |
| contract (Tanitjobs) | `CDI, Temps plein, SIVP` | `SIVP` |
| salary (Keejob) | `Non communiqué` | *(empty)* |
| sector (Farojob) | `job_category-call-center` | `call center` |
| description (Farojob) | `<div class="job-desc" …><p><strong>Offre d'emploi…` | `Offre d'emploi…` |

## Still to do (merge step)

Merge the 3 files, remove the same offer posted on several sites, clean titles (`(H/F)`, `X recrute…`), and group locations by governorate.
