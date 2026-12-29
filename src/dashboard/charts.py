"""Plotly figure builders. Colours follow one validated palette: series by fixed slot,
profit polarity as blue (gain) versus red (loss), anomalies in the reserved 'critical' red
with an X marker so colour never carries the meaning alone."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from dashboard.forecast import ForecastResult
from dashboard.insights import money
from dashboard.whatif import CapResult

BLUE, ORANGE, RED, CRITICAL = "#257de0", "#f47230", "#ec4647", "#dc3c3d"
INTERVAL_FILL = "rgba(244, 114, 48, 0.18)"
INK, INK_2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
MONEY_HOVER = "%{y:$,.0f}"


def _style(fig: go.Figure, title: str, height: int = 380, money_axis: str = "y") -> go.Figure:
    fig.update_layout(
        title={"text": title, "font": {"size": 15, "color": INK}},
        template="plotly_white", height=height, margin={"l": 10, "r": 10, "t": 50, "b": 10},
        font={"color": INK_2}, legend={"orientation": "h", "y": -0.15},
        hoverlabel={"bgcolor": "white"},
    )
    fig.update_xaxes(gridcolor=GRID, linecolor=AXIS)
    fig.update_yaxes(gridcolor=GRID, linecolor=AXIS, zerolinecolor=AXIS)
    # d3's "$" format puts the minus sign first (-$1,000), matching the text elsewhere.
    if money_axis == "y":
        fig.update_yaxes(tickformat="$,.0f")
    elif money_axis == "x":
        fig.update_xaxes(tickformat="$,.0f")
    return fig


def trend(monthly: pd.DataFrame, anomalies: pd.DataFrame | None = None) -> go.Figure:
    """Monthly sales and profit on one dollar axis, with flagged anomaly months marked."""
    fig = go.Figure()
    fig.add_scatter(x=monthly.index, y=monthly["sales"], name="Sales", mode="lines",
                    line={"color": BLUE, "width": 2}, hovertemplate=MONEY_HOVER)
    fig.add_scatter(x=monthly.index, y=monthly["profit"], name="Profit", mode="lines",
                    line={"color": ORANGE, "width": 2}, hovertemplate=MONEY_HOVER)
    if anomalies is not None:
        flagged = anomalies[anomalies["flagged"]].reindex(monthly.index).dropna(subset=["sales"])
        if not flagged.empty:
            fig.add_scatter(x=flagged.index, y=monthly.loc[flagged.index, "sales"],
                            name="Anomaly (sales)", mode="markers",
                            marker={"symbol": "x", "size": 12, "color": CRITICAL,
                                    "line": {"width": 2, "color": "white"}},
                            hovertemplate="Anomaly: %{y:$,.0f}<extra></extra>")
    fig.update_layout(hovermode="x unified")
    return _style(fig, "Monthly sales and profit")


def signed_bars(table: pd.DataFrame, label: str, value: str, title: str) -> go.Figure:
    """Horizontal bars where losses are red, so negatives stand out without reading numbers."""
    colors = [RED if v < 0 else BLUE for v in table[value]]
    fig = go.Figure(go.Bar(x=table[value], y=table[label], orientation="h",
                           marker={"color": colors, "cornerradius": 4},
                           text=[money(v) for v in table[value]], textposition="outside",
                           cliponaxis=False, hovertemplate="%{y}: %{x:$,.0f}<extra></extra>"))
    fig = _style(fig, title, height=max(320, 26 * len(table) + 90), money_axis="x")
    fig.update_yaxes(categoryorder="array", categoryarray=list(table[label]))
    # Leave room beyond the longest bar on each side so the outside value labels fit.
    low, high = min(table[value].min(), 0), max(table[value].max(), 0)
    pad = 0.25 * (high - low or 1)
    fig.update_xaxes(range=[low - pad if low < 0 else 0, high + pad])
    return fig


def _shorten(text: str, limit: int = 32) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def ranked_bars(table: pd.DataFrame, label: str, title: str, value: str = "sales") -> go.Figure:
    """Largest-first horizontal bars for rankings; long names are shortened on the axis and
    shown in full on hover, so product names do not squeeze the bars."""
    table = table.sort_values(value)
    fig = go.Figure(go.Bar(x=table[value], y=[_shorten(str(v)) for v in table[label]],
                           orientation="h", marker={"color": BLUE, "cornerradius": 4},
                           customdata=table[[label, "profit"]],
                           hovertemplate=("%{customdata[0]}<br>Sales %{x:$,.0f}"
                                          "<br>Profit %{customdata[1]:$,.0f}<extra></extra>")))
    fig = _style(fig, title, height=max(320, 26 * len(table) + 90), money_axis="x")
    fig.update_yaxes(tickfont={"size": 11})
    return fig


def discount_bins(table: pd.DataFrame, title: str) -> go.Figure:
    """Profit per discount bin (red = loss); one panel per category if the table has one."""
    if "Category" not in table:
        table = table.assign(Category="All categories")
    categories = list(dict.fromkeys(table["Category"]))
    width = 1 / len(categories)
    fig = go.Figure()
    for i, category in enumerate(categories):
        part = table[table["Category"] == category]
        axis = "x" if i == 0 else f"x{i + 1}"
        fig.add_bar(x=part["discount_bin"].astype(str), y=part["profit"], xaxis=axis,
                    marker={"color": [RED if v < 0 else BLUE for v in part["profit"]],
                            "cornerradius": 4},
                    customdata=part[["lines", "margin"]], showlegend=False,
                    hovertemplate=(category + " · discount %{x}<br>Profit %{y:$,.0f}"
                                   "<br>Margin %{customdata[1]:.1%}"
                                   "<br>%{customdata[0]} lines<extra></extra>"))
        fig.update_layout(**{"xaxis" if i == 0 else f"xaxis{i + 1}": {
            "domain": [i * width + 0.02, (i + 1) * width - 0.02], "anchor": "y",
            "title": {"text": category if len(categories) > 1 else "Discount"}}})
    return _style(fig, title, height=380)


def forecast_chart(history: pd.Series, result: ForecastResult) -> go.Figure:
    """Actuals, the backtest's one-step forecasts and the future forecast with its interval."""
    fc = result.forecast
    fig = go.Figure()
    fig.add_scatter(x=list(fc.index) + list(fc.index[::-1]),
                    y=list(fc["upper"]) + list(fc["lower"][::-1]), fill="toself",
                    fillcolor=INTERVAL_FILL, line={"width": 0}, mode="lines", hoverinfo="skip",
                    name=f"{result.interval_level:.0%} prediction interval")
    fig.add_scatter(x=history.index, y=history, name="Actual sales", mode="lines",
                    line={"color": BLUE, "width": 2}, hovertemplate=MONEY_HOVER)
    fig.add_scatter(x=result.backtest.index, y=result.backtest["ets"],
                    name="Backtest (1-month-ahead)", mode="lines+markers",
                    line={"color": ORANGE, "width": 2, "dash": "dot"}, marker={"size": 8},
                    hovertemplate=MONEY_HOVER)
    fig.add_scatter(x=fc.index, y=fc["mean"], name="Forecast", mode="lines+markers",
                    line={"color": ORANGE, "width": 2, "dash": "dash"}, marker={"size": 8},
                    hovertemplate=MONEY_HOVER)
    fig.update_layout(hovermode="x unified")
    return _style(fig, "Monthly sales: backtest and 6-month forecast", height=420)


