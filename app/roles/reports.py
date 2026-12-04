"""Role 3: citizen reports. Map to a DMA, classify, remove duplicates, weigh by channel."""

import math
from datetime import datetime, timedelta

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ..config import CHANNEL_WEIGHT, DUPLICATE_SIMILARITY, DUPLICATE_WINDOW_MINUTES, REPORT_WINDOW_HOURS
from ..util import parse_ts
from .classifier import classify, normalise


def resolve_dma(report: dict, gazetteer: list[dict]) -> tuple[str | None, str]:
    """Hint first, then landmark/alias match. Ambiguous or unknown places are not guessed."""
    if report.get("dma_id_hint"):
        return report["dma_id_hint"], "hint"
    haystack = normalise(f"{report.get('landmark') or ''} {report.get('text') or ''}")
    matches = set()
    for entry in gazetteer:
        names = [entry["landmark"], *(entry.get("aliases") or "").split("|")]
        if any(n and normalise(n) in haystack for n in names):
            matches.add(entry["dma_id"])
    if len(matches) == 1:
        return matches.pop(), "gazetteer"
    return None, "ambiguous" if matches else "unmatched"


def prepare(reports: list[dict], gazetteer: list[dict]) -> list[dict]:
    """Annotate every report with its DMA, category and duplicate cluster."""
    prepared = []
    for report in sorted(reports, key=lambda r: (r["ts"], r["report_id"])):
        dma_id, method = resolve_dma(report, gazetteer)
        prepared.append({**report, "dma_id": dma_id, "mapping": method, **classify(report["text"]), "cluster": None})
    if not prepared:
        return prepared

    matrix = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), preprocessor=normalise).fit_transform(
        [r["text"] for r in prepared]
    )
    similarity = cosine_similarity(matrix)
    cluster_of: dict = {}
    window = timedelta(minutes=DUPLICATE_WINDOW_MINUTES)
    for i, report in enumerate(prepared):
        cluster = None
        if report.get("duplicate_of") in cluster_of:
            cluster = cluster_of[report["duplicate_of"]]
        else:
            for j in range(i):
                other = prepared[j]
                if (
                    report["dma_id"]
                    and other["dma_id"] == report["dma_id"]
                    and parse_ts(report["ts"]) - parse_ts(other["ts"]) <= window
                    and similarity[i, j] >= DUPLICATE_SIMILARITY
                ):
                    cluster = other["cluster"]
                    break
        report["cluster"] = cluster or report["report_id"]
        cluster_of[report["report_id"]] = report["cluster"]
    return prepared


def analyse(prepared: list[dict], dma_id: str, as_of: datetime, cleared_at=None) -> dict:
    since = as_of - timedelta(hours=REPORT_WINDOW_HOURS)
    mine = [
        r
        for r in prepared
        if r["dma_id"] == dma_id
        and since <= parse_ts(r["ts"]) <= as_of
        and not (cleared_at and parse_ts(r["ts"]) <= cleared_at)
    ]
    clusters: dict = {}
    for report in mine:
        clusters.setdefault(report["cluster"], []).append(report)

    weighted, categories, summary = 0.0, {}, []
    for cluster_id, members in clusters.items():
        supply = [m for m in members if m["category"] != "other"]
        if supply:
            weighted += max(CHANNEL_WEIGHT.get(m["channel"], 0.4) for m in supply)
            category = supply[0]["category"]
            categories[category] = categories.get(category, 0) + 1
        summary.append(
            {"cluster": cluster_id, "size": len(members), "text": members[0]["text"], "category": members[0]["category"]}
        )

    return {
        "available": True,
        "score": round(100 * (1 - math.exp(-weighted / 2.0))),
        "evidence": {
            "raw_reports": len(mine),
            "unique_reports": len(clusters),
            "duplicates_removed": len(mine) - len(clusters),
            "weighted_signal": round(weighted, 2),
            "categories": categories,
            "channels": sorted({r["channel"] for r in mine}),
            "clusters": sorted(summary, key=lambda c: -c["size"]),
            "window_hours": REPORT_WINDOW_HOURS,
        },
        "note": "",
    }
