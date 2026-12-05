"""
02_clean_data.py
================
STEP 2 of the data pipeline. Reads data/raw/ (not data/raw/refresh/) and
writes chart-ready files to data/clean/.

Definitions
-----------
- Employment change, thousands: this month's level minus last month's level.
- Year-over-year percent: (this month / same month a year earlier - 1) * 100.
- Unemployed (household survey) = civilian labor force - household employment.
- GDI shares: each NIPA table 1.10 component divided by GDI (A261RC) * 100.
  Workers = compensation of employees, paid (A4002C).
  Taxes less subsidies = W056RC - A107RC.
  Other = business current transfer payments (B029RC) + current surplus of
  government enterprises (A108RC). The components add to 100 percent.
  The full split starts in 1959Q1, when A108RC begins. The workers' share
  runs from 1947Q1.

A blank month stays blank. October 2025 is missing in the household survey
(CLF16OV, CE16OV, UNRATE and related series), so changes across that month
are blank, not interpolated. PCE indexes end in October 2026.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

POST_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = POST_DIR / "data" / "raw"
CLEAN_DIR = POST_DIR / "data" / "clean"

SHARE_PARTS = {
    "workers": ["A4002C"],
    "depreciation": ["A262RC"],
    "corporate_profits": ["A445RC"],
    "proprietors": ["A041RC"],
    "rental": ["A048RC"],
    "net_interest": ["W272RC"],
    "taxes_less_subsidies": ["W056RC", "-A107RC"],
    "other": ["B029RC", "A108RC"],
}


def main() -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    m = pd.read_csv(RAW_DIR / "fred_monthly.csv", index_col=0, parse_dates=True)
    m["unemployed"] = m["labor_force"] - m["employed"]

    out = pd.DataFrame(index=m.index)
    for col in ["payems", "payems_prior", "labor_force", "employed", "unemployed",
                "pte_economic", "manufacturing", "financial", "semis"]:
        out[f"{col}_chg"] = m[col].diff()
    out["payems_3mo_avg"] = out["payems_chg"].rolling(3).mean()
    for col in ["ahe", "pce", "core_pce"]:
        out[f"{col}_yoy"] = (m[col] / m[col].shift(12) - 1) * 100
    out["ahe_mom"] = (m["ahe"] / m["ahe"].shift(1) - 1) * 100
    out["manufacturing_vs_dec2025"] = m["manufacturing"] - m.loc["2025-12-01", "manufacturing"]
    out["financial_vs_may2025"] = m["financial"] - m.loc["2025-05-01", "financial"]
    out["manufacturing_vs_jan2025"] = m["manufacturing"] - m.loc["2025-01-01", "manufacturing"]
    out["financial_vs_jan2025"] = m["financial"] - m.loc["2025-01-01", "financial"]
    out["semis_vs_jan2025"] = m["semis"] - m.loc["2025-01-01", "semis"]
    out = pd.concat([m, out], axis=1)
    out.index.name = "date"
    out.to_csv(CLEAN_DIR / "monthly.csv", float_format="%.6f")

    q = pd.read_csv(RAW_DIR / "nipa_t11000_q.csv", index_col=0)
    shares = pd.DataFrame(index=q.index)
    for name, parts in SHARE_PARTS.items():
        total = 0.0
        for part in parts:
            sign = -1.0 if part.startswith("-") else 1.0
            total = total + sign * q[part.lstrip("-")]
        shares[name] = total / q["A261RC"] * 100
    # Before 1959Q1 BEA does not publish the current surplus of government
    # enterprises (A108RC) separately, so the full split starts in 1959Q1.
    # The workers' share (A4002C / A261RC) is complete from 1947Q1.
    full = q["A108RC"].notna()
    for name in SHARE_PARTS:
        if name != "workers":
            shares.loc[~full, name] = float("nan")
    shares["check_sum"] = shares[list(SHARE_PARTS)].sum(axis=1, min_count=len(SHARE_PARTS))
    bad = full & ((shares["check_sum"] - 100).abs() > 0.05)
    if bad.any():
        raise RuntimeError(f"GDI shares do not add to 100 in {list(shares.index[bad])}")
    shares["gdi_billions"] = q["A261RC"] / 1000
    shares["comp_billions"] = q["A4002C"] / 1000
    shares["profits_billions"] = q["A445RC"] / 1000
    shares.index.name = "quarter"
    shares.to_csv(CLEAN_DIR / "gdi_shares_quarterly.csv", float_format="%.6f")
    print("Wrote", CLEAN_DIR / "monthly.csv")
    print("Wrote", CLEAN_DIR / "gdi_shares_quarterly.csv")


if __name__ == "__main__":
    main()
