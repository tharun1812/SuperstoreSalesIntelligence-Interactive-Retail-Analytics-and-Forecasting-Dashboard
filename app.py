"""Streamlit entry point: layout and widgets only; every calculation lives in src/dashboard."""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import streamlit as st

from dashboard import anomaly, charts, data, forecast, insights, metrics, whatif

DATA_PATH = Path(os.environ.get("SUPERSTORE_DATA", data.DEFAULT_PATH))

st.set_page_config(page_title="Superstore sales dashboard", layout="wide")


@st.cache_data(show_spinner="Loading orders...")
def load_orders(path: str) -> pd.DataFrame:
    return data.load(Path(path)).orders


@st.cache_data(show_spinner="Backtesting the forecast...")
def cached_forecast(sales: pd.Series) -> forecast.ForecastResult:
    return forecast.run_forecast(sales)


@st.cache_data
def cached_anomalies(sales: pd.Series) -> pd.DataFrame:
    return anomaly.detect(sales)


def dollars(*columns: str) -> dict:
    """Column formats so money columns read as $1,234 instead of bare numbers."""
    return {c: st.column_config.NumberColumn(format="dollar") for c in columns}


def delta(comparison: metrics.KpiComparison, name: str) -> str | None:
    change = comparison.change(name)
    if change is None:
        return None
    if name in ("margin", "avg_discount"):
        return f"{change * 100:+.1f} pp vs last year"
    return f"{change * 100:+.1f}% vs last year"


if not DATA_PATH.exists():
    # A fresh clone or a cloud deployment has no data yet (data/ is git-ignored).
    st.error(f"Data file {DATA_PATH} not found. Run `python -m dashboard download` first, "
             "or use the button below.")
    if st.button("Download the dataset now"):
        with st.spinner("Downloading..."):
            data.download(DATA_PATH)
        st.rerun()
    st.stop()

orders = load_orders(str(DATA_PATH))
first, last = orders["Order Date"].min().date(), orders["Order Date"].max().date()

with st.sidebar:
    st.header("Filters")
    # Default to the latest calendar year so the KPI cards open with a year-on-year change.
    latest_year = max(first, last.replace(month=1, day=1))
    picked = st.date_input("Order date range", value=(latest_year, last), min_value=first,
                           max_value=last)
    # While the user is mid-way through picking a range only the start date exists.
    start = picked[0] if isinstance(picked, tuple) and picked else first
    end = picked[1] if isinstance(picked, tuple) and len(picked) == 2 else last
    options = {col: sorted(orders[col].unique()) for col in ("Region", "Segment", "Category")}
    regions = st.multiselect("Region", options["Region"], default=options["Region"])
    segments = st.multiselect("Segment", options["Segment"], default=options["Segment"])
    categories = st.multiselect("Category", options["Category"], default=options["Category"])
    st.caption(f"Data: {len(orders):,} order lines, {first:%b %Y} to {last:%b %Y}.")

# Forecast and anomaly detection need the full history, so they ignore the date range.
by_dimension = data.filter_orders(orders, regions=regions, segments=segments,
                                  categories=categories)
filtered = data.filter_orders(by_dimension, start=start, end=end)

st.title("Superstore sales dashboard")
if filtered.empty:
    st.warning("No orders match the current filters.")
    st.stop()

comparison = metrics.compare_to_last_year(by_dimension, pd.Timestamp(start), pd.Timestamp(end),
                                          orders["Order Date"].min())
kpi = comparison.current
cards = st.columns(5)
cards[0].metric("Total sales", insights.money(kpi["sales"]), delta(comparison, "sales"))
cards[1].metric("Total profit", insights.money(kpi["profit"]), delta(comparison, "profit"))
cards[2].metric("Profit margin", insights.pct(kpi["margin"]), delta(comparison, "margin"))
cards[3].metric("Orders", f"{kpi['orders']:,.0f}", delta(comparison, "orders"))
cards[4].metric("Average discount", insights.pct(kpi["avg_discount"]),
                delta(comparison, "avg_discount"), delta_color="inverse")
if comparison.previous is None:
    st.caption("No year-on-year change: the same window a year earlier is before the data starts.")

full_sales = metrics.monthly(by_dimension, orders["Order Date"].min(),
                             orders["Order Date"].max())["sales"]
try:
    anomalies = cached_anomalies(full_sales)
except ValueError:
    anomalies = None

overview, fc_tab, anomaly_tab, whatif_tab, data_tab = st.tabs(
    ["Overview", "Forecast", "Anomalies", "Discount what-if", "Data"])

