# Phase 3 & 4 Model Comparison & Blind Holdout Evaluation

- **Development set (`dev`):** 2150 rows (5-fold Stratified CV, random_state=42)
- **Blind holdout (`holdout`):** 80 rows (evaluated once after model selection)

## Stratified 5-Fold OOF Comparison (Iterations 1 → 2 → 3)

| iteration   | model                                             |   oof_macro_f1 |   fold_macro_mean |   fold_macro_std |   oof_weighted_f1 |   oof_accuracy |   f1_Data & IA |   f1_Santé |   f1_Service Client |
|:------------|:--------------------------------------------------|---------------:|------------------:|-----------------:|------------------:|---------------:|---------------:|-----------:|--------------------:|
| Iter 1      | Raw TF-IDF + LogReg (default)                     |         0.4711 |            0.4681 |           0.029  |            0.6927 |         0.7414 |         0      |     0.1714 |              0.0244 |
| Iter 1      | Raw TF-IDF + LinearSVC (calibrated)               |         0.784  |            0.7795 |           0.0491 |            0.8589 |         0.8628 |         0.5882 |     0.8167 |              0.5915 |
| Iter 1      | Raw TF-IDF + ComplementNB                         |         0.418  |            0.4145 |           0.0561 |            0.6289 |         0.694  |         0      |     0.2564 |              0.1702 |
| Iter 2      | ColTFIDF(2:1) + LogReg(bal, C=1.0)                |         0.7567 |            0.7548 |           0.0211 |            0.8162 |         0.813  |         0.6667 |     0.8197 |              0.5714 |
| Iter 2      | ColTFIDF(2:1) + LogReg(bal, C=2.0)                |         0.7565 |            0.7521 |           0.0264 |            0.8184 |         0.8163 |         0.6552 |     0.8264 |              0.5647 |
| Iter 2      | ColTFIDF(2:1) + LogReg(damp, C=2.0)               |         0.7561 |            0.7483 |           0.0343 |            0.8247 |         0.8279 |         0.6415 |     0.7748 |              0.585  |
| Iter 2      | ColTFIDF(3:1) + LogReg(bal, C=2.0)                |         0.7346 |            0.7309 |           0.0224 |            0.802  |         0.8    |         0.6333 |     0.8033 |              0.5444 |
| Iter 2      | ColTFIDF(2:1) + LinearSVC(bal, C=0.5)             |         0.7537 |            0.7473 |           0.0371 |            0.8243 |         0.8288 |         0.6038 |     0.8103 |              0.5816 |
| Iter 2      | ColTFIDF(2:1) + LinearSVC(bal, C=1.0)             |         0.7537 |            0.7474 |           0.0345 |            0.8235 |         0.8279 |         0.6038 |     0.8205 |              0.5734 |
| Iter 2      | ColTFIDF(2:1) + LinearSVC(damp, C=1.0)            |         0.7546 |            0.7483 |           0.0352 |            0.8239 |         0.8284 |         0.6038 |     0.8205 |              0.5775 |
| Iter 3      | E5-small + LogReg(bal, C=2.0)                     |         0.7732 |            0.7742 |           0.0215 |            0.8355 |         0.8279 |         0.6579 |     0.7407 |              0.6147 |
| Iter 3      | E5-small + LogReg(bal, C=4.0)                     |         0.7844 |            0.7856 |           0.0212 |            0.8407 |         0.834  |         0.7042 |     0.7547 |              0.619  |
| Iter 3      | E5-small + LogReg(damp, C=4.0)                    |         0.7854 |            0.7829 |           0.0509 |            0.8521 |         0.854  |         0.5714 |     0.7761 |              0.7105 |
| Iter 3      | E5-small + ColTFIDF(2:1) + LogReg(bal, C=2.0)     |         0.7677 |            0.7632 |           0.0276 |            0.831  |         0.8298 |         0.6552 |     0.8403 |              0.5882 |
| Iter 3      | E5-small + ColTFIDF(2:1) + LogReg(bal, C=4.0)     |         0.7707 |            0.766  |           0.0378 |            0.8333 |         0.833  |         0.6552 |     0.8448 |              0.6012 |
| Iter 3      | E5-small + ColTFIDF(2:1) + LogReg(damp, C=4.0)    |         0.7725 |            0.7633 |           0.048  |            0.8356 |         0.8381 |         0.6545 |     0.8319 |              0.6174 |
| Iter 3      | E5-small + ColTFIDF(2:1) + LinearSVC(damp, C=1.0) |         0.7654 |            0.7585 |           0.0425 |            0.8358 |         0.84   |         0.6038 |     0.8276 |              0.5915 |

## Selected Winner: `E5-small + LogReg(damp, C=4.0)` (Iter 3)

- **OOF Macro-F1:** 0.7854 (fold mean 0.7829 ± 0.0509)
- **OOF Weighted-F1:** 0.8521 | **OOF Accuracy:** 0.8540
- **Top-30 OOF errors:** [oof_errors.csv](oof_errors.csv) (`Outsourcia` boilerplate false positives on `Service Client` in top-30 errors: **1**)
- **Figures:** [oof_confusion_matrix.png](figures/oof_confusion_matrix.png), [per_class_f1.png](figures/per_class_f1.png), [holdout_confusion_matrix.png](figures/holdout_confusion_matrix.png)

## Single Blind Holdout Evaluation (`n=80`)

> **Note:** `Data & IA` has only **n=1** sample in the 80-row holdout set, so 5-fold CV OOF Macro-F1 on `dev` is the primary metric.

- **Holdout Accuracy:** 0.9125
- **Holdout Weighted-F1:** 0.9005
- **Holdout Macro-F1:** 0.9140
- **Low-confidence & `Autre` pattern:** **7 / 7 (100%)** of the holdout misclassifications were caught inside the **24 / 80** `low_confidence` (`< 0.60`) predictions (meaning **56 / 56** predictions with confidence `>= 0.60` were correct). Moreover, **6 of the 7** holdout errors are `Autre` rows, while recall across the **8 specific categories is 68 / 69 (98.6%)**.

```text
                        precision    recall  f1-score   support

                 Autre     1.0000    0.4545    0.6250        11
Commercial & Marketing     0.9200    1.0000    0.9583        23
             Data & IA     1.0000    1.0000    1.0000         1
    Développement & IT     1.0000    1.0000    1.0000         3
Finance & Comptabilité     0.9333    1.0000    0.9655        14
Ingénierie & Industrie     0.8636    1.0000    0.9268        19
   RH & Administration     1.0000    1.0000    1.0000         2
                 Santé     1.0000    1.0000    1.0000         3
        Service Client     0.7500    0.7500    0.7500         4

              accuracy                         0.9125        80
             macro avg     0.9408    0.9116    0.9140        80
          weighted avg     0.9204    0.9125    0.9005        80
```
