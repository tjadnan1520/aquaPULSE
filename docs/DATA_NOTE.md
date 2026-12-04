# Data note

All values are synthetic. IDs, coordinates and polygons do not describe real assets.

## What we added

| Addition | How | Label |
|---|---|---|
| 28 days of metric history per DMA | `app/history.py`, seed 2026, before each DMA's first observed row | `source=generated`, flag `estimated`, green dots mark observed rows in charts |
| Complaint phrases | `ml/make_report_data.py` | Drafted with an AI assistant, used only to train and test the classifier |
| Constructed detector cases | `ml/evaluate.py` | Evaluation only |

Original rows are never modified.

## Generation method

For each DMA, around its first observed row: consumption varies by about 0.8% (normal noise), night flow by about 1.5%, apparent loss by about 5%. Inflow = consumption + apparent loss. There is no weekly cycle, season, rain or heat.

## Assumptions

- The first observed row is "normal". For the five DMAs with a single day of data, the baseline is built from that same day, so **an anomaly already present on that day cannot be detected**. Their confidence is reduced.
- The newest 3 days are excluded from the baseline so a new leak does not become normal.
- Billing-batch rows are excluded from baselines.
- A daily row is evaluated at 18:00Z of its day (the replay clock).
- Crew shifts repeat daily. `busy` crews stay busy.
- Feeds not mentioned in Scenario C stay live.
- Scenario E: pressure events and reports from before the closure time are treated as addressed.
- Reports older than 48 hours are not counted.
- The holdout rows give night flow only; other values keep their last reading.

## Validation

Every loaded file is validated against models that mirror `Data_Pack/schemas` (`app/ingest.py`, `app/schemas.py`), including the two scenario JSON files. Bad rows are rejected with a reason and logged. One rule is stricter than the schema: `inflow_kl` is required on metric rows, because apparent loss cannot be computed without it.

## Estimated loss band

Shown only when a night-flow rise is flagged: apparent loss above the baseline, plus or minus two baseline spreads (minimum spread 5% of the baseline loss). It is an indication from short synthetic history, not a measured leak volume.

## Handling the known quirks

| Quirk | Handling |
|---|---|
| Flags are a string in CSV, array in schema | Split on `\|` |
| `null` written as text | Converted to empty |
| Partial `duplicate_of` | Text and time similarity |
| Wrong `language` label | Label ignored; features are character based |
| Missing `dma_id_hint` | Landmark and alias match; vague or ambiguous places are listed for a human, not guessed |
| Scenario C flag-only rows | Values and observation timestamp kept, flags added |
| Billing batch with negative apparent loss | Treated as data artifact |
| Invalid rows | Negative value, bad time, unknown DMA, unknown flag, non-number and missing DMA are rejected and logged |
| Polygons for 2 of 8 DMAs | Others drawn at centre point |
| `ground_truth_tag` | Dropped at ingest; used only in offline evaluation |

## Limitations

Four observed days at most, a smooth generated baseline that makes deviations look cleaner than in reality, a small gazetteer, and pressure sensors in only 3 DMAs (the other 5 show confidence 54% and "review required").
