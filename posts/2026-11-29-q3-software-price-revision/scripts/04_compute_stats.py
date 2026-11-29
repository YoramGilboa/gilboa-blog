"""
04_compute_stats.py
===================
Write stats/summary_stats.json from the cleaned frames.

    python scripts/04_compute_stats.py

Every prose number in index.qmd is a key in that file. The average of real
GDP and real GDI is the figure printed in the BEA news release.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

POST_DIR = Path(__file__).resolve().parents[1]
CLEAN_DIR = POST_DIR / "data" / "clean"
RAW_DIR = POST_DIR / "data" / "raw"
STATS_DIR = POST_DIR / "stats"


def value_at(frame: pd.DataFrame, date: str, column: str) -> float:
    return float(frame.loc[pd.Timestamp(date), column])


def vintage_value(frame: pd.DataFrame, series: str, column: str) -> float | None:
    row = frame.loc[frame["series"] == series, column]
    if row.empty or pd.isna(row.iloc[0]):
        return None
    return float(row.iloc[0])


def main() -> None:
    quarterly = pd.read_csv(CLEAN_DIR / "gdp_quarterly.csv", index_col="date", parse_dates=True).sort_index()
    monthly = pd.read_csv(CLEAN_DIR / "income_monthly.csv", index_col="date", parse_dates=True).sort_index()
    vintage = pd.read_csv(CLEAN_DIR / "vintage_q3.csv")
    price = pd.read_csv(CLEAN_DIR / "software_price_saar.csv").set_index("vintage")
    sources = json.loads((RAW_DIR / "sources.json").read_text(encoding="utf-8"))

    q3 = "2026-07-01"
    q2 = "2026-04-01"
    q1 = "2026-01-01"
    q2_2025 = "2025-04-01"
    oct_2026 = "2026-10-01"
    sep_2026 = "2026-09-01"
    oct_2025 = "2025-10-01"

    nx = quarterly["nx_pp"].dropna()
    earlier = nx[nx.index < pd.Timestamp(q3)]
    more_negative = earlier[earlier <= value_at(quarterly, q3, "nx_pp")]
    if more_negative.empty:
        since = "the start of this file"
    else:
        stamp = more_negative.index.max()
        since = f"Q{stamp.quarter} {stamp.year}"

    gdp = value_at(quarterly, q3, "gdp_saar")
    gdp_advance = vintage_value(vintage, "gdp_saar", "advance")
    pdfp = value_at(quarterly, q3, "pdfp_saar")
    pdfp_advance = vintage_value(vintage, "pdfp_saar", "advance")
    software = value_at(quarterly, q3, "software_pp")
    software_advance = vintage_value(vintage, "software_pp", "advance")

    stats = {
        "gdp_saar": gdp,
        "gdp_saar_prior": value_at(quarterly, q2, "gdp_saar"),
        "gdp_saar_advance": gdp_advance,
        "gdp_revision_pp": gdp - gdp_advance,
        "pdfp_saar": pdfp,
        "pdfp_saar_prior": value_at(quarterly, q2, "pdfp_saar"),
        "pdfp_saar_advance": pdfp_advance,
        "pdfp_revision_pp": pdfp - pdfp_advance,
        "gdi_saar": value_at(quarterly, q3, "gdi_saar"),
        "gdi_saar_prior": value_at(quarterly, q2, "gdi_saar"),
        "gdp_gdi_average": sources["published_average_real_gdp_gdi"],
        "pce_saar": value_at(quarterly, q3, "pce_saar"),
        "pce_saar_prior": value_at(quarterly, q2, "pce_saar"),
        "pce_saar_advance": vintage_value(vintage, "pce_saar", "advance"),
        "pce_pp": value_at(quarterly, q3, "pce_pp"),
        "software_pp": software,
        "software_pp_prior": value_at(quarterly, q2, "software_pp"),
        "software_pp_q1": value_at(quarterly, q1, "software_pp"),
        "software_pp_2025q2": value_at(quarterly, q2_2025, "software_pp"),
        "software_pp_advance": software_advance,
        "software_revision_pp": software - software_advance,
        "ip_pp": value_at(quarterly, q3, "ip_pp"),
        "ip_pp_advance": vintage_value(vintage, "ip_pp", "advance"),
        "ip_revision_pp": value_at(quarterly, q3, "ip_pp") - vintage_value(vintage, "ip_pp", "advance"),
        "software_real_saar": value_at(quarterly, q3, "software_real_saar"),
        "software_real_saar_advance": vintage_value(vintage, "software_real_saar", "advance"),
        "software_price_saar": float(price.loc["second", "price_saar"]),
        "software_price_saar_advance": float(price.loc["advance", "price_saar"]),
        "nx_pp": value_at(quarterly, q3, "nx_pp"),
        "nx_pp_prior": value_at(quarterly, q2, "nx_pp"),
        "nx_pp_advance": vintage_value(vintage, "nx_pp", "advance"),
        "nx_since": since,
        "exports_pp": value_at(quarterly, q3, "exports_pp"),
        "imports_pp": value_at(quarterly, q3, "imports_pp"),
        "exports_saar": value_at(quarterly, q3, "exports_saar"),
        "imports_saar": value_at(quarterly, q3, "imports_saar"),
        "core_pce_price_saar": value_at(quarterly, q3, "core_pce_price_saar"),
        "income_mom": value_at(monthly, oct_2026, "income_mom"),
        "income_mom_prior": value_at(monthly, sep_2026, "income_mom"),
        "nominal_pce_mom": value_at(monthly, oct_2026, "nominal_pce_mom"),
        "nominal_pce_mom_prior": value_at(monthly, sep_2026, "nominal_pce_mom"),
        "real_pce_mom": value_at(monthly, oct_2026, "real_pce_mom"),
        "real_pce_mom_phrase": "decreased by less than 0.1",
        "dpi_mom": value_at(monthly, oct_2026, "dpi_mom"),
        "saving_rate": value_at(monthly, oct_2026, "saving"),
        "saving_rate_prior": value_at(monthly, sep_2026, "saving"),
        "saving_rate_july": value_at(monthly, "2026-07-01", "saving"),
        "pce_mom": value_at(monthly, oct_2026, "pce_price_mom"),
        "pce_mom_prior": value_at(monthly, sep_2026, "pce_price_mom"),
        "pce_mom_dropout": value_at(monthly, oct_2025, "pce_price_mom"),
        "pce_yoy": value_at(monthly, oct_2026, "pce_yoy"),
        "pce_yoy_prior": value_at(monthly, sep_2026, "pce_yoy"),
        "core_mom": value_at(monthly, oct_2026, "core_price_mom"),
        "core_mom_prior": value_at(monthly, sep_2026, "core_price_mom"),
        "core_mom_dropout": value_at(monthly, oct_2025, "core_price_mom"),
        "core_yoy": value_at(monthly, oct_2026, "core_yoy"),
        "core_yoy_prior": value_at(monthly, sep_2026, "core_yoy"),
        "latest_quarter": "Q3 2026",
        "prior_quarter": "Q2 2026",
        "q1_label": "Q1 2026",
        "q2_2025_label": "Q2 2025",
        "latest_month": "October 2026",
        "prior_month": "September 2026",
        "july_label": "July 2026",
        "dropout_month": "October 2025",
        "gdp_release_date": "November 25, 2026",
        "advance_release_date": "October 29, 2026",
        "minutes_release_date": "November 18, 2026",
        "next_release_date": "December 23, 2026",
        "fed_target": 2,
        "data_current_as_of": "November 25, 2026",
        "release_note": "Second estimate of Q3 2026 GDP and the October 2026 personal income and outlays release.",
    }
    STATS_DIR.mkdir(parents=True, exist_ok=True)
    (STATS_DIR / "summary_stats.json").write_text(
        json.dumps(stats, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({key: stats[key] for key in (
        "gdp_saar",
        "gdp_saar_advance",
        "gdp_revision_pp",
        "pdfp_saar",
        "pdfp_saar_advance",
        "pdfp_revision_pp",
        "software_pp",
        "software_pp_advance",
        "software_revision_pp",
        "ip_pp",
        "ip_pp_advance",
        "ip_revision_pp",
        "pce_pp",
        "software_price_saar",
        "software_price_saar_advance",
        "software_real_saar",
        "software_real_saar_advance",
        "nx_since",
        "pce_yoy",
        "core_yoy",
        "real_pce_mom",
        "income_mom",
        "dpi_mom",
    )}, indent=2))


if __name__ == "__main__":
    main()