with overview:
    st.subheader("Insights")
    st.markdown("\n".join(f"- {s}" for s in insights.generate(filtered)))
    st.plotly_chart(charts.trend(metrics.monthly(filtered, start, end), anomalies),
                    width="stretch")
    left, right = st.columns(2)
    left.plotly_chart(charts.signed_bars(metrics.group_totals(filtered, "Sub-Category"),
                                         "Sub-Category", "profit", "Profit by sub-category"),
                      width="stretch")
    right.plotly_chart(charts.ranked_bars(metrics.top_n(filtered, "Region"), "Region",
                                          "Sales by region"), width="stretch")
    right.plotly_chart(charts.ranked_bars(metrics.top_n(filtered, "State", 15), "State",
                                          "Top 15 states by sales"), width="stretch")
    left, right = st.columns(2)
    left.plotly_chart(charts.ranked_bars(metrics.top_n(filtered, "Customer Name"),
                                         "Customer Name", "Top 10 customers by sales"),
                      width="stretch")
    right.plotly_chart(charts.ranked_bars(metrics.top_n(filtered, "Product Name"),
                                          "Product Name", "Top 10 products by sales"),
                       width="stretch")
    st.plotly_chart(charts.discount_bins(whatif.profit_by_discount_bin(filtered),
                                         "Profit by discount level"), width="stretch")

with fc_tab:
    st.caption("Uses every month for the selected regions, segments and categories "
               "(the date filter is ignored: a seasonal model needs several years).")
    try:
        result = cached_forecast(full_sales)
    except forecast.InsufficientHistory as exc:
        st.info(f"Forecast unavailable: {exc}.")
    else:
        cols = st.columns(3)
        cols[0].metric("Holt-Winters MAPE (12-month backtest)", f"{result.mape:.1f}%")
        cols[1].metric("Seasonal naive MAPE", f"{result.baseline_mape:.1f}%")
        cols[2].metric("Seasonality (chosen on validation)",
                       {"add": "additive", "mul": "multiplicative"}[result.seasonal])
        if result.beats_baseline:
            st.success("Holt-Winters beats the seasonal naive baseline on the backtest.")
        else:
            st.warning("Holt-Winters does **not** beat the seasonal naive baseline on the "
                       "backtest: treat the forecast as no better than 'same month last year'.")
        st.plotly_chart(charts.forecast_chart(full_sales, result), width="stretch")
        level = f"{result.interval_level:.0%}"
        table = result.forecast.round(0).rename(columns={
            "mean": "Forecast", "lower": f"Lower {level}", "upper": f"Upper {level}"})
        table.insert(0, "Month", table.index.strftime("%b %Y"))
        st.dataframe(table, hide_index=True, width="stretch",
                     column_config=dollars("Forecast", f"Lower {level}", f"Upper {level}"))
        st.caption("Backtest: refit at each of the last 12 months, predict one month ahead. "
                   "Lower interval bounds are clipped at $0.")

with anomaly_tab:
    if anomalies is None:
        st.info("Anomaly detection needs at least 24 months of data.")
    else:
        st.caption("STL (on log sales) removes trend and yearly seasonality; a month is "
                   f"flagged when its residual is more than {anomaly.THRESHOLD:.0f} robust "
                   "z-scores (median / MAD) from typical. Uses every month for the selected "
                   "regions, segments and categories.")
        st.plotly_chart(charts.anomaly_chart(anomalies), width="stretch")
        flagged = anomaly.flagged_table(anomalies)
        if flagged.empty:
            st.write("No months are flagged for the current selection.")
        else:
            st.dataframe(flagged, hide_index=True, width="stretch",
                         column_config=dollars("Sales", "Expected", "Difference"))

with whatif_tab:
    st.plotly_chart(charts.discount_bins(
        whatif.profit_by_discount_bin(filtered, by="Category"),
        "Profit by discount level and category"), width="stretch")
    sentence = insights.discount_bins_sentence(filtered)
    if sentence:
        st.write(sentence)
    cap_pct = st.slider("Cap discounts at (%)", 0, 80, 20, step=5)
    cap = whatif.cap_discounts(filtered, cap_pct / 100)
    cols = st.columns(3)
    cols[0].metric("Lines above the cap", f"{cap.lines_above_cap:,}")
    cols[1].metric("Current profit", insights.money(cap.current_profit))
    cols[2].metric("Estimated profit with cap", insights.money(cap.estimated_profit),
                   insights.money(cap.profit_change))
    st.warning("Optimistic estimate: lines above the cap keep their sales and are re-priced "
               "at the margin earned by lines at or below the cap in the same category. "
               "It assumes customers buy the same amount at the smaller discount, "
               "which is unlikely.")
    st.plotly_chart(charts.whatif_chart(cap), width="stretch")

with data_tab:
    st.download_button("Download filtered data (CSV)",
                       filtered.to_csv(index=False, date_format="%Y-%m-%d").encode("utf-8"),
                       file_name="superstore_filtered.csv", mime="text/csv")
    st.dataframe(filtered.head(500), hide_index=True, width="stretch", column_config={
        col: st.column_config.DateColumn(format="YYYY-MM-DD")
        for col in ("Order Date", "Ship Date")})
    st.caption(f"Showing the first {min(500, len(filtered)):,} of {len(filtered):,} rows.")
