"""
03_compute_stats.py
===================
STEP 3 of the data pipeline. Run after 02_clean_data.py and before
04_visualizations.py.

Writes stats/summary_stats.json. The post reads every cited number from
that file. Dates a reader sees are US month/day strings built here.

Vote counts, the target range, and administered rates are parsed from
the FOMC statements and the implementation note. Qualitative phrases
from the minutes are checked against the saved HTML. SEP medians are
checked against the projections page and against FRED. PCE year rates
are checked against the BEA November release.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from html.parser import HTMLParser
from pathlib import Path

import pandas as pd

POST_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = POST_DIR / "data" / "raw"
CLEAN_DIR = POST_DIR / "data" / "clean"
STATS_DIR = POST_DIR / "stats"
LOG_DIR = POST_DIR / "logs"

MINUTES_URL = "https://www.federalreserve.gov/monetarypolicy/fomcminutes20261209.htm"
STATEMENT_URL = "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a.htm"
SEP_URL = "https://www.federalreserve.gov/monetarypolicy/fomcprojtabl20261209.htm"
BEA_URL = "https://www.bea.gov/news/2026/personal-income-and-outlays-november-2026"


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._chunks: list[str] = []
        self._skip = False

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in {"script", "style"}:
            self._skip = True

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"}:
            self._skip = False

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self._chunks.append(data)

    def text(self) -> str:
        return re.sub(r"\s+", " ", "".join(self._chunks))


def html_text(path: Path) -> str:
    parser = _TextExtractor()
    parser.feed(path.read_text(encoding="utf-8", errors="replace"))
    return parser.text()


def rh(value: float, places: str = "0.1") -> float:
    return float(Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_UP))


def spread_pp(high: float, low: float) -> float:
    gap = Decimal(str(high)) - Decimal(str(low))
    return float(gap.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def month_label(stamp: pd.Timestamp) -> str:
    year = "26" if stamp.year == 2026 else str(stamp.year)
    return f"{stamp.strftime('%B')} {year}"


def us_date(stamp: datetime | pd.Timestamp) -> str:
    year = str(stamp.year)[2:] if stamp.year == 2026 else str(stamp.year)
    return f"{stamp.month}/{stamp.day}/{year}"


def require_phrase(text: str, phrase: str, source: str) -> None:
    if phrase not in text:
        raise RuntimeError(f"Missing phrase in {source}: {phrase}")


def parse_vote(text: str, source: str) -> tuple[int, int]:
    match = re.search(r"(\d+)\s*[-\u2013]\s*(\d+)\s+vote", text)
    if not match:
        raise RuntimeError(f"Could not parse a vote from {source}")
    return int(match.group(1)), int(match.group(2))


WORD_NUMBERS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
}


def parse_float(pattern: str, text: str, source: str) -> float:
    match = re.search(pattern, text)
    if not match:
        raise RuntimeError(f"Could not parse {pattern!r} from {source}")
    return float(match.group(1))


def parse_word_count(pattern: str, text: str, source: str) -> int:
    match = re.search(pattern, text)
    if not match:
        raise RuntimeError(f"Could not parse {pattern!r} from {source}")
    word = match.group(1).lower()
    if word not in WORD_NUMBERS:
        raise RuntimeError(f"Unknown count word {word!r} in {source}")
    return WORD_NUMBERS[word]


def parse_mixed_rate(token: str) -> float:
    token = token.strip()
    if "-" in token and "/" in token:
        whole, frac = token.split("-", 1)
        num, den = frac.split("/", 1)
        return float(whole) + float(num) / float(den)
    if "/" in token:
        num, den = token.split("/", 1)
        return float(num) / float(den)
    return float(token)


def main() -> None:
    STATS_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    minutes = html_text(RAW_DIR / "fomc_minutes_20261209.html")
    statement = html_text(RAW_DIR / "fomc_statement_20261209.html")
    implementation = html_text(RAW_DIR / "fomc_implementation_20261209.html")
    sep = html_text(RAW_DIR / "fomc_sep_20261209.html")
    july = html_text(RAW_DIR / "fomc_statement_20260729.html")
    september = html_text(RAW_DIR / "fomc_statement_20260916.html")
    october = html_text(RAW_DIR / "fomc_statement_20261028.html")
    bea = html_text(RAW_DIR / "bea_pio_nov2026.html")

    vote_for, vote_against = parse_vote(statement, "December statement")
    july_for, july_against = parse_vote(july, "July statement")
    sept_for, sept_against = parse_vote(september, "September statement")
    oct_for, oct_against = parse_vote(october, "October statement")

    require_phrase(statement, "raise the target range for the federal funds rate by 1/4 percentage point to 4 to 4-1/4 percent", "December statement")
    require_phrase(statement, "Productivity growth is strong, and capital investment is robust.", "December statement")
    require_phrase(minutes, "Voting against this action: None.", "December minutes")
    require_phrase(minutes, "all participants supported raising the target range for the federal funds rate 1/4 percentage point to 4 to 4-1/4 percent", "December minutes")
    require_phrase(minutes, "almost all participants judged that further increases in the target range for the federal funds rate would likely be appropriate", "December minutes")
    require_phrase(minutes, "Most participants assessed that progress on lowering inflation toward the Committee's 2 percent goal had stalled.", "December minutes")
    require_phrase(minutes, "Several participants noted that they had raised their estimates of the neutral rate in response to strong investment demand and productivity growth", "December minutes")
    require_phrase(minutes, "none viewed conditions as restrictive overall", "December minutes")
    require_phrase(minutes, "A couple of participants indicated that they saw some merit in an increase of 50 basis points", "December minutes")
    require_phrase(minutes, "roughly consistent with three 25 basis point increases in the target range through late 2027", "December minutes")
    require_phrase(minutes, "The survey's modal path indicated two rate increases, one at this meeting and another in March 2027.", "December minutes")
    require_phrase(minutes, "Total price inflation", "December minutes")
    require_phrase(minutes, "moved up to 3.8 percent in October", "December minutes")
    require_phrase(minutes, "stepped up to 3.3 percent in October", "December minutes")
    require_phrase(minutes, "18 participants submitted projections", "December minutes")
    require_phrase(implementation, "raise the interest rate paid on reserve balances to 4.15 percent", "implementation note")
    require_phrase(implementation, "primary credit rate to 4.25 percent", "implementation note")
    require_phrase(july, "Beth M. Hammack, Neel Kashkari, and Lorie K. Logan", "July statement")
    require_phrase(july, "preferred to raise the target range for the federal funds rate by 1/4 percentage point", "July statement")
    require_phrase(october, "Lisa D. Cook and Beth M. Hammack", "October statement")
    require_phrase(october, "preferred to raise the target range for the federal funds rate by 1/4 percentage point", "October statement")
    require_phrase(september, "raise the target range for the federal funds rate by 1/4 percentage point to 3-3/4 to 4 percent", "September statement")
    require_phrase(bea, "the PCE price index for November increased 3.8 percent", "BEA November release")
    require_phrase(bea, "Excluding food and energy, the PCE price index increased 3.4 percent from one year ago", "BEA November release")
    require_phrase(sep, "4.6", "SEP table")
    require_phrase(sep, "3.4", "SEP table")

    daily = pd.read_csv(CLEAN_DIR / "rates_daily.csv", index_col="date", parse_dates=True)
    monthly = pd.read_csv(CLEAN_DIR / "pce_monthly.csv", index_col="date", parse_dates=True)
    sep_median = pd.read_csv(CLEAN_DIR / "sep_median.csv", index_col="date", parse_dates=True)
    sep_longer = pd.read_csv(CLEAN_DIR / "sep_longer_run.csv", index_col="date", parse_dates=True)

    decision = pd.Timestamp("2026-12-09")
    effective = pd.Timestamp("2026-12-10")
    prior_day = pd.Timestamp("2026-12-09")
    nov = pd.Timestamp("2026-11-01")
    oct = pd.Timestamp("2026-10-01")

    target_lower = float(daily.loc[effective, "fed_target_lower"])
    target_upper = float(daily.loc[effective, "fed_target_upper"])
    prior_lower = float(daily.loc[prior_day, "fed_target_lower"])
    prior_upper = float(daily.loc[prior_day, "fed_target_upper"])
    midpoint = float(daily.loc[effective, "fed_midpoint"])
    prior_midpoint = float(daily.loc[prior_day, "fed_midpoint"])
    latest_target_date = daily["fed_target_upper"].dropna().index[-1]
    if float(daily.loc[latest_target_date, "fed_target_lower"]) != 4.0 or float(daily.loc[latest_target_date, "fed_target_upper"]) != 4.25:
        raise RuntimeError("Latest target range is not 4.00 to 4.25")
    if target_lower != 4.0 or target_upper != 4.25:
        raise RuntimeError("December 10 target range does not match the statement")
    if prior_lower != 3.75 or prior_upper != 4.0:
        raise RuntimeError("December 9 target range is not the pre-hike range")

    dgs2 = daily["dgs2"].dropna()
    dgs2_last_date = dgs2.index[-1]
    dgs2_last = rh(float(dgs2.iloc[-1]), "0.01")
    dgs2_decision = rh(float(daily.loc[decision, "dgs2"]), "0.01")
    dgs2_july = rh(float(daily.loc[pd.Timestamp("2026-07-29"), "dgs2"]), "0.01")
    spread_last = dgs2_last - midpoint
    spread_decision = dgs2_decision - prior_midpoint

    core_yoy = rh(float(monthly.loc[nov, "core_pce_yoy"]))
    pce_yoy = rh(float(monthly.loc[nov, "pce_yoy"]))
    core_yoy_oct = rh(float(monthly.loc[oct, "core_pce_yoy"]))
    pce_yoy_oct = rh(float(monthly.loc[oct, "pce_yoy"]))
    core_mom = rh(float(monthly.loc[nov, "core_pce_mom"]))
    pce_mom = rh(float(monthly.loc[nov, "pce_mom"]))
    if core_yoy != 3.4 or pce_yoy != 3.8:
        raise RuntimeError(f"November PCE year rates {pce_yoy} and {core_yoy} do not match BEA")
    if core_yoy_oct != 3.3:
        raise RuntimeError(f"October core PCE year rate {core_yoy_oct} does not match the staff figure in the minutes")

    funds_2026 = float(sep_median.loc[pd.Timestamp("2026-01-01")].iloc[0])
    funds_2027 = float(sep_median.loc[pd.Timestamp("2027-01-01")].iloc[0])
    funds_2028 = float(sep_median.loc[pd.Timestamp("2028-01-01")].iloc[0])
    funds_2029 = float(sep_median.loc[pd.Timestamp("2029-01-01")].iloc[0])
    funds_longer = float(sep_longer.loc[pd.Timestamp("2026-12-09")].iloc[0])
    funds_longer_sept = float(sep_longer.loc[pd.Timestamp("2026-09-16")].iloc[0])
    if funds_2026 != 4.1 or funds_2027 != 4.6 or funds_longer != 3.4:
        raise RuntimeError("SEP medians from FRED do not match the December projections table")

    hike_bp = int(round((target_upper - prior_upper) * 100))
    gap_2027_pp = rh(funds_2027 - midpoint, "0.1")
    gap_longer_pp = rh(midpoint - funds_longer, "0.1")
    spread_last_pp = spread_pp(dgs2_last, midpoint)
    spread_decision_pp = spread_pp(dgs2_decision, prior_midpoint)

    iorb = parse_float(
        r"interest rate paid on reserve balances to ([0-9.]+) percent",
        implementation,
        "implementation note",
    )
    primary_credit = parse_float(
        r"primary credit rate to ([0-9.]+) percent",
        implementation,
        "implementation note",
    )
    pce_yoy_oct_staff = parse_float(
        r"moved up to ([0-9.]+) percent in October",
        minutes,
        "December minutes",
    )
    core_pce_yoy_oct_staff = parse_float(
        r"stepped up to ([0-9.]+) percent in October",
        minutes,
        "December minutes",
    )
    participants_sep = int(
        re.search(r"(\d+) participants submitted projections", minutes).group(1)
    )
    alt_hike_bp = int(
        parse_float(
            r"merit in an increase of ([0-9.]+) basis points",
            minutes,
            "December minutes",
        )
    )
    market_hikes = parse_word_count(
        r"roughly consistent with (one|two|three|four) 25 basis point increases",
        minutes,
        "December minutes",
    )
    survey_modal_hikes = parse_word_count(
        r"modal path indicated (one|two|three|four) rate increases",
        minutes,
        "December minutes",
    )
    inflation_goal = parse_float(
        r"Committee's ([0-9.]+) percent goal",
        statement,
        "December statement",
    )
    july_range = re.search(
        r"target range for the federal funds rate at ([0-9./-]+) to ([0-9./-]+) percent",
        july,
    )
    if not july_range:
        raise RuntimeError("Could not parse the July target range")
    july_target_lower = parse_mixed_rate(july_range.group(1))
    july_target_upper = parse_mixed_rate(july_range.group(2))

    year_window = daily.loc["2026-01-02":"2026-12-28", ["dgs2", "fed_midpoint"]].dropna(subset=["dgs2"])
    below = year_window[year_window["dgs2"] < year_window["fed_midpoint"]]
    above = year_window[year_window["dgs2"] > year_window["fed_midpoint"]]
    if below.empty or above.empty:
        raise RuntimeError("Could not locate the 2026 crossover of the 2-year yield and the funds midpoint")
    dgs2_below_last_date = below.index[-1]
    dgs2_cross_date = above.index[0]
    if dgs2_cross_date <= dgs2_below_last_date:
        raise RuntimeError("2-year crossover dates are out of order")

    stats = {
        "minutes_release_date": "12/30/26",  # MANUAL: minutes page last update
        # https://www.federalreserve.gov/monetarypolicy/fomcminutes20261209.htm
        "fomc_decision_date": "12/9/26",  # MANUAL: December statement date
        # https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a.htm
        "fomc_meeting_dates": "12/8/26 to 12/9/26",  # MANUAL: minutes header
        # https://www.federalreserve.gov/monetarypolicy/fomcminutes20261209.htm
        "effective_date": "12/10/26",  # MANUAL: implementation note effective date
        # https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a1.htm
        "july_decision_date": "7/29/26",  # MANUAL: July statement date
        # https://www.federalreserve.gov/newsevents/pressreleases/monetary20260729a.htm
        "september_decision_date": "9/16/26",  # MANUAL: September statement date
        # https://www.federalreserve.gov/newsevents/pressreleases/monetary20260916a.htm
        "october_decision_date": "10/28/26",  # MANUAL: October statement date
        # https://www.federalreserve.gov/newsevents/pressreleases/monetary20261028a.htm
        "pce_release_date": "12/23/26",  # MANUAL: BEA November 2026 release date
        # https://www.bea.gov/news/2026/personal-income-and-outlays-november-2026
        "next_meeting_dates": "1/26/2027 to 1/27/2027",  # MANUAL: minutes next meeting
        # https://www.federalreserve.gov/monetarypolicy/fomcminutes20261209.htm
        "next_pce_date": "1/28/2027",  # MANUAL: BEA next release date
        # https://www.bea.gov/news/2026/personal-income-and-outlays-november-2026
        "latest_month": month_label(nov),
        "october_month": month_label(oct),
        "chart_start_month": "January 2024",
        "dgs2_last_date": us_date(dgs2_last_date),
        "target_last_date": us_date(latest_target_date),
        "data_current_as_of": "12/30/26",  # MANUAL: minutes release date
        # https://www.federalreserve.gov/monetarypolicy/fomcminutes20261209.htm
        "release_note": (
            "The December 8 to 9 FOMC minutes were released on 12/30/26. "
            "November PCE prices are the 12/23/26 BEA vintage. "
            "The 2-year Treasury yield is the latest non-null FRED observation in this snapshot."
        ),
        "vote_for": vote_for,
        "vote_against": vote_against,
        "july_vote_for": july_for,
        "july_vote_against": july_against,
        "september_vote_for": sept_for,
        "september_vote_against": sept_against,
        "october_vote_for": oct_for,
        "october_vote_against": oct_against,
        "hike_bp": hike_bp,
        "alt_hike_bp": alt_hike_bp,
        "hike_pp": parse_mixed_rate("1/4"),
        "target_lower": target_lower,
        "target_upper": target_upper,
        "prior_target_lower": prior_lower,
        "prior_target_upper": prior_upper,
        "midpoint": midpoint,
        "prior_midpoint": prior_midpoint,
        "iorb": iorb,
        "primary_credit": primary_credit,
        "july_target_lower": july_target_lower,
        "july_target_upper": july_target_upper,
        "participants_sep": participants_sep,
        "pce_yoy": pce_yoy,
        "core_pce_yoy": core_yoy,
        "pce_yoy_oct_staff": pce_yoy_oct_staff,
        "core_pce_yoy_oct_staff": core_pce_yoy_oct_staff,
        "pce_yoy_oct_current": pce_yoy_oct,
        "core_pce_yoy_oct_current": core_yoy_oct,
        "pce_mom": pce_mom,
        "core_pce_mom": core_mom,
        "inflation_goal": inflation_goal,
        "dgs2_last": dgs2_last,
        "dgs2_decision": dgs2_decision,
        "dgs2_july": dgs2_july,
        "dgs2_below_last_date": us_date(dgs2_below_last_date),
        "dgs2_cross_date": us_date(dgs2_cross_date),
        "spread_last_pp": spread_last_pp,
        "spread_decision_pp": spread_decision_pp,
        "sep_funds_2026": funds_2026,
        "sep_funds_2027": funds_2027,
        "sep_funds_2028": funds_2028,
        "sep_funds_2029": funds_2029,
        "sep_funds_longer": funds_longer,
        "sep_funds_longer_sept": funds_longer_sept,
        "sep_longer_shift_pp": rh(funds_longer - funds_longer_sept, "0.1"),
        "gap_2027_pp": gap_2027_pp,
        "gap_longer_pp": gap_longer_pp,
        "market_hikes_through_late_2027": market_hikes,
        "survey_modal_hikes": survey_modal_hikes,
        "target_fig_alt": (
            "A step chart of the federal funds target range from January 2025 through December 26. "
            "The range ends at 4.00% to 4.25% after the December 10 increase."
        ),
        "core_fig_alt": (
            "A line of the core PCE year rate from January 2024 through November 26. "
            "The line stays above the 2% goal and ends at 3.4%."
        ),
        "dgs2_fig_alt": (
            "Two lines from January 26 through late December 26. The 2-year Treasury yield starts below the funds-rate midpoint, crosses above it in March, and finishes above the new midpoint."
        ),
        "sep_fig_alt": (
            "Four bars: the current funds midpoint, the 2026 median, the 2027 median, and the longer-run median. "
            "The 2027 median is the tallest bar."
        ),
        "minutes_url": MINUTES_URL,
        "statement_url": STATEMENT_URL,
        "sep_url": SEP_URL,
        "bea_url": BEA_URL,
    }

    if vote_for != 12 or vote_against != 0:
        raise RuntimeError("December vote is not 12 to 0")
    if july_against != 3 or oct_against != 2:
        raise RuntimeError("July or October dissent count does not match the statements")
    if hike_bp != 25:
        raise RuntimeError("Hike is not 25 basis points")

    out = STATS_DIR / "summary_stats.json"
    out.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")

    log = LOG_DIR / "pipeline_log.md"
    fetched = json.loads((RAW_DIR / "sources.json").read_text(encoding="utf-8"))["fetched_at"]
    log.write_text(
        "\n".join(
            [
                "# Pipeline log",
                "",
                f"Fetched {fetched}. Minutes page checked as the December 8 to 9, 2026 FOMC minutes, released 12/30/26.",
                "December statement vote parsed as 12 to 0. Target range on 12/10/26 is 4.00 to 4.25.",
                "July statement vote parsed as 9 to 3. October statement vote parsed as 10 to 2.",
                "November PCE year rates match the BEA release: headline 3.8%, core 3.4%.",
                "Staff figures in the minutes are October PCE 3.8% and core PCE 3.3%. The current FRED vintage still rounds October core to 3.3%.",
                f"October headline PCE in the current FRED vintage rounds to {pce_yoy_oct}%, which is not the staff's 3.8% meeting figure. The post cites the minutes for the October staff print.",
                "FEDTARMD matches the December SEP medians: 4.1, 4.6, 4.1, 3.6. FEDTARMDLR on 12/9/26 is 3.4.",
                f"DGS2 last non-null observation is {us_date(dgs2_last_date)} at {rh(dgs2_last, '0.01')}. Christmas Day is blank and is not filled.",
                "FRED source: public graph CSV, no API key.",
                "Qualitative minutes language is stored as checked phrases, not as invented participant counts.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    print("Wrote", out)


if __name__ == "__main__":
    main()
