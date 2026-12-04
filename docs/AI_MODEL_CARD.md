# AI model card

## Summary: what is trained and what is not

| Role | Method | Trained? |
|---|---|---|
| R1 Temporal / NRW anomaly | Median and MAD baseline, CUSUM, apparent-loss rules | No |
| R2 Hydraulic stress | Weighted rules: pressure severity, work-order age, feed freshness | No |
| R3 Citizen reports | **Character n-gram TF-IDF + logistic regression**; TF-IDF cosine similarity for duplicates | **Yes (classifier)** |
| R4 Impact | Weighted score: critical sites, population, SLA | No |
| Fusion | Hand-written policy | No |

No LLM, GPU or external AI service is used.

## Trained model: complaint classifier

- **Task:** label a report as `no_water`, `low_pressure`, `visible_leak` or `other`. Only `other` is excluded from the report score.
- **Languages:** Bangla, English, Banglish.
- **Features:** `TfidfVectorizer(analyzer="char_wb", ngram_range=(2,4), sublinear_tf=True)` after Unicode NFC, lower-casing, removing chandrabindu and punctuation.
- **Classifier:** `LogisticRegression(C=10, class_weight="balanced", max_iter=2000, random_state=0)` (scikit-learn 1.9.0).
- **Training:** at start-up from `ml/report_train.csv`. 504 rows = 72 phrases × 7 place-name variants. The phrases were drafted with an AI assistant (Claude); some are taken from or closely resemble Data_Pack reports. Generator: `ml/make_report_data.py`.
- **Low confidence:** below probability 0.35 the keyword rules decide. If training fails, keyword rules are used.

## Measured results (`python ml/evaluate.py` → `ml/evaluation.json`)

Test set: 40 separately worded phrases (10 per class), not used in training.

| Metric | Value |
|---|---|
| Test accuracy | **0.825** |
| Test macro F1 | **0.819** |
| Grouped 5-fold cross-validation accuracy (unseen base phrases) | **0.664 ± 0.074** |
| Keyword-only baseline accuracy | 0.500 |

| Class | Precision | Recall | F1 |
|---|---|---|---|
| no_water | 0.62 | 1.00 | 0.77 |
| low_pressure | 1.00 | 0.80 | 0.89 |
| visible_leak | 0.91 | 1.00 | 0.95 |
| other | 1.00 | 0.50 | 0.67 |

Confusion matrix (rows = true, columns = predicted: no_water, low_pressure, visible_leak, other):

```
no_water      10  0  0  0
low_pressure   2  8  0  0
visible_leak   0  0 10  0
other          4  0  1  5
```

### How to read this

- Train and test phrases come from the same author (the AI assistant) in one sitting, and Data_Pack wording leaked into training, so they are not independent. Correct classification of Data_Pack reports is not separate evidence. Real reports will be harder.
- The cross-validation figure (66%) is the more cautious estimate.
- **Main weakness:** half of unrelated complaints ("water looks muddy", "office hours") are read as supply problems, which can inflate the report score. Fusion limits the effect: reports are 25% of risk, and reports without metric support lead only to field verification.
- The test set was not used to tune the model.

## Duplicate detection

Explicit `duplicate_of`, otherwise same DMA, within 60 minutes, cosine similarity ≥ 0.55. It does not match the same complaint written in different languages, so "unique reports" can be an over-count. In Scenario B, 10 raw reports become 4 clusters.

Report signal: best channel weight per cluster (call centre 1.0, ward booth 1.0, app 0.8, social 0.4), then `100·(1−e^(−sum/2))`. A viral post therefore counts once.

## Statistical detector check (not trained)

400 constructed series, 100 per kind (`ml/evaluate.py`):

| Kind | Flagged as leak pattern |
|---|---|
| Injected leak (night flow +5% to +45%) | 93 / 100 |
| Normal | 0 / 100 |
| Demand surge | 0 / 100 |
| Billing batch | 0 / 100 |

Precision 1.00, recall 0.93. **These cases were built by the same author as the rules, with clean noise. This checks that the logic behaves as intended; it is not field accuracy.**

## Organiser holdout (`holdout_injection.csv`, offline only)

| DMA | Expected | Result |
|---|---|---|
| DMA-BRD-005 | leak onset | Flagged `night_flow_uplift`, score 80 (+67.4%) |
| DMA-UTT-011 | normal | Not flagged, score 0 (−1.6%) |

The file gives night flow only; other fields keep their last known values.

## Confidence is not a probability

The confidence value is a policy score that records how much the evidence should be trusted. It has not been calibrated against outcomes.

## Before real use

Labelled field reports, months of real DMA history, confirmed leak outcomes for threshold calibration, and drift monitoring.
