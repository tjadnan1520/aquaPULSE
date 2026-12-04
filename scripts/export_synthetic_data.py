"""Write the generated baseline history to a CSV, using the same code as the application.

Usage: python scripts/export_synthetic_data.py
"""

import csv
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import DATA_DIR  # noqa: E402
from app.history import generate_history  # noqa: E402
from app.ingest import MetricRow, read_csv, validate_rows  # noqa: E402

FIELDS = ["dma_id", "ts", "metered_consumption_kl", "night_flow_kl_h", "inflow_kl", "data_quality_flags", "source"]


def main() -> None:
    logging.getLogger("aquapulse").disabled = True
    samples = DATA_DIR / "samples"
    dmas = {r["dma_id"] for r in read_csv(samples / "dma_master.csv")}
    observed, _ = validate_rows(read_csv(samples / "dma_metrics.csv"), MetricRow, dmas, "export")
    rows = generate_history(observed)

    folder = ROOT / "synthetic_data"
    folder.mkdir(exist_ok=True)
    with open(folder / "generated_history.csv", "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({**row, "data_quality_flags": "|".join(row["data_quality_flags"])})
    print(f"wrote {len(rows)} rows for {len({r['dma_id'] for r in rows})} DMAs")


if __name__ == "__main__":
    main()
