"""Download, load, validate and filter the Sample Superstore orders."""

from __future__ import annotations

import hashlib
import io
import os
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import pandas as pd

# The canonical Tableau file is not on a stable public URL, so we pin one GitHub mirror and
# its checksum: if the mirror ever changes, the download fails loudly instead of silently
# feeding different numbers into the README.
DATA_URL = "https://raw.githubusercontent.com/leonism/sample-superstore/master/data/superstore.csv"
DATA_SHA256 = "af443ca30d732c886f7a1d603f9492f98e9a88c268d47cbc146fe758b1f5d65d"
DEFAULT_PATH = Path("data") / "superstore.csv"

TEXT_COLUMNS = [
    "Order ID", "Ship Mode", "Customer ID", "Customer Name", "Segment", "Country", "City",
    "State", "Postal Code", "Region", "Product ID", "Category", "Sub-Category", "Product Name",
]
DATE_COLUMNS = ["Order Date", "Ship Date"]
FLOAT_COLUMNS = ["Sales", "Discount", "Profit"]
INT_COLUMNS = ["Row ID", "Quantity"]
REQUIRED_COLUMNS = [
    "Row ID", "Order ID", "Order Date", "Ship Date", "Ship Mode", "Customer ID", "Customer Name",
    "Segment", "Country", "City", "State", "Postal Code", "Region", "Product ID", "Category",
    "Sub-Category", "Product Name", "Sales", "Quantity", "Discount", "Profit",
]
DATE_FORMAT = "%m/%d/%Y"


@dataclass(frozen=True)
class LoadResult:
    """Clean orders plus the facts about loading that the README reports."""

    orders: pd.DataFrame
    encoding: str
    raw_rows: int
    dropped_rows: int
    padded_postal_codes: int
    missing_postal_codes: int


def download(dest: Path = DEFAULT_PATH, url: str = DATA_URL, timeout: float = 60.0,
             sha256: str | None = DATA_SHA256) -> Path:
    """Fetch the CSV and write it atomically, so a failed download never leaves a half file."""
    with urllib.request.urlopen(url, timeout=timeout) as response:
        payload = response.read()
    if sha256 is not None:
        digest = hashlib.sha256(payload).hexdigest()
        if digest != sha256:
            raise ValueError(f"Checksum mismatch for {url}: expected {sha256}, got {digest}")
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=dest.name, suffix=".part")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
        os.replace(tmp, dest)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return dest


def decode(raw: bytes) -> tuple[str, str]:
    """Try UTF-8, then cp1252 (how Excel saves most copies: it has curly quotes and dashes that
    latin-1 lacks), then latin-1, which accepts any byte and so always succeeds."""
    for codec, name in (("utf-8-sig", "utf-8"), ("cp1252", "cp1252")):
        try:
            return raw.decode(codec), name
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1"), "latin-1"


def read_raw(source: Path | bytes) -> tuple[pd.DataFrame, str]:
    """Read every column as text so nothing (postal codes, IDs) is mangled before validation."""
    raw = Path(source).read_bytes() if not isinstance(source, bytes) else source
    text, encoding = decode(raw)
    frame = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False, na_values=[""])
    return frame, encoding


def clean(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Validate columns, drop non-order rows and cast every column to its real type."""
    missing = [c for c in REQUIRED_COLUMNS if c not in raw.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")
    frame = raw[REQUIRED_COLUMNS].copy()

    # Some exports append the workbook's 'People' and 'Returns' sheets below the orders;
    # those rows have a non-numeric Row ID and no order date.
    is_order = pd.to_numeric(frame["Row ID"], errors="coerce").notna()
    dropped = int((~is_order).sum())
    frame = frame[is_order].copy()

    required_present = frame.drop(columns="Postal Code").notna().all(axis=1)
    if not required_present.all():
        bad = frame.index[~required_present][:5].tolist()
        raise ValueError(f"Order rows with empty required fields, e.g. index {bad}")

    for col in DATE_COLUMNS:
        try:
            frame[col] = pd.to_datetime(frame[col], format=DATE_FORMAT)
        except ValueError as exc:
            raise ValueError(f"Column {col!r} is not month/day/year: {exc}") from exc
    for col in FLOAT_COLUMNS:
        frame[col] = pd.to_numeric(frame[col], errors="raise").astype("float64")
    for col in INT_COLUMNS:
        frame[col] = pd.to_numeric(frame[col], errors="raise").astype("int64")

    # Spreadsheet round-trips turned New England ZIP codes such as 01852 into 1852.
    postal = frame["Postal Code"]
    short = postal.notna() & (postal.str.len() < 5)
    frame["Postal Code"] = postal.where(~short, postal.str.zfill(5)).astype("string")
    for col in TEXT_COLUMNS:
        if col != "Postal Code":
            frame[col] = frame[col].astype("string")

    _check_ranges(frame)
    report = {
        "dropped_rows": dropped,
        "padded_postal_codes": int(short.sum()),
        "missing_postal_codes": int(frame["Postal Code"].isna().sum()),
    }
    return frame.reset_index(drop=True), report


def _check_ranges(frame: pd.DataFrame) -> None:
    """Fail early on values that would make every downstream number meaningless."""
    if not frame["Discount"].between(0, 1).all():
        raise ValueError("Discount must be a fraction between 0 and 1")
    if (frame["Sales"] <= 0).any():
        raise ValueError("Sales must be positive")
    if (frame["Quantity"] <= 0).any():
        raise ValueError("Quantity must be positive")
    if (frame["Ship Date"] < frame["Order Date"]).any():
        raise ValueError("Ship Date before Order Date")
    if frame["Row ID"].duplicated().any():
        raise ValueError("Row ID is not unique")


def load(source: Path | bytes = DEFAULT_PATH) -> LoadResult:
    """Read and clean the orders file."""
    raw, encoding = read_raw(source)
    orders, report = clean(raw)
    return LoadResult(orders=orders, encoding=encoding, raw_rows=len(raw), **report)


def filter_orders(orders: pd.DataFrame, start: pd.Timestamp | None = None,
                  end: pd.Timestamp | None = None, regions: Iterable[str] | None = None,
                  segments: Iterable[str] | None = None,
                  categories: Iterable[str] | None = None) -> pd.DataFrame:
    """Apply the sidebar filters; None means 'no filter', an empty list means 'nothing'."""
    mask = pd.Series(True, index=orders.index)
    if start is not None:
        mask &= orders["Order Date"] >= pd.Timestamp(start)
    if end is not None:
        mask &= orders["Order Date"] <= pd.Timestamp(end)
    for col, values in (("Region", regions), ("Segment", segments), ("Category", categories)):
        if values is not None:
            mask &= orders[col].isin(list(values))
    return orders[mask]
