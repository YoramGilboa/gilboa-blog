"""
02_clean_data.py
================
STEP 2 of the data pipeline.

Reads the locked snapshots in data/raw/ and writes chart-ready files
under data/clean/. A FRED NaN stays a NaN. The daily file keeps the
calendar so a holiday hole in the 2-year yield stays a hole.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

POST_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = POST_DIR / "data" / "raw"
CLEAN_DIR = POST_DIR / "data" / "clean"


def year_rate(series: pd.Series) -> pd.Series:
    return (series / series.shift(12) - 1.0) * 100.0


def month_rate(series: pd.Series) -> pd.Series:
    return (series / series.shift(1) - 1.0) * 100.0


def main() -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)

    daily = pd.read_csv(RAW_DIR / "fred_daily.csv", index_col="date", parse_dates=True).sort_index()
    daily["fed_midpoint"] = (daily["fed_target_upper"] + daily["fed_target_lower"]) / 2.0
    daily["dgs2_minus_midpoint"] = daily["dgs2"] - daily["fed_midpoint"]
    daily.to_csv(CLEAN_DIR / "rates_daily.csv")

    monthly = pd.read_csv(RAW_DIR / "fred_monthly.csv", index_col="date", parse_dates=True).sort_index()
    monthly["pce_yoy"] = year_rate(monthly["pce_price"])
    monthly["core_pce_yoy"] = year_rate(monthly["core_pce_price"])
    monthly["pce_mom"] = month_rate(monthly["pce_price"])
    monthly["core_pce_mom"] = month_rate(monthly["core_pce_price"])
    monthly.to_csv(CLEAN_DIR / "pce_monthly.csv")

    sep_median = pd.read_csv(RAW_DIR / "fred_sep_median.csv", index_col=0, parse_dates=True).sort_index()
    sep_median.index.name = "date"
    sep_median.to_csv(CLEAN_DIR / "sep_median.csv")

    sep_longer = pd.read_csv(RAW_DIR / "fred_sep_longer_run.csv", index_col=0, parse_dates=True).sort_index()
    sep_longer.index.name = "date"
    sep_longer.to_csv(CLEAN_DIR / "sep_longer_run.csv")

    print("Wrote cleaned files to", CLEAN_DIR)
    print("daily last", daily.index[-1].date(), "dgs2 last", daily["dgs2"].dropna().index[-1].date())
    print("monthly last", monthly.index[-1].date())


if __name__ == "__main__":
    main()