def anomaly_chart(frame: pd.DataFrame) -> go.Figure:
    """Sales against the STL expectation (trend + seasonality), flagged months marked."""
    fig = go.Figure()
    fig.add_scatter(x=frame.index, y=frame["sales"], name="Sales", mode="lines",
                    line={"color": BLUE, "width": 2}, hovertemplate=MONEY_HOVER)
    fig.add_scatter(x=frame.index, y=frame["expected"], name="Expected (trend + season)",
                    mode="lines", line={"color": INK_2, "width": 2, "dash": "dot"},
                    hovertemplate=MONEY_HOVER)
    flagged = frame[frame["flagged"]]
    fig.add_scatter(x=flagged.index, y=flagged["sales"], name="Flagged anomaly", mode="markers",
                    marker={"symbol": "x", "size": 12, "color": CRITICAL,
                            "line": {"width": 2, "color": "white"}},
                    hovertemplate="Anomaly: %{y:$,.0f}<extra></extra>")
    fig.update_layout(hovermode="x unified")
    return _style(fig, "Monthly sales vs STL expectation", height=400)


def whatif_chart(result: CapResult) -> go.Figure:
    """Current versus estimated profit per category under the discount cap."""
    table = result.by_category
    fig = go.Figure()
    fig.add_bar(x=table["Category"], y=table["current_profit"], name="Current profit",
                marker={"color": BLUE, "cornerradius": 4}, hovertemplate=MONEY_HOVER)
    fig.add_bar(x=table["Category"], y=table["estimated_profit"],
                name=f"Estimated with {result.cap:.0%} cap",
                marker={"color": ORANGE, "cornerradius": 4}, hovertemplate=MONEY_HOVER)
    fig.update_layout(barmode="group", bargap=0.3, bargroupgap=0.05)
    return _style(fig, "Profit by category: current vs discount cap (optimistic)")
