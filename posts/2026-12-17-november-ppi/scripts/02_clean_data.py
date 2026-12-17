"""
02_clean_data.py
================
STEP 2 of the data pipeline.

Reads data/raw/bls_indexes.csv. Writes data/clean/monthly.csv with a
month change and, for unadjusted indexes, a year rate.

A month change is this month's index divided by the previous month's
index, minus one. A year rate is this month divided by the same month a
year earlier, minus one. Year rates use the unadjusted index. Month
changes used as the published PPI print use the seasonally adjusted
index when BLS seasonally adjusts that series.

Missing months stay missing. Nothing is interpolated, and dropna is not
used to slide non-adjacent months together.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

POST_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = POST_DIR / "data" / "raw"
CLEAN_DIR = POST_DIR / "data" / "clean"

# Unadjusted series. Their year rates are the published 12-month changes.
NSA = [
    "headline_nsa",
    "core_nsa",
    "ex_food_energy_nsa",
    "gasoline_nsa",
    "margin_nsa",
    "airline_nsa",
    "broker_nsa",
    "portfolio_nsa",
    "assemblies_nsa",
    "components_nsa",
    "pump_nsa",
]


def month_change(series: pd.Series) -> pd.Series:
    previous = series.shift(1)
    change = (series / previous - 1.0) * 100.0
    return change.where(series.notna() & previous.notna())


def year_change(series: pd.Series) -> pd.Series:
    previous = series.shift(12)
    change = (series / previous - 1.0) * 100.0
    return change.where(series.notna() & previous.notna())


def require_continuous(frame: pd.DataFrame) -> None:
    """Fail if the calendar skips a month. A hole must not become a neighbor.

    Core goods CPI has no October 2025 index. That month was not published.
    The November 2026 month change uses October 2026, which was published,
    so the hole stays in the file and is not filled.
    """
    start = pd.Timestamp("2024-01-01")
    end = pd.Timestamp("2026-11-01")
    expected = pd.date_range(start, end, freq="MS")
    missing_dates = [stamp for stamp in expected if stamp not in frame.index]
    if missing_dates:
        raise RuntimeError(f"Index file is missing months: {missing_dates[:6]}")
    window = frame.loc[start:end]
    allowed = {
        "cpi_core_goods_sa": {pd.Timestamp("2025-10-01")},
    }
    problems = []
    for name in window.columns:
        holes = set(window.index[window[name].isna()])
        leftover = holes - allowed.get(name, set())
        if leftover:
            problems.append(f"{name}: {sorted(stamp.strftime('%Y-%m') for stamp in leftover)}")
    if problems:
        raise RuntimeError("A required series has an unexpected hole: " + "; ".join(problems))


def main() -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    indexes = pd.read_csv(RAW_DIR / "bls_indexes.csv", index_col="date", parse_dates=True)
    indexes = indexes.sort_index()
    require_continuous(indexes)

    columns = {}
    for name in indexes.columns:
        columns[f"{name}_mom"] = month_change(indexes[name])
        if name in NSA:
            columns[f"{name}_yoy"] = year_change(indexes[name])
    monthly = pd.DataFrame(columns)
    monthly.index.name = "date"
    monthly.to_csv(CLEAN_DIR / "monthly.csv")
    november = monthly.loc["2026-11-01"]
    if november.isna().any():
        blank = [name for name in november.index if pd.isna(november[name])]
        raise RuntimeError(f"November 2026 change is blank for {blank}")
    print(f"Wrote {CLEAN_DIR / 'monthly.csv'} ({len(monthly)} months)")


if __name__ == "__main__":
    main()
