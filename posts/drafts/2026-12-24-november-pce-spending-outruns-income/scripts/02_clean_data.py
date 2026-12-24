"""
02_clean_data.py
================
STEP 2 of the data pipeline.

Reads data/raw/fred_monthly.csv. Writes data/clean/monthly.csv with
levels, month changes, 12-month changes, and the income identity pieces
used later in the funding decomposition.

A month change is this month's level minus the previous month's level
for dollar series, and this month divided by the previous month minus
one for rates. A year change uses the same month a year earlier.

Missing months stay missing. Nothing is interpolated, and dropna is not
used to slide non-adjacent months together.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

POST_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = POST_DIR / "data" / "raw"
CLEAN_DIR = POST_DIR / "data" / "clean"

RATE_SERIES = {"saving_rate"}
INDEX_SERIES = {"pce_price", "core_pce_price"}


def month_change_level(series: pd.Series) -> pd.Series:
    previous = series.shift(1)
    change = series - previous
    return change.where(series.notna() & previous.notna())


def year_change_level(series: pd.Series) -> pd.Series:
    previous = series.shift(12)
    change = series - previous
    return change.where(series.notna() & previous.notna())


def month_change_pct(series: pd.Series) -> pd.Series:
    previous = series.shift(1)
    change = (series / previous - 1.0) * 100.0
    return change.where(series.notna() & previous.notna() & (previous != 0))


def year_change_pct(series: pd.Series) -> pd.Series:
    previous = series.shift(12)
    change = (series / previous - 1.0) * 100.0
    return change.where(series.notna() & previous.notna() & (previous != 0))


def require_continuous(frame: pd.DataFrame) -> None:
    start = pd.Timestamp("2023-01-01")
    end = pd.Timestamp("2026-11-01")
    expected = pd.date_range(start, end, freq="MS")
    missing_dates = [stamp for stamp in expected if stamp not in frame.index]
    if missing_dates:
        raise RuntimeError(f"FRED file is missing months: {missing_dates[:6]}")
    window = frame.loc[start:end]
    problems = []
    for name in window.columns:
        holes = window.index[window[name].isna()]
        if len(holes):
            problems.append(f"{name}: {sorted(stamp.strftime('%Y-%m') for stamp in holes)}")
    if problems:
        raise RuntimeError("A required series has an unexpected hole: " + "; ".join(problems))


def main() -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    levels = pd.read_csv(RAW_DIR / "fred_monthly.csv", index_col="date", parse_dates=True)
    levels = levels.sort_index()
    require_continuous(levels)

    columns = {name: levels[name] for name in levels.columns}
    for name in levels.columns:
        if name in RATE_SERIES:
            columns[f"{name}_mom"] = month_change_level(levels[name])
            columns[f"{name}_yoy"] = year_change_level(levels[name])
        else:
            columns[f"{name}_mom_dol"] = month_change_level(levels[name])
            columns[f"{name}_yoy_dol"] = year_change_level(levels[name])
            columns[f"{name}_mom"] = month_change_pct(levels[name])
            columns[f"{name}_yoy"] = year_change_pct(levels[name])

    monthly = pd.DataFrame(columns)
    monthly["supplements"] = monthly["compensation"] - monthly["wages"]
    monthly["other_transfers"] = monthly["transfers"] - monthly["gov_benefits"]
    monthly["asset_income"] = monthly["interest_income"] + monthly["dividends"]
    monthly.index.name = "date"
    monthly.to_csv(CLEAN_DIR / "monthly.csv")
    november = monthly.loc["2026-11-01"]
    required = [
        "pce_real",
        "pi_real_ex_transfers",
        "dpi_real",
        "saving_rate",
        "pce",
        "wages",
        "interest_income",
        "gov_benefits",
        "other_benefits",
        "saving",
    ]
    blank = [name for name in required if pd.isna(november[name])]
    if blank:
        raise RuntimeError(f"November 2026 level is blank for {blank}")
    print(f"Wrote {CLEAN_DIR / 'monthly.csv'} ({len(monthly)} months)")


if __name__ == "__main__":
    main()
