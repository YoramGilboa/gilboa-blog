"""
04_compute_stats.py
===================
STEP 3 of the data pipeline. Computes every number the post prints and
writes stats/summary_stats.json.

Checks against the BLS news release text (data/raw/bls_empsit_nov2026.txt)
fail loudly if a FRED level difference disagrees with the published change.

Values that exist only in the news release text, not as a FRED series:
# MANUAL: people not in the labor force who want a job, -547,000 to 5.5 million
# https://www.bls.gov/news.release/empsit.nr0.htm
# MANUAL: FOMC meeting dates December 8-9, 2026, with a Summary of Economic Projections
# https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm

Reader-facing years follow .github/instructions/posts.instructions.md,
section Reader-facing years.
2026 prints as 26 only inside a month or a date (November 26, 12/9/26).
Other years, quarters and bare years stay four digits (May 2025, Q3 2026).
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pandas as pd

POST_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = POST_DIR / "data" / "raw"
CLEAN_DIR = POST_DIR / "data" / "clean"
STATS_DIR = POST_DIR / "stats"

RELEASE_DATE = date(2026, 12, 4)  # MANUAL: November 2026 Employment Situation release date
# https://www.bls.gov/news.release/empsit.nr0.htm
FOMC_START = date(2026, 12, 8)  # MANUAL, see module docstring
FOMC_END = date(2026, 12, 9)
WANT_JOB_CHANGE_K = -547  # MANUAL, BLS release text
WANT_JOB_LEVEL_M = 5.5  # MANUAL, BLS release text
DEC_2026_RELEASE = date(2027, 1, 8)  # MANUAL: December 2026 Employment Situation publication date
# https://www.bls.gov/news.release/empsit.nr0.htm
INFLATION_TARGET = 2  # MANUAL: FOMC longer-run inflation goal, percent, reaffirmed January 27, 2026
# https://www.federalreserve.gov/monetarypolicy/files/FOMC_LongerRunGoals.pdf

LATEST = pd.Timestamp("2026-11-01")
PRIOR = pd.Timestamp("2026-10-01")
SEPT = pd.Timestamp("2026-09-01")
PCE_LATEST = pd.Timestamp("2026-10-01")


def month_label(ts: pd.Timestamp) -> str:
    """Month and year for prose. 2026 prints as 26 inside a month label."""
    yr = "26" if ts.year == 2026 else str(ts.year)
    return f"{ts.strftime('%B')} {yr}"


def short_date(d: date) -> str:
    """US month/day/year; 2026 prints as 26, other years stay four digits."""
    yr = "26" if d.year == 2026 else str(d.year)
    return f"{d.month}/{d.day}/{yr}"


def r1(x: float) -> float:
    return round(float(x) + 0.0, 1)


def thousands_to_people(k: float) -> int:
    return int(round(float(k))) * 1000


def require(cond: bool, msg: str) -> None:
    if not cond:
        raise RuntimeError(msg)


def main() -> None:
    STATS_DIR.mkdir(parents=True, exist_ok=True)
    m = pd.read_csv(CLEAN_DIR / "monthly.csv", index_col=0, parse_dates=True)
    q = pd.read_csv(CLEAN_DIR / "gdi_shares_quarterly.csv", index_col=0)
    annual = pd.read_csv(RAW_DIR / "fred_annual.csv", index_col=0, parse_dates=True)
    daily = pd.read_csv(RAW_DIR / "fred_daily.csv", index_col=0, parse_dates=True)
    bls = (RAW_DIR / "bls_empsit_nov2026.txt").read_text(encoding="utf-8")
    bls_flat = " ".join(bls.split())

    s: dict = {}

    # ---- A. Payrolls -------------------------------------------------------
    pay = m["payems_chg"]
    prior = m["payems_prior_chg"]
    nov = pay.loc[LATEST]
    oct_new, oct_old = pay.loc[PRIOR], prior.loc[PRIOR]
    sep_new, sep_old = pay.loc[SEPT], prior.loc[SEPT]
    rev_total = (oct_new - oct_old) + (sep_new - sep_old)
    avg3 = m.loc[LATEST, "payems_3mo_avg"]
    avg3_prior = prior.loc["2026-08-01":"2026-10-01"].mean()
    avg12_prior = pay.loc["2025-11-01":"2026-10-01"].mean()
    require(round(nov) == -6 and "(-6,000)" in bls, "November payrolls disagree with BLS text")
    require(round(sep_new) == 3 and round(sep_old) == 60 and "+60,000 to +3,000" in bls, "September revision mismatch")
    require(round(oct_new) == 144 and round(oct_old) == 165 and "+165,000 to\n+144,000" in bls, "October revision mismatch")
    require(round(rev_total) == -78 and "78,000 lower" in bls, "combined revision mismatch")
    require(round(avg12_prior) == 67, "12-month average disagrees with BLS (67,000)")
    s.update({
        "payrolls_nov_k": int(round(nov)),
        "payrolls_nov_people": thousands_to_people(nov),
        "payrolls_oct_new_people": thousands_to_people(oct_new),
        "payrolls_oct_old_people": thousands_to_people(oct_old),
        "payrolls_sep_new_people": thousands_to_people(sep_new),
        "payrolls_sep_old_people": thousands_to_people(sep_old),
        "payrolls_revision_people": thousands_to_people(rev_total),
        "payrolls_3mo_avg_people": thousands_to_people(avg3),
        "payrolls_3mo_avg_prior_people": thousands_to_people(avg3_prior),
        "payrolls_12mo_avg_prior_people": thousands_to_people(avg12_prior),
        "payrolls_level_millions": r1(m.loc[LATEST, "payems"] / 1000),
    })

    # ---- C. Household survey ----------------------------------------------
    lf_chg = m.loc[LATEST, "labor_force_chg"]
    emp_chg = m.loc[LATEST, "employed_chg"]
    unemp_chg = m.loc[LATEST, "unemployed_chg"]
    unemp_oct = m.loc[PRIOR, "unemployed"]
    lf_oct = m.loc[PRIOR, "labor_force"]
    rate_oct_exact = unemp_oct / lf_oct * 100
    rate_nov_exact = m.loc[LATEST, "unemployed"] / m.loc[LATEST, "labor_force"] * 100
    # Counterfactual: labor force stays at its October level and household
    # employment rises as reported, so unemployment falls only by the jobs gain.
    rate_cf_exact = (lf_oct - m.loc[LATEST, "employed"]) / lf_oct * 100
    require(round(lf_chg) == -178, "labor force change is not -178,000")
    require(m.loc[LATEST, "unrate"] == 4.0 and m.loc[PRIOR, "unrate"] == 4.1, "UNRATE mismatch")
    s.update({
        "unrate_nov": float(m.loc[LATEST, "unrate"]),
        "unrate_oct": float(m.loc[PRIOR, "unrate"]),
        "labor_force_chg_people": thousands_to_people(lf_chg),
        "employed_chg_people": thousands_to_people(emp_chg),
        "unemployed_chg_people": thousands_to_people(unemp_chg),
        "unemployed_level_millions": r1(m.loc[LATEST, "unemployed"] / 1000),
        "unrate_oct_2dp": round(rate_oct_exact, 2),
        "unrate_nov_2dp": round(rate_nov_exact, 2),
        "unrate_counterfactual_2dp": round(rate_cf_exact, 2),
        "unrate_drop_2dp": round(rate_oct_exact - rate_nov_exact, 2),
        "unrate_drop_from_jobs_2dp": round(rate_oct_exact - rate_cf_exact, 2),
        "unrate_drop_from_exits_2dp": round(rate_cf_exact - rate_nov_exact, 2),
        "prime_lfpr_nov": float(m.loc[LATEST, "prime_lfpr"]),
        "prime_lfpr_oct": float(m.loc[PRIOR, "prime_lfpr"]),
        "prime_epop_nov": float(m.loc[LATEST, "prime_epop"]),
        "prime_epop_oct": float(m.loc[PRIOR, "prime_epop"]),
        "u6_nov": float(m.loc[LATEST, "u6rate"]),
        "u6_oct": float(m.loc[PRIOR, "u6rate"]),
        "pte_chg_people": thousands_to_people(m.loc[LATEST, "pte_economic_chg"]),
        "pte_level_millions": r1(m.loc[LATEST, "pte_economic"] / 1000),
        "want_job_chg_people": WANT_JOB_CHANGE_K * 1000,
        "want_job_level_millions": WANT_JOB_LEVEL_M,
    })

    # ---- D. Wages versus prices -------------------------------------------
    ahe_yoy = m["ahe_yoy"]
    gap = (m["ahe_yoy"] - m["pce_yoy"]).dropna()
    gap_core = (m["ahe_yoy"] - m["core_pce_yoy"]).dropna()
    # Current streak of months where earnings growth is below headline PCE
    # inflation by at least 0.05 point, so the gap is negative after rounding
    # to one decimal. April 2026 (gap -0.003) counts as even, not below.
    streak = []
    for ts in reversed(gap.index):
        if gap.loc[ts] <= -0.05:
            streak.append(ts)
        else:
            break
    streak_start = min(streak)
    before = gap.loc[: streak_start - pd.offsets.MonthBegin(1)]
    last_neg_before = before[before <= -0.05].index.max()
    require(round(ahe_yoy.loc[LATEST], 1) == 3.0 and "3.0 percent" in bls, "AHE year rate mismatch")
    require(
        "Employment in all major industries showed little or no change over the month." in bls_flat,
        "BLS industries sentence missing",
    )
    require("labor force participation rate changed little" in bls_flat, "BLS participation sentence missing")
    require(
        "will incorporate annual revisions in seasonally adjusted household survey data" in bls_flat,
        "BLS household revision sentence missing",
    )
    s.update({
        "ahe_level_nov": round(float(m.loc[LATEST, "ahe"]), 2),
        "ahe_mom_nov": r1(m.loc[LATEST, "ahe_mom"]),
        "ahe_yoy_nov": r1(ahe_yoy.loc[LATEST]),
        "ahe_yoy_oct": r1(ahe_yoy.loc[PCE_LATEST]),
        "pce_yoy_oct": r1(m.loc[PCE_LATEST, "pce_yoy"]),
        "core_pce_yoy_oct": r1(m.loc[PCE_LATEST, "core_pce_yoy"]),
        "ahe_minus_pce_oct": r1(gap.loc[PCE_LATEST]),
        "ahe_minus_core_pce_oct": r1(gap_core.loc[PCE_LATEST]),
        "ahe_below_pce_streak_months": len(streak),
        "ahe_below_pce_streak_start": month_label(streak_start),
        "ahe_below_pce_streak_start_name": streak_start.strftime("%B"),
        "ahe_below_pce_prior_episode_end": month_label(last_neg_before),
        "pce_latest_month": month_label(PCE_LATEST),
        "ahe_latest_month": month_label(LATEST),
    })

    # ---- E. Factories versus finance --------------------------------------
    manu = m["manufacturing"]
    fin = m["financial"]
    manu_low = manu.loc["2025-01-01":"2026-06-01"].idxmin()
    fin_peak = fin.loc["2025-01-01":].idxmax()
    manu_gain = manu.loc[LATEST] - manu.loc[manu_low]
    fin_loss = fin.loc[LATEST] - fin.loc[fin_peak]
    require(manu_low == pd.Timestamp("2025-12-01") and round(manu_gain) == 117 and "117,000" in bls, "manufacturing check failed")
    require(fin_peak == pd.Timestamp("2025-05-01") and round(fin_loss) == -129 and "129,000" in bls, "finance check failed")
    semis = m["semis"]
    semis_low = semis.loc["2025-01-01":].idxmin()
    s.update({
        "manu_nov_chg_people": thousands_to_people(m.loc[LATEST, "manufacturing_chg"]),
        "manu_low_month": month_label(manu_low),
        "manu_gain_since_low_people": thousands_to_people(manu_gain),
        "manu_level_millions": round(float(manu.loc[LATEST]) / 1000, 2),
        "fin_nov_chg_people": thousands_to_people(m.loc[LATEST, "financial_chg"]),
        "fin_peak_month": month_label(fin_peak),
        "fin_loss_since_peak_people": thousands_to_people(fin_loss),
        "fin_level_millions": round(float(fin.loc[LATEST]) / 1000, 2),
        "semis_nov_chg_people": int(round(float(m.loc[LATEST, "semis_chg"]) * 1000, -3)),
        "semis_low_month": month_label(semis_low),
        "semis_low_month_name": semis_low.strftime("%B"),
        "semis_gain_since_low_people": int(round(float(semis.loc[LATEST] - semis.loc[semis_low]) * 10)) * 100,
    })

    # ---- F. Gross domestic income -----------------------------------------
    parts = ["workers", "depreciation", "corporate_profits", "proprietors",
             "rental", "net_interest", "taxes_less_subsidies", "other"]
    for qtr, tag in [("1970Q3", "1970"), ("2019Q3", "2019"), ("2026Q3", "2026")]:
        for p in parts:
            s[f"gdi_{p}_{tag}"] = r1(q.loc[qtr, p])
    # Point changes use the rounded one-decimal shares so they match the chart.
    for p in parts:
        s[f"gdi_{p}_chg_since_1970"] = r1(s[f"gdi_{p}_2026"] - s[f"gdi_{p}_1970"])
        s[f"gdi_{p}_chg_since_2019"] = r1(s[f"gdi_{p}_2026"] - s[f"gdi_{p}_2019"])
    gdi_q3 = q.loc["2026Q3"]
    nonworker = 100 - gdi_q3["workers"]
    workers_series = q["workers"]
    lowest_q = workers_series.idxmin()
    require(lowest_q == "2026Q3", "Q3 2026 is not the lowest quarterly workers' share")
    record_start = str(pd.Period(q.index[0], freq="Q").year)
    ytd = q.loc[["2026Q1", "2026Q2", "2026Q3"]]
    ytd_share = ytd["comp_billions"].sum() / ytd["gdi_billions"].sum() * 100
    ann = annual.iloc[:, 0]
    ann_min_year = ann.idxmin().year
    ann_2025 = ann.loc["2025-01-01"]
    tied_2025 = sorted(d.year for d in ann.index if ann.loc[d] == ann_2025 and d.year != 2025)
    comp_yoy = (q.loc["2026Q3", "comp_billions"] / q.loc["2025Q3", "comp_billions"] - 1) * 100
    gdi_yoy = (q.loc["2026Q3", "gdi_billions"] / q.loc["2025Q3", "gdi_billions"] - 1) * 100
    prof_yoy = (q.loc["2026Q3", "profits_billions"] / q.loc["2025Q3", "profits_billions"] - 1) * 100
    s.update({
        "gdi_q3_2026_trillions": r1(gdi_q3["gdi_billions"] / 1000),
        "gdi_nonworker_share_2026": r1(nonworker),
        "workers_share_q3_2026_2dp": round(float(gdi_q3["workers"]), 2),
        "workers_share_q3_2025": r1(q.loc["2025Q3", "workers"]),
        "workers_share_record_start": record_start,
        "workers_share_ytd_2026": r1(ytd_share),
        "workers_share_annual_1929": float(ann.loc["1929-01-01"]),
        "workers_share_annual_2025": float(ann_2025),
        "workers_share_annual_min_year": str(ann_min_year),
        "workers_share_annual_2025_tied_with": ", ".join(str(y) for y in tied_2025),
        "workers_share_annual_peak": float(ann.max()),
        "workers_share_annual_peak_year": str(ann.idxmax().year),
        "comp_yoy_q3_2026": r1(comp_yoy),
        "gdi_yoy_q3_2026": r1(gdi_yoy),
        "profits_yoy_q3_2026": r1(prof_yoy),
        "inflation_target": INFLATION_TARGET,
    })

    # ---- Fed and dates ------------------------------------------------------
    s.update({
        "fed_lower": float(daily["fed_lower"].dropna().iloc[-1]),
        "fed_upper": float(daily["fed_upper"].dropna().iloc[-1]),
        "fed_target_asof": short_date(daily.index[-1].date()),
        "fomc_dates": f"{short_date(FOMC_START)} to {short_date(FOMC_END)}",
        "fomc_decision_date": short_date(FOMC_END),
        "days_to_fomc_decision": (FOMC_END - RELEASE_DATE).days,
        "release_date": short_date(RELEASE_DATE),
        "next_jobs_report": short_date(DEC_2026_RELEASE),
        "latest_month": month_label(LATEST),
        "latest_month_name": LATEST.strftime("%B"),
        "data_current_as_of": short_date(RELEASE_DATE),
        "release_note": (
            "November payroll figures are preliminary and will be revised on "
            f"{short_date(DEC_2026_RELEASE)}. Q3 2026 gross domestic income is "
            "from BEA table 1.10 as of the 12/3/26 flat file."
        ),
    })

    (STATS_DIR / "summary_stats.json").write_text(json.dumps(s, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(s)} keys to", STATS_DIR / "summary_stats.json")


if __name__ == "__main__":
    main()
