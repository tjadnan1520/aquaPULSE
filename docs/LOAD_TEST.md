# Load test

**Path:** `GET /api/queue`, the prioritisation API the dashboard reads.
**Method:** `scripts/load_test.py` (asyncio + httpx) against the Docker Compose container, client on the same laptop, 4 December 2026.

```bash
python scripts/load_test.py --requests 1000 --concurrency 25
python scripts/load_test.py --requests 2000 --concurrency 100
```

| Concurrent | Requests | Errors | Throughput | p50 | p95 | p99 |
|---|---|---|---|---|---|---|
| 25 | 1000 | 0 (0%) | 393.7 req/s | 50 ms | 150 ms | 223 ms |
| 100 | 2000 | 0 (0%) | 239.8 req/s | 188 ms | 1678 ms | 3423 ms |

Raw results: `load_test_results.json` (25), `load_test_results_c100.json` (100). The script overwrites the first file.

## Finding and fix

The first version converted the queue to JSON on every request. At 100 concurrent it gave 97 req/s, p50 628 ms, p95 2972 ms. The queue is now converted once per data change, giving about 250 req/s and p50 near 170-190 ms at 100 concurrent.

## Reading the results

- No errors at either level. At 25 concurrent, well above a control room's expected use, response is fast. Repeated runs vary (p95 between about 70 and 150 ms).
- At 100 concurrent the slowest requests take seconds. This is a single worker process; more workers would need shared state first.
- Client and server shared one machine, so this is not a capacity figure for production.
- Only reads were tested, not ingest or scenario replay under load.
