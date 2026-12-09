# Processed data: ready for labeling

`jobs.csv`: the 3 cleaned site files (`data/clean/`) merged into **one dataset**, made with `python -m prep.merge`.
Same 12 columns as before (see `data/raw/README.md`). **This is the file member B labels and trains on.**

## What changed

| Step | Result |
|---|---|
| Rows after merging the 3 sites | 2422 |
| Titles cleaned | 1605 |
| Descriptions with URL / email / phone / emoji removed | 472 |
| Distinct locations (before → after) | 327 → 68 |
| Removed: description shorter than 100 characters | 5 |
| Removed: mostly Arabic text | 19 |
| Removed: same offer on several sites, or reposted | 53 |
| **Final rows** | **2345** |

Final rows per site: Tanitjobs 1220, Keejob 801, Farojob 324.

## Rules applied

- **Titles:** remove `(H/F)`, the `<Company> recrute …` prefix (Farojob) and the `| City` suffix (Tanitjobs), so the model learns the job, not company or city names
- **Descriptions:** remove links, emails, phone numbers and emojis
- **Location → governorate:** `La Marsa`, `Les Berges du Lac` become `Tunis`, and `Megrine` becomes `Ben Arous`. Values can also be `Toute la Tunisie` or `Étranger` (abroad). 95% of offers are mapped; unknown places are kept as written
- **Unusable offers removed:** description under 100 characters, or mostly Arabic (the model works on French)
- **Same offer on several sites:** same cleaned title + company counts as one offer, and we keep the most complete copy

## Examples

| Field | Before | After |
|---|---|---|
| title (Tanitjobs) | `Responsable financier (H/F) \| Sfax` | `Responsable financier` |
| title (Farojob) | `Hôtel Méditerranée Thalasso Golf recrute des Cuisinier.ières` | `Cuisinier.ières` |
| location | `Les Berges du Lac 3` | `Tunis` |
| location | `Ksar Helal` | `Monastir` |
| duplicate | `Chargé(e) de Recouvrement francophone`, FINOPTI TN, on Keejob **and** Tanitjobs | kept once |

## Missing values (final file)

| Column | Empty |
|---|---|
| company | 0% |
| location | 2% |
| date_posted | 0% |
| contract_type | 22% |
| salary | 71% (most sites don't publish it) |

Dates range from 2024-04-01 to 2026-12-08 (older offers come from Farojob).

## Near-duplicates: `dup_groups.csv` (for training only)

Made once with `python -m prep.near_duplicates` (not part of the refresh pipeline).
It flags offers with **almost the same text** using TF-IDF + cosine similarity ≥ 0.9. Nothing is deleted.

The file contains **only the 153 offers that have a near-twin**: `id, dup_group, best_similarity, title, company`. `dup_group` is a number 1, 2, 3… (same number = same group, 1 is the biggest). `best_similarity` is the score with the closest twin (1.00 = same text). An offer that is not in the file has no twin.

| Result | |
|---|---|
| Offers that have a near-twin | 153 |
| Groups of near-twins | 57 (largest: 20 offers) |
| Distinct offers (1 per group) | 2249 |

| Group example | Why it's a near-twin |
|---|---|
| TUNTEX: `Vendeur/Caissier Zara Mall of Sfax`, `… LCW Soukra`, `… Bershka Mall of Sfax` (20 offers) | same text, another shop |
| Advans Tunisie: `Commercial(e) terrain en microfinance` in Nabeul, Ben Arous, Tunis… (13 offers) | same text, another city |
| Tuilabs: `Chargé(e) de Marketing Digital Junior` on Keejob **and** Tanitjobs | same offer, title written differently |

These are often **different real jobs**, so the website keeps them all. But for the model, a twin in train and another in test inflates the score (**data leakage**), so B splits train/test **by `dup_group`**.

How B uses it (an offer not in the file is its own group):

```python
dup = pd.read_csv("data/processed/dup_groups.csv")[["id", "dup_group"]]
df = df.merge(dup, on="id", how="left")
groups = df["dup_group"].fillna(df["id"]).astype(str)
train_idx, test_idx = next(GroupShuffleSplit(test_size=0.2, random_state=42).split(X, y, groups))
```

Tested: train 1884 / test 461 offers, 0 groups on both sides.

## Next: member B

Label the offers with one of the 9 categories listed in the main README and save them to `data/labeled/jobs_labeled.csv`.
The model's input text is `title` + `description`.
