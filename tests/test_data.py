import hashlib
import io
import urllib.request

import pandas as pd
import pytest

from dashboard import data
from tests.helpers import FIXTURE


def raw_text() -> str:
    return FIXTURE.read_text(encoding="utf-8")


def test_fixture_loads_with_expected_types():
    result = data.load(FIXTURE)
    df = result.orders
    assert len(df) == 300 and result.dropped_rows == 0 and result.encoding == "utf-8"
    assert list(df.columns) == data.REQUIRED_COLUMNS
    assert pd.api.types.is_datetime64_any_dtype(df["Order Date"])
    assert pd.api.types.is_float_dtype(df["Sales"]) and pd.api.types.is_integer_dtype(df["Quantity"])
    assert pd.api.types.is_string_dtype(df["Postal Code"])
    assert df["Postal Code"].dropna().str.len().eq(5).all()


def test_cp1252_file_falls_back_and_keeps_accents_and_quotes():
    text = raw_text().replace("Tracy Blumstein", "José Núñez", 1)
    assert "”" in text  # the sample has curly quotes, which latin-1 cannot encode
    result = data.load(text.encode("cp1252"))
    assert result.encoding == "cp1252"
    assert "José Núñez" in set(result.orders["Customer Name"])


def test_bytes_undefined_in_cp1252_fall_back_to_latin1():
    text = raw_text().encode("ascii", errors="replace").decode("ascii")
    text = text.replace("Tracy Blumstein", "Tracy\x81Blumstein", 1)
    result = data.load(text.encode("latin-1"))
    assert result.encoding == "latin-1"
    assert "Tracy\x81Blumstein" in set(result.orders["Customer Name"])


def test_utf8_with_bom_is_read_as_utf8():
    result = data.load(("\ufeff" + raw_text()).encode("utf-8"))
    assert result.encoding == "utf-8" and "Row ID" in result.orders.columns


def test_dates_are_month_first():
    header, first, *_ = raw_text().splitlines()
    fields = first.split(",")
    fields[2], fields[3] = "1/2/2016", "1/9/2016"
    df = data.load(("\n".join([header, ",".join(fields)]) + "\n").encode()).orders
    assert df.loc[0, "Order Date"] == pd.Timestamp("2016-01-02")
    assert df.loc[0, "Ship Date"] == pd.Timestamp("2016-01-09")


def test_day_first_dates_are_rejected():
    text = raw_text().replace("9/17/2016", "17/09/2016", 1)
    with pytest.raises(ValueError, match="Order Date"):
        data.load(text.encode())


def test_missing_column_is_reported():
    raw, _ = data.read_raw(FIXTURE)
    with pytest.raises(ValueError, match="Profit"):
        data.clean(raw.drop(columns="Profit"))


def test_appended_workbook_sheets_are_dropped():
    junk = "Person,Region\nAnna Andreadi,West\nReturned,Order ID\nYes,CA-2016-117415\n"
    result = data.load((raw_text() + junk).encode())
    assert result.dropped_rows == 4 and len(result.orders) == 300


def test_short_postal_codes_are_zero_padded():
    raw, _ = data.read_raw(FIXTURE)
    raw.loc[0, "Postal Code"] = "1852"
    orders, report = data.clean(raw)
    assert orders.loc[0, "Postal Code"] == "01852" and report["padded_postal_codes"] >= 1


def test_discount_out_of_range_is_rejected():
    raw, _ = data.read_raw(FIXTURE)
    raw.loc[0, "Discount"] = "1.5"
    with pytest.raises(ValueError, match="Discount"):
        data.clean(raw)


def test_filter_orders():
    df = data.load(FIXTURE).orders
    west = data.filter_orders(df, regions=["West"])
    assert set(west["Region"]) == {"West"}
    assert data.filter_orders(df, categories=[]).empty
    window = data.filter_orders(df, start="2017-01-01", end="2017-12-31")
    assert window["Order Date"].dt.year.eq(2017).all() and len(window) > 0


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_download_writes_atomically_and_checks_checksum(tmp_path, monkeypatch):
    payload = FIXTURE.read_bytes()
    seen = {}

    def fake_urlopen(url, timeout):
        seen["timeout"] = timeout
        return FakeResponse(payload)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    dest = tmp_path / "sub" / "superstore.csv"
    data.download(dest, url="https://example.invalid/x.csv", timeout=5,
                  sha256=hashlib.sha256(payload).hexdigest())
    assert dest.read_bytes() == payload and seen["timeout"] == 5
    assert [p.name for p in dest.parent.iterdir()] == ["superstore.csv"]

    other = tmp_path / "bad.csv"
    with pytest.raises(ValueError, match="Checksum"):
        data.download(other, url="https://example.invalid/x.csv", sha256="0" * 64)
    assert list(tmp_path.glob("bad.csv*")) == []
