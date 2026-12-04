"""Role 1: temporal / NRW anomaly. Statistical, compares each DMA with its own baseline."""

from statistics import median

RECENT_GUARD_DAYS = 3  # newest days are kept out of the baseline so a new leak cannot hide itself


def _clip(value: float) -> float:
    return max(0.0, min(1.0, value))


def _spread(values: list[float], centre: float, floor_ratio: float) -> float:
    mad = median(abs(v - centre) for v in values)
    return max(1.4826 * mad, abs(centre) * floor_ratio, 0.1)


def _loss(row: dict) -> float:
    return row["inflow_kl"] - row["metered_consumption_kl"]


def analyse(rows: list[dict]) -> dict:
    """`rows` are one DMA's metric rows in time order."""
    if len(rows) < 8:
        return {"available": False, "score": 0, "patterns": [], "evidence": {}, "note": "not enough history"}

    current, earlier = rows[-1], rows[:-1]
    usable = [r for r in earlier if "billing_batch" not in r["data_quality_flags"]]
    base = usable[:-RECENT_GUARD_DAYS][-28:] or usable

    nf_base = median(r["night_flow_kl_h"] for r in base)
    loss_base = median(_loss(r) for r in base)
    inflow_base = median(r["inflow_kl"] for r in base)
    use_base = median(r["metered_consumption_kl"] for r in base)
    nf_sigma = _spread([r["night_flow_kl_h"] for r in base], nf_base, 0.02)

    nf_dev = (current["night_flow_kl_h"] - nf_base) / nf_base if nf_base else 0.0
    loss_now = _loss(current)
    loss_rise = loss_now - loss_base
    loss_ratio = loss_rise / inflow_base if inflow_base else 0.0
    loss_sigma = _spread([_loss(r) for r in base], loss_base, 0.05)

    cusum = 0.0
    for row in rows[-7:]:
        cusum = max(0.0, cusum + (row["night_flow_kl_h"] - nf_base) / nf_sigma - 0.5)

    recent = usable[-3:]
    use_recent = median(r["metered_consumption_kl"] for r in recent)
    inflow_recent = median(r["inflow_kl"] for r in recent)

    patterns: list[str] = []
    is_batch = "billing_batch" in current["data_quality_flags"] or (
        loss_now < 0 and current["metered_consumption_kl"] > use_base * 1.1
    )
    if is_batch:
        patterns.append("billing_artifact")
    elif any("billing_batch" in r["data_quality_flags"] for r in rows[-3:-1]):
        patterns.append("recent_billing_artifact")

    if nf_dev >= 0.08 and loss_ratio >= 0.02:
        patterns.append("night_flow_and_loss_rise")
    elif nf_dev >= 0.25:
        patterns.append("night_flow_uplift")

    nf_step = abs(current["night_flow_kl_h"] / earlier[-1]["night_flow_kl_h"] - 1) if earlier[-1]["night_flow_kl_h"] else 0
    if (
        not is_batch
        and current["metered_consumption_kl"] >= use_recent * 1.05
        and current["inflow_kl"] >= inflow_recent * 1.04
        and nf_step < 0.03
    ):
        patterns.append("demand_surge")

    leak_like = any(p.startswith("night_flow") for p in patterns)
    if leak_like:
        score = 0.6 * _clip(nf_dev / 0.25) + 0.4 * _clip(loss_ratio / 0.10)
        score += 0.2 * _clip(cusum / 8)
    else:
        # Weak movement only: never enough on its own to look like a leak.
        score = min(0.25, 0.6 * _clip(nf_dev / 0.25) + 0.4 * _clip(loss_ratio / 0.10))
    if is_batch:
        score = min(score, 0.10)

    band = None
    if leak_like and loss_rise > 0:
        band = [round(max(0.0, loss_rise - 2 * loss_sigma)), round(loss_rise + 2 * loss_sigma)]

    observed = sum(1 for r in rows if r.get("source") != "generated")
    return {
        "available": True,
        "score": round(100 * _clip(score)),
        "patterns": patterns,
        "evidence": {
            "observation_ts": current["ts"],
            "night_flow_kl_h": round(current["night_flow_kl_h"], 2),
            "night_flow_baseline": round(nf_base, 2),
            "night_flow_change_pct": round(100 * nf_dev, 1),
            "apparent_loss_kl": round(loss_now, 1),
            "apparent_loss_baseline_kl": round(loss_base, 1),
            "cusum": round(cusum, 1),
            "excess_loss_band_kl_day": band,
            "consumption_kl": round(current["metered_consumption_kl"], 1),
            "inflow_kl": round(current["inflow_kl"], 1),
            "baseline_days": len(base),
            "observed_rows": observed,
        },
        "note": "",
    }
