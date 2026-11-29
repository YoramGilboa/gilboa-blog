"""
02_clean_data.py
================
Build the chart frames from data/raw/.

    python scripts/02_clean_data.py

Quarterly percent changes and contributions are already in published units.
Monthly percent changes are the change from the prior month in the level.
Year rates for prices are the change from the same month a year earlier.
The software price annual rate is calculated from the published price index.
BEA does not print that rate as a news-release headline.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

POST_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = POST_DIR / "data" / "raw"
CLEAN_DIR = POST_DIR / "data" / "clean"


def annualized_quarter(latest: float, previous: float) -> float:
    return ((latest / previous) ** 4 - 1.0) * 100.0


def assert_q3_agreement(quarterly: pd.DataFrame, vintage: pd.DataFrame, prices: pd.DataFrame) -> None:
    """The second-estimate comparison and the quarterly snapshot must describe the same Q3."""
    q3 = pd.Timestamp("2026-07-01")
    if q3 not in quarterly.index:
        raise RuntimeError(f"Quarterly snapshot has no {q3.date()} row.")
    for _, item in vintage.iterrows():
        name = str(item["series"])
        if name not in quarterly.columns:
            raise RuntimeError(f"Quarterly snapshot is missing {name}.")
        second = item["second"]
        if pd.isna(second):
            raise RuntimeError(f"Second-estimate comparison is missing Q3 {name}.")
        locked = quarterly.loc[q3, name]
        if pd.isna(locked) or abs(float(locked) - float(second)) > 1e-9:
            raise RuntimeError(
                f"Q3 {name} disagrees. Quarterly snapshot {locked}, "
                f"second-estimate comparison {second}."
            )
    gdi_advance = vintage.loc[vintage["series"] == "gdi_saar", "advance"]
    if gdi_advance.empty or pd.notna(gdi_advance.iloc[0]):
        raise RuntimeError("The advance vintage should have no third-quarter GDI observation.")
    second_price = prices[
        (prices["vintage"] == "2026-11-25") & (prices["series"] == "software_price")
    ].set_index("date")
    if q3 not in second_price.index:
        raise RuntimeError("Software price path has no second-estimate Q3 index.")
    path_value = float(second_price.loc[q3, "value"])
    quarterly_value = float(quarterly.loc[q3, "software_price"])
    if abs(path_value - quarterly_value) > 1e-9:
        raise RuntimeError(
            f"Q3 software price index disagrees. Quarterly snapshot {quarterly_value}, "
            f"price path {path_value}."
        )


def main() -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    quarterly = pd.read_csv(RAW_DIR / "fred_quarterly.csv", index_col="date", parse_dates=True).sort_index()
    monthly = pd.read_csv(RAW_DIR / "fred_monthly.csv", index_col="date", parse_dates=True).sort_index()
    vintage = pd.read_csv(RAW_DIR / "vintage_q3.csv")
    prices = pd.read_csv(RAW_DIR / "software_price_vintage.csv", parse_dates=["date"])
    assert_q3_agreement(quarterly, vintage, prices)

    quarterly.to_csv(CLEAN_DIR / "gdp_quarterly.csv")

    levels = ["income", "nominal_pce", "real_pce", "dpi", "pce_price", "core_price"]
    mom = monthly[levels].pct_change() * 100.0
    mom.columns = [f"{name}_mom" for name in levels]
    yoy = monthly[["pce_price", "core_price"]].pct_change(12) * 100.0
    yoy.columns = ["pce_yoy", "core_yoy"]
    month_out = pd.concat([monthly[["saving"]], mom, yoy], axis=1)
    month_out.to_csv(CLEAN_DIR / "income_monthly.csv")

    bars = vintage[vintage["series"].isin(["gdp_saar", "pdfp_saar"])].copy()
    order = {"gdp_saar": "Real GDP", "pdfp_saar": "Private domestic final sales"}
    bars["measure"] = bars["series"].map(order)
    bars = bars.set_index("series").loc[["gdp_saar", "pdfp_saar"]].reset_index()
    bars[["measure", "advance", "second"]].to_csv(CLEAN_DIR / "vintage_bars.csv", index=False)
    vintage.to_csv(CLEAN_DIR / "vintage_q3.csv", index=False)

    price_rows = []
    for vintage_date, label in (("2026-10-29", "advance"), ("2026-11-25", "second")):
        chunk = prices[(prices["vintage"] == vintage_date) & (prices["series"] == "software_price")]
        chunk = chunk.set_index("date").sort_index()
        q2 = float(chunk.loc[pd.Timestamp("2026-04-01"), "value"])
        q3 = float(chunk.loc[pd.Timestamp("2026-07-01"), "value"])
        price_rows.append(
            {
                "vintage": label,
                "q2_price": q2,
                "q3_price": q3,
                "price_saar": annualized_quarter(q3, q2),
            }
        )
    pd.DataFrame(price_rows).to_csv(CLEAN_DIR / "software_price_saar.csv", index=False)
    print(f"Wrote clean files under {CLEAN_DIR}")


if __name__ == "__main__":
    main()
