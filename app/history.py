"""Generate a labelled synthetic baseline. Original rows are never modified."""

import random
from datetime import timedelta

from .config import HISTORY_DAYS, HISTORY_SEED
from .util import iso, parse_ts


def generate_history(observed: list[dict], days: int = HISTORY_DAYS, seed: int = HISTORY_SEED) -> list[dict]:
    """Create `days` rows before each DMA's first observed row, around that row's values."""
    first: dict = {}
    for row in sorted(observed, key=lambda r: r["ts"]):
        first.setdefault(row["dma_id"], row)

    generated = []
    for dma_id in sorted(first):
        anchor = first[dma_id]
        rng = random.Random(f"{seed}:{dma_id}")
        start = parse_ts(anchor["ts"])
        loss = anchor["inflow_kl"] - anchor["metered_consumption_kl"]
        for offset in range(days, 0, -1):
            consumption = anchor["metered_consumption_kl"] * (1 + rng.gauss(0, 0.008))
            day_loss = loss * (1 + rng.gauss(0, 0.05))
            generated.append(
                {
                    "dma_id": dma_id,
                    "ts": iso(start - timedelta(days=offset)),
                    "metered_consumption_kl": round(consumption, 1),
                    "night_flow_kl_h": round(anchor["night_flow_kl_h"] * (1 + rng.gauss(0, 0.015)), 2),
                    "inflow_kl": round(consumption + day_loss, 1),
                    "data_quality_flags": ["estimated"],
                    "source": "generated",
                }
            )
    return generated
