"""
04_compute_stats.py
===================
STEP 4 of the data pipeline.

Writes stats/summary_stats.json. The post reads every cited number from
that file. Dates that a reader sees are US month/day strings built here.

Release anchors are checks on the parser. They are the published prints.
If a parsed value does not match, the script stops instead of shipping a
misread table. The prose still reads the parsed fields, not these checks.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pandas as pd

POST_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = POST_DIR / "data" / "raw"


def repo_root(start: Path) -> Path:
    """Find the checkout root from either posts/ or posts/drafts/.

    parents[1] is posts/ while this file lives in a draft, and the repo
    root after the post is moved up to posts/. Walking to _quarto.yml
    is the same path from both places.
    """
    for folder in (start, *start.parents):
        if (folder / "_quarto.yml").is_file():
            return folder
    raise RuntimeError("Could not find _quarto.yml above the post")
CLEAN_DIR = POST_DIR / "data" / "clean"
STATS_DIR = POST_DIR / "stats"

NOV = pd.Timestamp("2026-11-01")
OCT = pd.Timestamp("2026-10-01")
SEP = pd.Timestamp("2026-09-01")


def rh(value: float, places: str) -> float:
    return float(Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_UP))


def expect(name: str, got, want) -> None:
    if got != want:
        raise RuntimeError(f"{name}: parsed {got!r}, release anchor {want!r}")


def month_label(stamp: pd.Timestamp) -> str:
    """November 2026 prints as November 26. Any other year stays four digits."""
    year = "26" if stamp.year == 2026 else str(stamp.year)
    return f"{stamp.strftime('%B')} {year}"


def grab(medians: pd.DataFrame, meeting: str, variable: str, horizon: str) -> float:
    row = medians[
        (medians["meeting"] == meeting)
        & (medians["variable"] == variable)
        & (medians["horizon"] == horizon)
    ]
    if row.empty:
        raise RuntimeError(f"Missing SEP cell {meeting} {variable} {horizon}")
    return float(row["median"].iloc[0])


def main() -> None:
    STATS_DIR.mkdir(parents=True, exist_ok=True)
    cpi = pd.read_csv(CLEAN_DIR / "cpi_monthly.csv", index_col="date", parse_dates=True)
    contributions = pd.read_csv(CLEAN_DIR / "contributions.csv").set_index("component")
    table1 = pd.read_csv(CLEAN_DIR / "bls_table1.csv").set_index("component")
    two_month = pd.read_csv(CLEAN_DIR / "two_month_nsa.csv")
    medians = pd.read_csv(CLEAN_DIR / "sep_medians.csv")
    dots = pd.read_csv(CLEAN_DIR / "sep_dots.csv")
    effr = pd.read_csv(CLEAN_DIR / "effr.csv", parse_dates=["date"]).set_index("date")
    median_cpi = pd.read_csv(CLEAN_DIR / "median_cpi.csv", parse_dates=["date"]).set_index("date")
    payems = pd.read_csv(CLEAN_DIR / "payems.csv", index_col="date", parse_dates=True)
    def flat(name: str) -> str:
        text = (RAW_DIR / name).read_text(encoding="utf-8", errors="replace")
        return re.sub(r"\s+", " ", text)

    release = flat("bls_cpi_news_release.html")
    statement = flat("fomc_statement.html")
    implementation = flat("fomc_implementation.html")
    sep_html = flat("fomc_sep.html")

    def mom(stem: str) -> float:
        return rh(float(cpi.loc[NOV, f"{stem}_mom"]), "0.1")

    def yoy(stem: str) -> float:
        return rh(float(cpi.loc[NOV, f"{stem}_yoy"]), "0.1")

    # Anchors: BLS Table A, November 2026, as printed in the news release.
    # https://www.bls.gov/news.release/cpi.nr0.htm
    expect("headline_mom", mom("headline"), -0.1)
    expect("headline_yoy", yoy("headline"), 3.7)
    expect("core_mom", mom("core"), 0.2)
    expect("core_yoy", yoy("core"), 2.9)
    expect("food_mom", mom("food"), 0.5)
    expect("food_yoy", yoy("food"), 3.4)
    expect("energy_mom", mom("energy"), -4.6)
    expect("energy_yoy", yoy("energy"), 13.9)
    expect("gasoline_mom", mom("gasoline"), -8.6)
    expect("gasoline_yoy", yoy("gasoline"), 22.2)
    expect("shelter_mom", mom("shelter"), 0.4)
    expect("shelter_yoy", yoy("shelter"), 3.7)
    expect("services_mom", mom("services"), 0.3)
    expect("services_yoy", yoy("services"), 3.6)
    expect("core_goods_mom", mom("core_goods"), -0.1)
    expect("core_goods_yoy", yoy("core_goods"), 0.7)
    expect("rent_mom", mom("rent"), 0.2)
    expect("rent_yoy", yoy("rent"), 3.0)
    expect("oer_mom", mom("oer"), 0.3)
    expect("oer_yoy", yoy("oer"), 3.5)
    expect("headline_mom_oct", rh(float(cpi.loc[OCT, "headline_mom"]), "0.1"), 0.4)
    expect("core_mom_oct", rh(float(cpi.loc[OCT, "core_mom"]), "0.1"), 0.3)
    expect("shelter_mom_oct", rh(float(cpi.loc[OCT, "shelter_mom"]), "0.1"), 0.3)
    expect("services_mom_oct", rh(float(cpi.loc[OCT, "services_mom"]), "0.1"), 0.3)
    expect("services_mom_sep", rh(float(cpi.loc[SEP, "services_mom"]), "0.1"), 0.4)
    expect("energy_mom_oct", rh(float(cpi.loc[OCT, "energy_mom"]), "0.1"), 0.7)
    expect("gasoline_mom_oct", rh(float(cpi.loc[OCT, "gasoline_mom"]), "0.1"), 1.0)

    lodging = re.search(
        r"lodging away from home index rose ([\d.]+) percent in November after rising ([\d.]+) percent",
        release,
    )
    if not lodging:
        raise RuntimeError("Could not read the lodging sentence in the CPI release")
    gasoline_nsa = re.search(
        r"Before seasonal adjustment, gasoline prices decreased ([\d.]+) percent in November",
        release,
    )
    if not gasoline_nsa:
        raise RuntimeError("Could not read the unadjusted gasoline sentence")

    if "by a 12-0 vote" not in statement:
        raise RuntimeError("FOMC statement does not show a 12-0 vote")
    if "1/4" not in statement or "4 to 4-1/4 percent" not in statement:
        raise RuntimeError("FOMC statement does not show the quarter-point hike to 4 to 4-1/4 percent")
    iorb = re.search(
        r"interest rate paid on reserve balances to ([\d.]+) percent, effective December 10, 2026",
        implementation,
    )
    if not iorb:
        raise RuntimeError("Implementation note does not show the reserve-balance rate")
    if "For release at 2:00 p.m., EST, December 9, 2026" not in sep_html:
        raise RuntimeError("SEP page does not show the 2:00 p.m. release time")
    if "8:30 a.m. (ET) Thursday, December 10, 2026" not in release:
        raise RuntimeError("CPI release does not show the 8:30 a.m. time")

    # The two clock times were confirmed in the documents above.
    # 2:00 p.m. Eastern on December 9 to 8:30 a.m. Eastern on December 10.
    gap = datetime(2026, 12, 10, 8, 30) - datetime(2026, 12, 9, 14, 0)
    hours_between = gap.days * 24 + gap.seconds // 3600
    minutes_between = (gap.seconds % 3600) // 60

    dec9 = effr.loc[pd.Timestamp("2026-12-09")]
    dec10 = effr.loc[pd.Timestamp("2026-12-10")]
    expect("prior_lower", float(dec9["target_lower"]), 3.75)
    expect("prior_upper", float(dec9["target_upper"]), 4.0)
    expect("new_lower", float(dec10["target_lower"]), 4.0)
    expect("new_upper", float(dec10["target_upper"]), 4.25)

    payroll_change_thousands = float(payems.loc[NOV, "payems_chg_thousands"])
    expect("payrolls", int(round(payroll_change_thousands)), -6)

    def contrib(name: str) -> float:
        return rh(float(contributions.loc[name, "contribution_pp"]), "0.01")

    partition = ["Gasoline", "Other energy", "Core goods", "Food", "Services less energy"]
    partition_sum = rh(sum(float(contributions.loc[name, "contribution_pp"]) for name in partition), "0.01")
    headline_unrounded = float(cpi.loc[NOV, "headline_mom"])

    funds = {
        (meeting, horizon): grab(medians, meeting, "funds", horizon)
        for meeting in ("December", "September")
        for horizon in ("2026", "2027", "2028", "2029", "Longer run")
    }
    def funds_range(meeting: str) -> tuple[float, float]:
        row = medians[
            (medians["meeting"] == meeting)
            & (medians["variable"] == "funds")
            & (medians["horizon"] == "2027")
        ]
        return float(row["range_low"].iloc[0]), float(row["range_high"].iloc[0])

    dec_range_low, dec_range_high = funds_range("December")
    sep_range_low, sep_range_high = funds_range("September")
    expect("dec_2027_range_low", dec_range_low, 3.6)
    expect("dec_2027_range_high", dec_range_high, 4.9)
    expect("sep_2027_range_low", sep_range_low, 3.1)
    expect("sep_2027_range_high", sep_range_high, 4.4)
    above_sept_high = int(
        dots.loc[
            (dots["horizon"] == "2027") & (dots["rate"] > sep_range_high),
            "participants",
        ].sum()
    )
    expect("dots_above_sept_high", above_sept_high, 17)

    expect("funds_2027", funds[("December", "2027")], 4.6)
    expect("funds_2027_sep", funds[("September", "2027")], 4.1)
    expect("funds_longer", funds[("December", "Longer run")], 3.4)
    expect("funds_longer_sep", funds[("September", "Longer run")], 3.2)
    expect("core_pce_2027", grab(medians, "December", "core_pce", "2027"), 2.7)
    expect("core_pce_2027_sep", grab(medians, "September", "core_pce", "2027"), 2.5)
    expect("gdp_2026", grab(medians, "December", "gdp", "2026"), 2.9)
    expect("gdp_2026_sep", grab(medians, "September", "gdp", "2026"), 2.3)
    expect("core_pce_2026", grab(medians, "December", "core_pce", "2026"), 3.3)
    expect("core_pce_2026_sep", grab(medians, "September", "core_pce", "2026"), 3.4)

    dots_2027 = dots[dots["horizon"] == "2027"].set_index("rate")["participants"]
    expect("dots_4.625", int(dots_2027.loc[4.625]), 9)
    expect("dots_4.875", int(dots_2027.loc[4.875]), 8)
    expect("dots_3.625", int(dots_2027.loc[3.625]), 1)
    expect("dots_2026", int(dots.loc[(dots["horizon"] == "2026") & (dots["rate"] == 4.125), "participants"].iloc[0]), 18)

    new_midpoint = 4.125
    median_eighth = 4.625
    steps = int(round((median_eighth - new_midpoint) / 0.25))

    med_nov = median_cpi.loc[pd.Timestamp("2026-11-01")]
    med_oct = median_cpi.loc[pd.Timestamp("2026-10-01")]

    def window(stem: str, year: int) -> float:
        row = two_month[(two_month["stem"] == stem) & (two_month["year"] == year)]
        if row.empty:
            raise RuntimeError(f"Missing two-month window {stem} {year}")
        rounded = rh(float(row["change_pct"].iloc[0]), "0.01")
        # A change inside half a hundredth is flat. Do not print negative zero.
        return 0.0 if abs(rounded) < 0.005 else rounded

    def yoy_step(stem: str) -> float:
        return rh(float(cpi.loc[NOV, f"{stem}_yoy"]) - float(cpi.loc[SEP, f"{stem}_yoy"]), "0.01")

    def window_minus(stem: str, later: int, earlier: int) -> float:
        """Unrounded two-month change in `later`, minus the same window in `earlier`."""
        def raw(year: int) -> float:
            row = two_month[(two_month["stem"] == stem) & (two_month["year"] == year)]
            if row.empty:
                raise RuntimeError(f"Missing two-month window {stem} {year}")
            return float(row["change_pct"].iloc[0])
        return rh(raw(later) - raw(earlier), "0.01")

    # If late 2025 had matched late 2024, the two-month step would be the
    # 2026 window minus the 2024 window. These are that counterfactual.
    cf_core_vs_2024 = window_minus("core", 2026, 2024)
    cf_shelter_vs_2024 = window_minus("shelter", 2026, 2024)
    expect("cf_core_vs_2024", cf_core_vs_2024, -0.06)
    expect("cf_shelter_vs_2024", cf_shelter_vs_2024, -0.09)

    shelter_weight = float(table1.loc["Shelter", "weight"])
    rent_weight = float(table1.loc["Rent of primary residence", "weight"])
    oer_weight = float(table1.loc["Owners' equivalent rent of residences(3)", "weight"])
    rent_oer_weight = rent_weight + oer_weight
    residual_weight = shelter_weight - rent_oer_weight
    if residual_weight <= 0:
        raise RuntimeError("Shelter residual weight is not positive")
    rent_oer_share = rh(rent_oer_weight / shelter_weight * 100.0, "0.1")
    residual_share = rh(residual_weight / shelter_weight * 100.0, "0.1")
    lodging_now = float(lodging.group(1))
    lodging_prior = float(lodging.group(2))
    # Lodging's weight is at most the shelter residual. At that cap, this is
    # how many points of the shelter index the published lodging month can be.
    lodging_cap = rh(residual_weight / shelter_weight * lodging_now, "0.01")
    shelter_pickup = rh(mom("shelter") - rh(float(cpi.loc[OCT, "shelter_mom"]), "0.1"), "0.1")

    # Household survey is the December 4 post's locked file, not a new download.
    # Resolve the repo root so this still works after the draft moves to posts/.
    jobs_path = (
        repo_root(POST_DIR)
        / "posts"
        / "2026-12-04-november-payrolls-minus-6k-fomc-bind"
        / "data"
        / "clean"
        / "monthly.csv"
    )
    jobs = pd.read_csv(jobs_path, parse_dates=["date"]).set_index("date")
    labor_force_chg_people = int(round(float(jobs.loc[NOV, "labor_force_chg"]) * 1000))
    expect("labor_force_chg", labor_force_chg_people, -178000)
    days_payroll_to_fomc = (date(2026, 12, 9) - date(2026, 12, 4)).days
    expect("days_payroll_to_fomc", days_payroll_to_fomc, 5)
    expect("prev_pce_2026", grab(medians, "September", "pce", "2026"), 3.7)

    stats = {
        "latest_month": month_label(NOV),
        "prior_month": month_label(OCT),
        "september_month": month_label(SEP),
        "august_month": month_label(pd.Timestamp("2026-08-01")),
        "dropout_month": "November 2025",
        "gap_month": "October 2025",
        "gap_yoy_month": month_label(OCT),
        "cpi_release_date": "12/10/26",
        "fomc_decision_date": "12/9/26",
        "fomc_meeting_dates": "12/8/26 to 12/9/26",
        "payroll_release_date": "12/4/26",
        "effr_prior_date": "12/9/26",
        "effr_new_date": "12/10/26",
        "next_cpi_date": "1/13/2027",
        "data_current_as_of": "12/12/26",
        "hours_between": hours_between,
        "minutes_between": minutes_between,
        "vote_for": 12,
        "vote_against": 0,
        "hike_bp": 25,
        "target_lower": 4.0,
        "target_upper": 4.25,
        "prior_target_lower": 3.75,
        "prior_target_upper": 4.0,
        "new_midpoint": new_midpoint,
        "iorb": float(iorb.group(1)),
        "effr_dec9": float(dec9["effr"]),
        "effr_dec10": float(dec10["effr"]),
        "headline_mom": mom("headline"),
        "headline_mom_prior": rh(float(cpi.loc[OCT, "headline_mom"]), "0.1"),
        "headline_yoy": yoy("headline"),
        "headline_nsa_mom": rh(float(cpi.loc[NOV, "headline_nsa_mom"]), "0.1"),
        "headline_nsa_mom_hundredths": rh(float(cpi.loc[NOV, "headline_nsa_mom"]), "0.01"),
        "headline_yoy_hundredths": rh(float(cpi.loc[NOV, "headline_yoy"]), "0.01"),
        "headline_sep_yoy": rh(float(cpi.loc[SEP, "headline_yoy"]), "0.1"),
        "headline_sep_yoy_hundredths": rh(float(cpi.loc[SEP, "headline_yoy"]), "0.01"),
        "yoy_step_headline": yoy_step("headline"),
        "yoy_step_core": yoy_step("core"),
        "yoy_step_shelter": yoy_step("shelter"),
        "nsa_2m_headline_2024": window("headline", 2024),
        "nsa_2m_headline_2025": window("headline", 2025),
        "nsa_2m_headline_2026": window("headline", 2026),
        "nsa_2m_core_2024": window("core", 2024),
        "nsa_2m_core_2025": window("core", 2025),
        "nsa_2m_core_2026": window("core", 2026),
        "nsa_2m_shelter_2024": window("shelter", 2024),
        "nsa_2m_shelter_2025": window("shelter", 2025),
        "nsa_2m_shelter_2026": window("shelter", 2026),
        "cf_core_vs_2024": cf_core_vs_2024,
        "cf_shelter_vs_2024": cf_shelter_vs_2024,
        "core_mom": mom("core"),
        "core_mom_prior": rh(float(cpi.loc[OCT, "core_mom"]), "0.1"),
        "core_mom_sep": rh(float(cpi.loc[SEP, "core_mom"]), "0.1"),
        "core_mom_aug": rh(float(cpi.loc[pd.Timestamp("2026-08-01"), "core_mom"]), "0.1"),
        "core_yoy": yoy("core"),
        "core_yoy_hundredths": rh(float(cpi.loc[NOV, "core_yoy"]), "0.01"),
        "core_sep_yoy": rh(float(cpi.loc[SEP, "core_yoy"]), "0.1"),
        "food_mom": mom("food"),
        "food_yoy": yoy("food"),
        "energy_mom": mom("energy"),
        "energy_mom_prior": rh(float(cpi.loc[OCT, "energy_mom"]), "0.1"),
        "energy_yoy": yoy("energy"),
        "gasoline_mom": mom("gasoline"),
        "gasoline_mom_prior": rh(float(cpi.loc[OCT, "gasoline_mom"]), "0.1"),
        "gasoline_yoy": yoy("gasoline"),
        "gasoline_nsa_mom": -float(gasoline_nsa.group(1)),
        "shelter_mom": mom("shelter"),
        "shelter_mom_prior": rh(float(cpi.loc[OCT, "shelter_mom"]), "0.1"),
        "shelter_mom_sep": rh(float(cpi.loc[SEP, "shelter_mom"]), "0.1"),
        "shelter_yoy": yoy("shelter"),
        "shelter_ann3": rh(float(cpi.loc[NOV, "shelter_ann3"]), "0.1"),
        "services_mom": mom("services"),
        "services_mom_prior": rh(float(cpi.loc[OCT, "services_mom"]), "0.1"),
        "services_mom_sep": rh(float(cpi.loc[SEP, "services_mom"]), "0.1"),
        "services_yoy": yoy("services"),
        "services_ann3": rh(float(cpi.loc[NOV, "services_ann3"]), "0.1"),
        "core_goods_mom": mom("core_goods"),
        "core_goods_mom_prior": rh(float(cpi.loc[OCT, "core_goods_mom"]), "0.1"),
        "core_goods_yoy": yoy("core_goods"),
        "core_ann3": rh(float(cpi.loc[NOV, "core_ann3"]), "0.1"),
        "rent_mom": mom("rent"),
        "rent_mom_prior": rh(float(cpi.loc[OCT, "rent_mom"]), "0.1"),
        "rent_yoy": yoy("rent"),
        "oer_mom": mom("oer"),
        "oer_mom_prior": rh(float(cpi.loc[OCT, "oer_mom"]), "0.1"),
        "oer_yoy": yoy("oer"),
        "lodging_mom": lodging_now,
        "lodging_mom_prior": lodging_prior,
        "shelter_weight": shelter_weight,
        "rent_weight": rent_weight,
        "oer_weight": oer_weight,
        "rent_oer_share_of_shelter": rent_oer_share,
        "shelter_residual_weight": rh(residual_weight, "0.01"),
        "shelter_residual_share": residual_share,
        "lodging_cap_shelter_pp": lodging_cap,
        "shelter_mom_pickup": shelter_pickup,
        "contrib_gasoline": contrib("Gasoline"),
        "contrib_other_energy": contrib("Other energy"),
        "contrib_core_goods": contrib("Core goods"),
        "contrib_food": contrib("Food"),
        "contrib_services": contrib("Services less energy"),
        "contrib_energy": contrib("Energy"),
        "contrib_core": contrib("Core"),
        "contrib_shelter": contrib("Shelter"),
        "contrib_partition_sum": partition_sum,
        "headline_mom_unrounded": rh(headline_unrounded, "0.01"),
        "sep_funds_2026": funds[("December", "2026")],
        "sep_funds_2027": funds[("December", "2027")],
        "sep_funds_2028": funds[("December", "2028")],
        "sep_funds_2029": funds[("December", "2029")],
        "sep_funds_longer": funds[("December", "Longer run")],
        "prev_funds_2026": funds[("September", "2026")],
        "prev_funds_2027": funds[("September", "2027")],
        "prev_funds_2028": funds[("September", "2028")],
        "prev_funds_2029": funds[("September", "2029")],
        "prev_funds_longer": funds[("September", "Longer run")],
        "funds_shift_2027": rh(funds[("December", "2027")] - funds[("September", "2027")], "0.1"),
        "funds_shift_longer": rh(funds[("December", "Longer run")] - funds[("September", "Longer run")], "0.1"),
        "sep_core_pce_2026": grab(medians, "December", "core_pce", "2026"),
        "sep_core_pce_2027": grab(medians, "December", "core_pce", "2027"),
        "prev_core_pce_2026": grab(medians, "September", "core_pce", "2026"),
        "prev_core_pce_2027": grab(medians, "September", "core_pce", "2027"),
        "core_pce_shift_2026": rh(
            grab(medians, "December", "core_pce", "2026") - grab(medians, "September", "core_pce", "2026"),
            "0.1",
        ),
        "core_pce_shift_2027": rh(
            grab(medians, "December", "core_pce", "2027") - grab(medians, "September", "core_pce", "2027"),
            "0.1",
        ),
        "sep_pce_2026": grab(medians, "December", "pce", "2026"),
        "prev_pce_2026": grab(medians, "September", "pce", "2026"),
        "sep_pce_2027": grab(medians, "December", "pce", "2027"),
        "prev_pce_2027": grab(medians, "September", "pce", "2027"),
        "sep_gdp_2026": grab(medians, "December", "gdp", "2026"),
        "sep_gdp_2027": grab(medians, "December", "gdp", "2027"),
        "prev_gdp_2026": grab(medians, "September", "gdp", "2026"),
        "prev_gdp_2027": grab(medians, "September", "gdp", "2027"),
        "gdp_shift_2026": rh(
            grab(medians, "December", "gdp", "2026") - grab(medians, "September", "gdp", "2026"),
            "0.1",
        ),
        "sep_unrate_2026": grab(medians, "December", "unrate", "2026"),
        "sep_unrate_2027": grab(medians, "December", "unrate", "2027"),
        "prev_unrate_2026": grab(medians, "September", "unrate", "2026"),
        "prev_unrate_2027": grab(medians, "September", "unrate", "2027"),
        "inflation_goal": grab(medians, "December", "pce", "Longer run"),
        "dot_2026_rate": 4.125,
        "dot_2026_count": 18,
        "prev_funds_2027_range_low": sep_range_low,
        "prev_funds_2027_range_high": sep_range_high,
        "sep_funds_2027_range_low": dec_range_low,
        "sep_funds_2027_range_high": dec_range_high,
        "dots_2027_above_sept_high": above_sept_high,
        "dots_2027_above_sept_high_word": {17: "Seventeen"}[above_sept_high],
        "dot_2027_low_rate": 3.625,
        "dot_2027_low_count": 1,
        "dot_2027_mid_rate": 4.625,
        "dot_2027_mid_count": 9,
        "dot_2027_high_rate": 4.875,
        "dot_2027_high_count": 8,
        "dot_2027_median_eighth": median_eighth,
        "hikes_from_midpoint": steps,
        "payrolls_nov_people": int(round(payroll_change_thousands * 1000)),
        "labor_force_chg_people": labor_force_chg_people,
        "days_payroll_to_fomc": days_payroll_to_fomc,
        "median_cpi_ann_nov": rh(float(med_nov["ann_percent"]), "0.1"),
        "median_cpi_ann_oct": rh(float(med_oct["ann_percent"]), "0.1"),
        "median_cpi_month_nov": rh(float(med_nov["month_percent"]), "0.01"),
        "release_note": (
            "CPI news release and Table 1, 12/10/26. FOMC statement and SEP, 12/9/26. "
            "Effective funds rate from the New York Fed through 12/10/26. "
            "Payroll change is the November CES level minus the October level. "
            "October 2025 CPI was not published, so October 26 year rates are blank."
        ),
    }

    (STATS_DIR / "summary_stats.json").write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    log = POST_DIR / "logs" / "pipeline_log.md"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(
        "\n".join(
            [
                "# Pipeline log",
                "",
                "Snapshot locked 12/12/26.",
                "",
                "A FRED probe of CPIAUCSL matched the BLS November index. "
                "The component history is the BLS public API, which is the source "
                "FRED republishes. The funds rate was taken from the New York Fed.",
                "",
                "October 2025 CPI is missing for the all-items index and for core, "
                "food, energy, shelter, and services. Gasoline has an October 2025 level. "
                "Charts leave the missing year-rate month blank. They do not connect across it. "
                "September and November index levels were published, so the unadjusted "
                "September-to-November window is computed for 2024, 2025, and 2026.",
                "",
                "Contributions are October relative importance times the unrounded "
                "seasonally adjusted month change. Other energy is energy minus gasoline. "
                f"The five-part sum rounds to {partition_sum}. The headline month rounds to -0.1.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    print(json.dumps({k: stats[k] for k in (
        "contrib_gasoline", "contrib_other_energy", "contrib_food", "contrib_services",
        "contrib_core_goods", "contrib_partition_sum", "headline_nsa_mom_hundredths",
        "headline_yoy_hundredths", "headline_sep_yoy", "core_sep_yoy", "shelter_ann3",
        "services_ann3", "core_ann3", "gdp_shift_2026", "funds_shift_2027",
        "median_cpi_ann_nov", "effr_dec10", "payrolls_nov_people",
    )}, indent=2))


if __name__ == "__main__":
    main()
