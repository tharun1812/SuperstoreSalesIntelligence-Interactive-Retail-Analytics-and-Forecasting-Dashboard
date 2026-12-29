"""Rebuild tests/fixtures/superstore_sample.csv: 300 raw order lines spread over every month.

Stratifying by month keeps the sample long enough for the forecast and anomaly code paths
that the app tests exercise. The Superstore data is synthetic, so no anonymisation is needed.
"""

from __future__ import annotations

import io
from pathlib import Path

import pandas as pd

from dashboard import data

SEED = 42
ROWS = 300


def main() -> None:
    raw, _ = data.read_raw(data.DEFAULT_PATH)
    orders = raw[pd.to_numeric(raw["Row ID"], errors="coerce").notna()]
    month = pd.to_datetime(orders["Order Date"], format=data.DATE_FORMAT).dt.to_period("M")
    per_month = orders.groupby(month, group_keys=False).sample(n=6, random_state=SEED)
    rest = orders.drop(per_month.index).sample(n=ROWS - len(per_month), random_state=SEED)
    sample = pd.concat([per_month, rest]).sort_values(
        "Row ID", key=lambda s: s.astype(int))
    buffer = io.StringIO()
    sample.to_csv(buffer, index=False, lineterminator="\n")
    out = Path("tests") / "fixtures" / "superstore_sample.csv"
    out.write_text(buffer.getvalue(), encoding="utf-8", newline="")
    print(f"Wrote {out} ({len(sample)} rows)")


if __name__ == "__main__":
    main()
