# Superstore sales dashboard: KPIs, forecast, anomalies and a discount what-if

[![CI](https://github.com/tharun1812/Superstore-Sales-Streamlit-Dashboard-Forecasting-Anomalies/actions/workflows/ci.yml/badge.svg)](https://github.com/tharun1812/Superstore-Sales-Streamlit-Dashboard-Forecasting-Anomalies/actions/workflows/ci.yml)

<!-- Generated from docs/README.template.md and reports/facts.json by `python -m dashboard report`. Edit the template, not this file. -->

A retail manager looking at the Sample Superstore orders wants more than bar charts: where is
profit being lost, what will sales look like over the next months, which months were
unusual, and how much is heavy discounting costing? This project is an interactive
Streamlit dashboard that answers those questions for any combination of date range, region,
segment and category. Next to the usual KPI cards and charts, it adds a Holt-Winters forecast
that is backtested against a seasonal-naive baseline, automatic anomaly detection on monthly
sales, and a "cap discounts at X%" what-if. All logic lives in a tested Python package; the
Streamlit file only lays out widgets.

## Key findings (full dataset, no filters)

All numbers below are produced by `python -m dashboard report` and stored in
[`reports/facts.json`](reports/facts.json).

- **Scale:** 9,994 order lines, 5,009 orders, 793 customers and
  1,862 products from 2015-01-03 to 2018-12-30. Total sales $2,297,201, profit
  $286,397, a margin of 12.5%.
- **Growth:** in 2018 sales changed by +20.5% and profit by +14.3%
  compared with the year before.
- **Forecast:** a Holt-Winters model (additive seasonality, chosen on a validation
  window) has a 12-month backtest MAPE of **24.9%**, against **24.5%**
  for the seasonal-naive baseline ("same month last year"). The model **does not beat** the
  baseline, so its forecast should not be trusted more than the naive one.
- **Losses:** 20.4% of all sales revenue comes from order lines sold at a loss.
- **Anomalies:** 1 month(s) have a residual beyond 3 robust z-scores after
  removing trend and seasonality.
- **Discounts:** capping discounts at 20% would raise profit from $286,397
  to $490,087 (+$203,690) under the optimistic assumption that demand does
  not change. 1,393 order lines are above that cap.

Generated insights (the same text the dashboard shows with every filter at its widest,
including the full date range):

- Tables is the weakest sub-category: it lost $17,725 on $206,966 of sales (margin -8.6%).
- 20.4% of sales revenue came from order lines sold at a loss (18.7% of all lines).
- The strongest month was November 2018 with $118,448 in sales.
- The 5,009 orders are worth $459 on average, with 2.0 lines per order.
- Lines discounted by more than 20% earned a margin of -37.3%, against 29.5% for undiscounted lines.
- West has the highest profit margin (14.9%) and Central the lowest (7.9%).

### Profit by discount level

| Discount | Lines | Sales | Profit | Margin |
|---|---:|---:|---:|---:|
| 0% | 4,798 | $1,087,908 | $320,988 | 29.5% |
| 1-10% | 94 | $54,369 | $9,029 | 16.6% |
| 11-20% | 3,709 | $792,153 | $91,756 | 11.6% |
| 21-30% | 227 | $103,227 | -$10,369 | -10.0% |
| 31%+ | 1,166 | $259,543 | -$125,007 | -48.2% |

### Six-month forecast (95% prediction interval)

| Month | Forecast | Lower | Upper |
|---|---:|---:|---:|
| Jan 2019 | $46,318 | $0 | $98,806 |
| Feb 2019 | $27,515 | $0 | $80,776 |
| Mar 2019 | $64,698 | $10,666 | $118,730 |
| Apr 2019 | $45,515 | $0 | $100,316 |
| May 2019 | $56,113 | $544 | $111,681 |
| Jun 2019 | $60,251 | $3,917 | $116,585 |

### Flagged months

| Month | Sales | Expected | Robust z |
|---|---:|---:|---:|
| Feb 2015 | $4,520 | $14,452 | -6.1 |

## Screenshots

Overview (opens on the latest year): KPI cards with the change against the previous year,
generated insights and the monthly trend. Further down: profit by sub-category, sales by
region and state, top customers and products, and profit by discount level:

![Overview](docs/screenshots/overview.png)

Forecast tab: backtest against the seasonal-naive baseline and the 6-month forecast:

![Forecast](docs/screenshots/forecast.png)

Discount what-if: profit by discount level per category and the effect of a discount cap:

![Discount what-if](docs/screenshots/whatif.png)

Anomalies tab: sales against the STL expectation, flagged months marked with an X:

![Anomalies](docs/screenshots/anomalies.png)

## Data and its quirks

"Sample - Superstore" is a synthetic retail dataset published by Tableau. There is no stable
official download URL, so the code pins a GitHub mirror
([leonism/sample-superstore](https://github.com/leonism/sample-superstore)) and checks its
SHA-256 checksum, so a changed file fails loudly instead of silently changing the results.

- This copy is Tableau's later edition: orders run from **2015-01-03 to 2018-12-30**,
  not 2014-2017 as in older copies. It holds 9,994 order lines.
- The CSV has **10,800 rows**, but the last **806** are the workbook's
  `People` and `Returns` sheets pasted under the orders. The loader keeps only rows with a
  numeric `Row ID` and reports how many it dropped.
- The loader tries UTF-8 first (this copy decodes as `utf-8`). Many copies were
  saved by Excel as cp1252, so it falls back to cp1252 and finally latin-1, which accepts any
  byte. cp1252 comes before latin-1 because the product names contain curly quotes that
  latin-1 does not have.
- Dates are month/day/year strings (`11/8/2017`); they are parsed with an explicit format,
  so a day-first file is rejected instead of being misread.
- Postal codes are read as text. 438 New England codes had lost their leading
  zero (`1852` instead of `01852`) and are zero-padded. 11 lines
  (Burlington, Vermont) have no postal code and keep it missing.
- Column names, types and value ranges (discount between 0 and 1, positive sales and
  quantity, ship date not before order date, unique `Row ID`) are validated on load.

## Method

- **KPIs:** total sales, total profit, margin (profit / sales), number of distinct orders and
  the mean line discount. Changes are against the same calendar window one year earlier and
  are shown only when that window lies fully inside the data. Margin and discount changes are
  in percentage points.
- **Forecast:** monthly sales are modelled with statsmodels `ETSModel` (additive error,
  additive trend, additive or multiplicative yearly seasonality). The seasonality is chosen
  on a 6-month validation window that ends before the backtest begins (additive 22.2%, multiplicative 30.6%
  MAPE), so the backtest is not used for model selection. The backtest refits the model at
  each of the last 12 months and predicts one month ahead (rolling origin). The baseline
  predicts each month as the same month a year earlier. The final model is refitted on all
  months to forecast 6 months, with simulated 95% prediction intervals (fixed
  seed); negative lower bounds are clipped at $0.
- **Anomalies:** STL decomposition (period 12) of log monthly sales. Logs are used because
  the seasonal swing grows with the sales level. Residuals are scored with a robust z-score,
  0.6745 x (residual - median) / MAD, and months beyond 3 are flagged. Median and MAD are
  used so that the spike being detected cannot inflate the scale it is judged against. Two
  adjustments were needed for a 4-year series, and both were checked on synthetic data in
  the tests. First, the seasonal component is smoothed with degree-0 LOESS: with only four
  values per calendar month, a sloped fit absorbs the noise. Second, months are flagged one
  at a time, largest first. Each flagged month is replaced by its expected value before
  refitting, so one spike cannot raise its calendar month's seasonal estimate and make the
  same month in other years look abnormally low. statsmodels' built-in `robust=True` option
  was tried and rejected: on this short series it flagged most months of pure-noise test
  series.
- **Discount what-if:** discounts are binned as 0%, 1-10%, 11-20%, 21-30% and 31%+. A cap
  at X% keeps every line's sales and re-prices the profit of lines above the cap at the
  margin earned by lines at or below the cap in the same category (or the overall margin if
  a category has no such lines). This assumes demand does not change, so it is an
  **optimistic upper estimate**.
- **Insights:** 4-6 sentences built from the filtered data (weakest sub-category, share of
  sales sold at a loss, strongest month, average order value, heavy-discount vs full-price
  margin, region margins, the most profitable category; the first six that apply). No
  sentence contains a hard-coded number.
- Forecast and anomaly detection use the full history of the selected regions, segments and
  categories and ignore the date filter, because a seasonal model needs several years of
  months. Everything else follows all filters.

## How to run

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
python -m dashboard download        # fetches data/superstore.csv (checksum verified)
streamlit run app.py                # opens the dashboard at http://localhost:8501
```

If the data file is missing (for example on a fresh Streamlit Community Cloud deployment),
the app shows a button that runs the same checksum-verified download.

Rebuild `reports/facts.json` and this README from the data:

```bash
python -m dashboard report
```

Optional, to recreate the screenshots (uses an installed Chrome or Edge through Playwright):

```bash
pip install -e ".[screenshots]"
python scripts/screenshots.py
```

## Repository layout

```
app.py                     Streamlit layout and widgets only
.streamlit/config.toml     light theme, minimal toolbar
.github/workflows/ci.yml   pyflakes + pytest on Python 3.10 and 3.12
src/dashboard/
  data.py                  download (timeout, checksum, atomic write), load, validate, filter
  metrics.py               KPIs, year-on-year comparison, monthly and grouped totals
  forecast.py              ETS seasonality selection, rolling-origin backtest, forecast
  anomaly.py               STL decomposition and robust z-score flags
  whatif.py                discount bins and the discount-cap estimate
  insights.py              generated plain-English sentences and number formatting
  charts.py                Plotly figures
  report.py                facts.json and README rendering
  __main__.py              CLI: `download`, `report`
tests/                     pytest suite, helpers.py, fixtures/superstore_sample.csv (300 rows)
docs/                      README template and screenshots
reports/facts.json         every number quoted in this README
scripts/                   fixture and screenshot generation
pyproject.toml             package metadata, dependencies, `dev` extra, pytest config
requirements.txt           runtime dependencies (e.g. for Streamlit Community Cloud)
```

## Tests

```bash
python -m pyflakes src tests
python -m pytest -q
```

The tests never touch the network. They use a 300-line sample of the raw file (stratified
by month, built by `scripts/make_fixture.py`) or small frames built inside the test. They
cover the loader (encoding fallback, month-first dates, column and range validation, dropped
appended sheets, postal-code padding, atomic and checksum-verified download with a fake
HTTP response), the KPI maths on a hand-built frame, seasonality selection never picking a
model whose validation error could not be measured, the backtest returning a model and a
baseline MAPE, the anomaly detector flagging an injected spike but not normal noise, the
what-if (a cap at the maximum discount changes nothing; a hand-computed case), insights with
no unfilled placeholders, the README staying in sync with `facts.json`, and Streamlit
`AppTest` runs checking that the app starts without exceptions and that filters change the
KPI values. CI runs pyflakes and pytest on Python 3.10 and 3.12.

## Limitations

- The data is synthetic sample data. The patterns describe this demo dataset, not a real
  retailer.
- With only 48 months, the forecast is evaluated on 12 one-step-ahead predictions.
  That is a small sample: the gap between the model and the baseline (24.9% vs
  24.5%) has not been tested for significance, and multi-step accuracy is
  not measured.
- The prediction intervals come from the ETS error model and assume its errors are
  well-behaved. They have not been checked for coverage. They are also very wide: for
  3 of the 6 forecast months the lower bound would be below zero
  and is shown as $0.
- Monthly anomaly detection is coarse: a single bad week inside a normal month is not
  found, and with a 3-sigma rule only large deviations are flagged. Even on pure noise, a
  48-month series has roughly a 1-in-8 chance of containing one false flag. The detector
  was checked only on synthetic series; there are no labelled real anomalies to test it
  against.
- The discount what-if ignores price elasticity. Removing deep discounts would almost
  certainly lose some sales, so the real gain would be smaller than the estimate.
- Profit per line is taken as given; the dataset does not say how costs were allocated.
