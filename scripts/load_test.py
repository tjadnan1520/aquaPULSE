"""Load test the prioritisation API. Usage: python scripts/load_test.py --url http://localhost:8000"""

import argparse
import asyncio
import json
import time
from pathlib import Path

import httpx


async def run(url: str, path: str, total: int, concurrency: int) -> dict:
    latencies: list[float] = []
    errors = 0
    gate = asyncio.Semaphore(concurrency)
    limits = httpx.Limits(max_connections=concurrency, max_keepalive_connections=concurrency)
    async with httpx.AsyncClient(base_url=url, timeout=30, limits=limits) as client:
        async def one():
            nonlocal errors
            async with gate:
                started = time.perf_counter()
                try:
                    response = await client.get(path)
                    errors += response.status_code != 200
                except httpx.HTTPError:
                    errors += 1
                latencies.append((time.perf_counter() - started) * 1000)

        begin = time.perf_counter()
        await asyncio.gather(*(one() for _ in range(total)))
        elapsed = time.perf_counter() - begin

    latencies.sort()
    at = lambda q: round(latencies[min(len(latencies) - 1, int(q * len(latencies)))], 1)  # noqa: E731
    return {"path": path, "requests": total, "concurrency": concurrency, "errors": errors,
            "error_rate_pct": round(100 * errors / total, 2), "throughput_rps": round(total / elapsed, 1),
            "latency_ms": {"p50": at(0.50), "p95": at(0.95), "p99": at(0.99), "max": round(latencies[-1], 1)},
            "run_at": time.strftime("%Y-%m-%d %H:%M %z")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--path", default="/api/queue")
    parser.add_argument("--requests", type=int, default=1000)
    parser.add_argument("--concurrency", type=int, default=25)
    parser.add_argument("--target", default="local")
    args = parser.parse_args()
    result = asyncio.run(run(args.url, args.path, args.requests, args.concurrency))
    result["target"] = args.target
    out = Path(__file__).resolve().parent.parent / "docs" / "load_test_results.json"
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
