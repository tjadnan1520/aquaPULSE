"""Role 4: impact ranker. Critical sites, population and service deadline."""

import math

SITE_WEIGHT = {"hospital": 1.0, "clinic": 0.8, "school": 0.5}


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> int:
    x = math.radians(lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2))
    y = math.radians(lat2 - lat1)
    return round(6371000 * math.hypot(x, y))


def analyse(dma: dict, sites: list[dict], orders: list[dict], max_population: float) -> dict:
    nearby = [
        {
            "name": s["name"],
            "type": s["site_type"],
            "distance_m": distance_m(float(dma["centroid_lat"]), float(dma["centroid_lon"]), float(s["lat"]), float(s["lon"])),
        }
        for s in sites
        if s["dma_id"] == dma["dma_id"]
    ]
    site_score = min(1.0, sum(SITE_WEIGHT.get(s["type"], 0.3) for s in nearby))
    population = float(dma["population_est"])
    impact = 0.6 * site_score + 0.4 * (population / max_population if max_population else 0)

    deadlines = [float(o["sla_hours_remaining"]) for o in orders if o["status"] != "closed" and o.get("sla_hours_remaining") is not None]
    hours = min(deadlines) if deadlines else None
    sla = 0.0 if hours is None else max(0.0, min(1.0, 1 - hours / 120))

    return {
        "available": True,
        "score": round(100 * min(1.0, impact)),
        "sla_score": round(100 * sla),
        "evidence": {"critical_sites": nearby, "population": int(population), "sla_hours_remaining": hours},
        "note": "",
    }
