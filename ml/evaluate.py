"""Measure the trained report classifier and check the statistical leak detector.

Writes ml/evaluation.json. Every figure is on synthetic data written by the team.
"""

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score  # noqa: E402
from sklearn.model_selection import StratifiedGroupKFold, cross_val_score  # noqa: E402

from app.roles import classifier, temporal  # noqa: E402


def evaluate_classifier() -> dict:
    train_x, train_y = classifier.load_labelled(ROOT / "ml" / "report_train.csv")
    test_x, test_y = classifier.load_labelled(ROOT / "ml" / "report_test.csv")
    model = classifier.build_model(train_x, train_y)
    predicted = list(model.predict(test_x))
    report = classification_report(test_y, predicted, output_dict=True, zero_division=0)

    # Group by base phrase (7 place variants each) so variants never straddle train and validation.
    groups = [i // 7 for i in range(len(train_x))]
    folds = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=0)
    cv = cross_val_score(classifier.build_model(train_x, train_y), train_x, train_y, groups=groups, cv=folds)

    labels = list(classifier.LABELS)
    return {
        "model": "TF-IDF char_wb 2-4 grams + LogisticRegression(C=10, balanced)",
        "train_examples": len(train_x),
        "unique_train_phrases": len(train_x) // 7,
        "test_examples": len(test_x),
        "test_accuracy": round(accuracy_score(test_y, predicted), 3),
        "test_macro_f1": round(f1_score(test_y, predicted, average="macro"), 3),
        "grouped_5fold_cv_accuracy_mean": round(float(cv.mean()), 3),
        "grouped_5fold_cv_accuracy_std": round(float(cv.std()), 3),
        "keyword_baseline_accuracy": round(accuracy_score(test_y, [classifier.keyword_category(t) for t in test_x]), 3),
        "per_class": {k: {"precision": round(report[k]["precision"], 2), "recall": round(report[k]["recall"], 2),
                          "f1": round(report[k]["f1-score"], 2), "support": int(report[k]["support"])} for k in labels},
        "labels": labels,
        "confusion_matrix": confusion_matrix(test_y, predicted, labels=labels).tolist(),
        "errors": [{"text": t, "true": y, "predicted": str(p)} for t, y, p in zip(test_x, test_y, predicted) if y != p],
    }


def _series(kind: str, rng: random.Random, size: float) -> list[dict]:
    night, use, loss = rng.uniform(7, 22), rng.uniform(240, 700), rng.uniform(10, 30)
    rows = []
    for day in range(31):
        row = {"night_flow_kl_h": night * (1 + rng.gauss(0, 0.015)), "metered_consumption_kl": use * (1 + rng.gauss(0, 0.008)),
               "data_quality_flags": ["ok"], "source": "generated" if day < 28 else "observed", "ts": f"day-{day:02d}"}
        day_loss = loss * (1 + rng.gauss(0, 0.05))
        if day >= 28 and kind == "leak":
            step = size * (day - 27) / 3
            row["night_flow_kl_h"] += night * step
            day_loss += use * step * 0.45
        if day == 30 and kind == "surge":
            row["metered_consumption_kl"] *= 1.10
        row["inflow_kl"] = row["metered_consumption_kl"] + day_loss
        if day == 30 and kind == "billing":
            row["metered_consumption_kl"] *= 1.35
            row["data_quality_flags"] = ["billing_batch"]
        rows.append(row)
    return rows


def evaluate_detector(per_kind: int = 100) -> dict:
    rng = random.Random(7)
    counts: dict = {}
    tp = fp = fn = 0
    for kind in ("normal", "leak", "surge", "billing"):
        flagged = 0
        for _ in range(per_kind):
            result = temporal.analyse(_series(kind, rng, rng.uniform(0.05, 0.45)))
            leak = any(p.startswith("night_flow") for p in result["patterns"])
            flagged += leak
            tp += leak and kind == "leak"
            fp += leak and kind != "leak"
            fn += (not leak) and kind == "leak"
        counts[kind] = {"series": per_kind, "flagged_as_leak_pattern": flagged}
    return {
        "method": "robust baseline + CUSUM + rules (not trained)",
        "cases": per_kind * 4,
        "by_kind": counts,
        "leak_precision": round(tp / (tp + fp), 3) if tp + fp else 0.0,
        "leak_recall": round(tp / (tp + fn), 3) if tp + fn else 0.0,
        "injected_leak_size": "night flow +5% to +45%",
        "warning": "Constructed cases written by the same team as the rules. Not a field accuracy figure.",
    }


def holdout() -> list[dict]:
    """Organiser holdout rows, applied on top of the loaded baseline (offline only)."""
    from app.history import generate_history
    from app.ingest import MetricRow, read_csv, validate_rows

    samples = ROOT / "Data_Pack" / "samples"
    dmas = {r["dma_id"] for r in read_csv(samples / "dma_master.csv")}
    observed, _ = validate_rows(read_csv(samples / "dma_metrics.csv"), MetricRow, dmas, "eval")
    results = []
    for row in read_csv(samples / "holdout_injection.csv"):
        series = sorted([r for r in generate_history(observed) + observed if r["dma_id"] == row["dma_id"]], key=lambda r: r["ts"])
        # The file gives night flow only; other fields keep their last known values.
        series.append({**series[-1], "ts": row["ts"], "night_flow_kl_h": float(row["night_flow_kl_h"])})
        out = temporal.analyse(series)
        results.append({"dma_id": row["dma_id"], "expected": row["ground_truth_tag"], "score": out["score"],
                        "patterns": out["patterns"],
                        "night_flow_change_pct": out["evidence"]["night_flow_change_pct"]})
    return results


if __name__ == "__main__":
    import logging

    logging.getLogger("aquapulse").disabled = True
    result = {"report_classifier": evaluate_classifier(), "temporal_detector": evaluate_detector(), "holdout": holdout()}
    (ROOT / "ml" / "evaluation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=1))
