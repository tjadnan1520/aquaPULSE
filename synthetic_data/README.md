# Synthetic data

Everything listed here is synthetic. None of it is a real measurement or a real complaint.

| Data | File | How it was made |
|---|---|---|
| Baseline metric history, 28 days for each of 8 DMAs | [generated_history.csv](generated_history.csv) | [app/history.py](../app/history.py), seed 2026, around each DMA's first observed row. Rows are marked `source=generated`, flag `estimated` |
| Complaint phrases for training (504 rows, 72 distinct phrases) | [report_train.csv](../ml/report_train.csv) | Drafted with an AI assistant, [make_report_data.py](../ml/make_report_data.py) |
| Complaint phrases for testing (40) | [report_test.csv](../ml/report_test.csv) | Same script and author, so not independent of training |
| 400 constructed series for checking the leak rules | Not stored; rebuilt on each run | [evaluate.py](../ml/evaluate.py), results in [evaluation.json](../ml/evaluation.json) |

Regenerate the history with `python scripts/export_synthetic_data.py`.

The organiser's original files in [Data_Pack](../Data_Pack) are unchanged. Method, assumptions and limits: [data note](../docs/DATA_NOTE.md).
