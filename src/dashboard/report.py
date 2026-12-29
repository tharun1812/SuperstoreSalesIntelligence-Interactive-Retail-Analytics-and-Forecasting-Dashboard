"""Compute the headline facts on the full dataset and render the README from them.

The README is never edited by hand where numbers appear: docs/README.template.md holds
{{placeholders}}, and this module fills them from reports/facts.json.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

from dashboard import anomaly, data, forecast, insights, metrics, whatif

FACTS_PATH = Path("reports") / "facts.json"
TEMPLATE_PATH = Path("docs") / "README.template.md"
README_PATH = Path("README.md")
WHATIF_CAP = 0.20
_PLACEHOLDER = re.compile(r"\{\{\s*([a-z0-9_]+)\s*\}\}")


def compute_facts(result: data.LoadResult) -> dict:
    """All numbers the README quotes, as raw values plus preformatted strings."""
    orders = result.orders
    month = metrics.monthly(orders)
    first, last = orders["Order Date"].min(), orders["Order Date"].max()

    last_year = pd.Timestamp(year=last.year, month=1, day=1)
    yoy = metrics.compare_to_last_year(orders, last_year, last, first)
    fc = forecast.run_forecast(month["sales"])
    anomalies = anomaly.detect(month["sales"])
    flagged = anomaly.flagged_table(anomalies)
    bins = whatif.profit_by_discount_bin(orders)
    cap = whatif.cap_discounts(orders, WHATIF_CAP)
    kpi = metrics.kpis(orders)

    raw = {
        "rows_raw": result.raw_rows, "rows_orders": len(orders), "rows_dropped": result.dropped_rows,
        "encoding": result.encoding, "postal_padded": result.padded_postal_codes,
        "postal_missing": result.missing_postal_codes,
        "postal_missing_places": sorted(
            f"{city}, {state}" for city, state in orders.loc[
                orders["Postal Code"].isna(), ["City", "State"]].drop_duplicates().itertuples(
                    index=False)),
        "date_min": f"{first:%Y-%m-%d}", "date_max": f"{last:%Y-%m-%d}", "months": len(month),
        "orders": int(kpi["orders"]), "customers": int(orders["Customer ID"].nunique()),
        "products": int(orders["Product ID"].nunique()),
        "sales": kpi["sales"], "profit": kpi["profit"], "margin": kpi["margin"],
        "avg_discount": kpi["avg_discount"], "loss_share": metrics.loss_share(orders),
        "yoy_year": last.year, "yoy_sales": yoy.change("sales"), "yoy_profit": yoy.change("profit"),
        "fc_seasonal": fc.seasonal, "fc_validation_mape": fc.validation_mape,
        "fc_mape": fc.mape, "fc_baseline_mape": fc.baseline_mape,
        "fc_beats_baseline": fc.beats_baseline, "fc_interval_level": fc.interval_level,
        "fc_forecast": {f"{m:%Y-%m}": row for m, row in
                        fc.forecast.round(2).to_dict(orient="index").items()},
        "anomaly_count": int(anomalies["flagged"].sum()),
        "anomaly_months": flagged["Month"].tolist(),
        "discount_bins": bins.assign(discount_bin=bins["discount_bin"].astype(str))
                             .round(4).to_dict(orient="records"),
        "whatif_cap": WHATIF_CAP, "whatif_lines_above": cap.lines_above_cap,
        "whatif_current_profit": cap.current_profit,
        "whatif_estimated_profit": cap.estimated_profit,
        "whatif_change": cap.profit_change,
        "insights": insights.generate(orders),
    }
    return {"raw": _round(raw), "text": _text(raw, fc, flagged, bins, cap)}


def _round(value):
    """Round floats so facts.json is stable and readable across platforms."""
    if isinstance(value, float):
        return round(value, 6)
    if isinstance(value, dict):
        return {k: _round(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_round(v) for v in value]
    return value


def _text(raw: dict, fc: forecast.ForecastResult, flagged: pd.DataFrame, bins: pd.DataFrame,
          cap: whatif.CapResult) -> dict[str, str]:
    money, pct = insights.money, insights.pct
    verdict = ("beats" if fc.beats_baseline else "does not beat")
    seasonal_name = {"add": "additive", "mul": "multiplicative"}
    validation = ", ".join(f"{seasonal_name[k]} {v:.1f}%" for k, v in fc.validation_mape.items())
    fc_rows = "\n".join(f"| {m:%b %Y} | {money(r['mean'])} | {money(r['lower'])} | "
                        f"{money(r['upper'])} |" for m, r in fc.forecast.iterrows())
    bin_rows = "\n".join(f"| {r.discount_bin} | {r.lines:,} | {money(r.sales)} | "
                         f"{money(r.profit)} | {pct(r.margin)} |" for r in bins.itertuples())
    anomaly_rows = "\n".join(
        f"| {r['Month']} | {money(r['Sales'])} | {money(r['Expected'])} | {r['Robust z']:+.1f} |"
        for _, r in flagged.iterrows()) or "| none | | | |"
    return {
        "rows_raw": f"{raw['rows_raw']:,}", "rows_orders": f"{raw['rows_orders']:,}",
        "rows_dropped": f"{raw['rows_dropped']:,}", "encoding": raw["encoding"],
        "postal_padded": f"{raw['postal_padded']:,}", "postal_missing": str(raw["postal_missing"]),
        "postal_missing_places": "; ".join(raw["postal_missing_places"]) or "none",
        "date_min": raw["date_min"], "date_max": raw["date_max"], "months": str(raw["months"]),
        "orders": f"{raw['orders']:,.0f}", "customers": f"{raw['customers']:,}",
        "products": f"{raw['products']:,}",
        "sales": money(raw["sales"]), "profit": money(raw["profit"]), "margin": pct(raw["margin"]),
        "avg_discount": pct(raw["avg_discount"]), "loss_share": pct(raw["loss_share"]),
        "yoy_year": str(raw["yoy_year"]), "yoy_sales": f"{raw['yoy_sales'] * 100:+.1f}%",
        "yoy_profit": f"{raw['yoy_profit'] * 100:+.1f}%",
        "fc_seasonal": seasonal_name[fc.seasonal], "fc_validation": validation,
        "fc_mape": f"{fc.mape:.1f}%", "fc_baseline_mape": f"{fc.baseline_mape:.1f}%",
        "fc_verdict": verdict, "fc_interval": f"{fc.interval_level:.0%}",
        "fc_table": fc_rows, "discount_table": bin_rows,
        "fc_clipped": str(int((fc.forecast["lower"] == 0).sum())),
        "fc_horizon": str(len(fc.forecast)),
        "anomaly_count": str(raw["anomaly_count"]), "anomaly_table": anomaly_rows,
        "whatif_cap": f"{cap.cap:.0%}", "whatif_lines_above": f"{cap.lines_above_cap:,}",
        "whatif_current": money(cap.current_profit),
        "whatif_estimated": money(cap.estimated_profit),
        "whatif_change": ("+" if cap.profit_change > 0 else "") + money(cap.profit_change),
        "insights": "\n".join(f"- {s}" for s in raw["insights"]),
    }


def render(template: str, text: dict[str, str]) -> str:
    """Fill {{placeholders}}; an unknown placeholder is an error, never silently left in."""
    def substitute(match: re.Match) -> str:
        key = match.group(1)
        if key not in text:
            raise KeyError(f"README template uses unknown placeholder {key!r}")
        return text[key]
    return _PLACEHOLDER.sub(substitute, template)


def write(facts: dict, root: Path = Path(".")) -> None:
    """Write reports/facts.json and README.md under `root`."""
    (root / FACTS_PATH).parent.mkdir(parents=True, exist_ok=True)
    (root / FACTS_PATH).write_text(json.dumps(facts, indent=2) + "\n", encoding="utf-8")
    template = (root / TEMPLATE_PATH).read_text(encoding="utf-8")
    (root / README_PATH).write_text(render(template, facts["text"]), encoding="utf-8")
