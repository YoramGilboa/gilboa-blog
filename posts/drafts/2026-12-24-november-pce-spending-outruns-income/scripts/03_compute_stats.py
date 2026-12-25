"""
03_compute_stats.py
===================
STEP 3 of the data pipeline. Run after 02_clean_data.py and before
04_visualizations.py.

Writes stats/summary_stats.json. The post reads every cited number from
that file. Dates a reader sees are US month/day strings built here.

Published November prints are parsed from the BEA news release and
checked against the FRED snapshot. Dollar changes that BEA reports to
one decimal must match within 0.15 billion, which covers rounding of
the published annual rates. Year rates for the PCE price indexes must
match the release after rounding half up to one decimal.

The Medicare rebate dollar amount is not taken from CMS. The November
BEA release names the October payments and does not publish a dollar
figure. The release HTML is checked for the CMS FAQ link.
"""

from __future__ import annotations

import json
import re
import zipfile
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from xml.etree import ElementTree as ET

import pandas as pd

POST_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = POST_DIR / "data" / "raw"
CLEAN_DIR = POST_DIR / "data" / "clean"
STATS_DIR = POST_DIR / "stats"
LOG_DIR = POST_DIR / "logs"

NOV = pd.Timestamp("2026-11-01")
OCT = pd.Timestamp("2026-10-01")
SEP = pd.Timestamp("2026-09-01")
NOV_2025 = pd.Timestamp("2025-11-01")
JUL = pd.Timestamp("2026-07-01")

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def rh(value: float, places: str) -> float:
    return float(Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_UP))


def month_label(stamp: pd.Timestamp) -> str:
    """November 2026 prints as November 26. Any other year stays four digits."""
    year = "26" if stamp.year == 2026 else str(stamp.year)
    return f"{stamp.strftime('%B')} {year}"


def us_date(stamp: datetime) -> str:
    year = str(stamp.year)[2:] if stamp.year == 2026 else str(stamp.year)
    return f"{stamp.month}/{stamp.day}/{year}"


def collapse(text: str) -> str:
    text = text.replace("\xa0", " ").replace("&nbsp;", " ")
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text)


def at(monthly: pd.DataFrame, column: str, stamp: pd.Timestamp) -> float:
    value = monthly.loc[stamp, column]
    if pd.isna(value):
        raise RuntimeError(f"{column} is blank on {stamp.date()}")
    return float(value)


def require_close(name: str, computed: float, published: float, tol: float) -> None:
    if abs(computed - published) > tol:
        raise RuntimeError(f"{name}: snapshot {computed} disagrees with release {published}")


def parse_november(html: str) -> dict:
    text = collapse(html)
    if "Personal Income and Outlays, November 2026" not in text:
        raise RuntimeError("BEA page is not the November 2026 personal income release")
    if "Medicare Improvement Fund premium rebate" not in text:
        raise RuntimeError("November release does not name the Medicare Improvement Fund premium rebate")
    if "one-time payments" not in text:
        raise RuntimeError("November release does not call the October rebate payments one-time")
    embargo = re.search(
        r"8:30 a\.m\. EST, Wednesday, ([A-Za-z]+ \d{1,2}, \d{4})",
        text,
    )
    if not embargo:
        raise RuntimeError("November release is missing the embargo date")
    released = datetime.strptime(embargo.group(1), "%B %d, %Y")

    def grab(pattern: str, label: str) -> float:
        match = re.search(pattern, text)
        if not match:
            raise RuntimeError(f"November release is missing {label}")
        return float(match.group(1).replace(",", ""))

    parsed = {
        "release_on": released,
        "pi_dol": grab(r"Personal income increased \$([0-9.]+) billion", "PI dollar change"),
        "pi_mom": grab(r"Personal income increased \$[0-9.]+ billion \(([0-9.]+) percent", "PI month rate"),
        "dpi_dol": grab(r"Disposable personal income \(DPI\).*?increased \$([0-9.]+) billion", "DPI dollar change"),
        "dpi_mom": grab(r"increased \$[0-9.]+ billion \(([0-9.]+) percent\), and personal consumption", "DPI month rate"),
        "pce_dol": grab(r"personal consumption expenditures \(PCE\) increased \$([0-9.]+) billion", "PCE dollar change"),
        "pce_mom": grab(r"PCE\) increased \$[0-9.]+ billion \(([0-9.]+) percent\)", "PCE month rate"),
        "outlays_dol": grab(r"Personal outlays.*?increased \$([0-9.]+) billion in November", "outlays dollar change"),
        "saving_rate": grab(r"personal saving rate.*?was ([0-9.]+) percent", "saving rate"),
        "real_pce_dol": grab(r"Real PCE increased \$([0-9.]+) billion", "real PCE dollar change"),
        "real_pce_mom": grab(r"Real PCE increased \$[0-9.]+ billion \( ?([0-9.]+) percent", "real PCE month rate"),
        "pce_price_mom": grab(
            r"From the preceding month, the PCE price index for November increased ([0-9.]+) percent",
            "PCE price month",
        ),
        "core_price_mom": grab(
            r"From the preceding month, the PCE price index for November increased [0-9.]+ percent\s*\.\s*Excluding food and energy, the PCE price index increased ([0-9.]+) percent",
            "core PCE month",
        ),
        "pce_price_yoy": grab(
            r"From the same month one year ago, the PCE price index for November increased ([0-9.]+) percent",
            "PCE price year",
        ),
        "core_price_yoy": grab(
            r"Excluding food and energy, the PCE price index increased ([0-9.]+) percent from one year ago",
            "core PCE year",
        ),
        "goods_dol": grab(r"increases of \$([0-9.]+) billion in spending on goods", "goods dollar change"),
        "services_dol": grab(r"and \$([0-9.]+) billion in spending on services", "services dollar change"),
    }
    saving_trn = re.search(r"Personal saving was \$([0-9.]+) trillion", text)
    if not saving_trn:
        raise RuntimeError("November release is missing the personal saving level")
    parsed["saving_trn"] = float(saving_trn.group(1))
    october = re.search(
        r"Current-dollar personal income\s+(-?[0-9.]+)\s+(-?[0-9.]+).*?"
        r"Current-dollar DPI\s+(-?[0-9.]+)\s+(-?[0-9.]+).*?"
        r"Real DPI\s+(-?[0-9.]+)\s+(-?[0-9.]+).*?"
        r"Current-dollar PCE\s+(-?[0-9.]+)\s+(-?[0-9.]+).*?"
        r"Real PCE\s+(-?[0-9.]+)\s+(-?[0-9.]+).*?"
        r"PCE price index\s+(-?[0-9.]+)\s+(-?[0-9.]+).*?"
        r"PCE price index excluding food and energy\s+(-?[0-9.]+)\s+(-?[0-9.]+)",
        text,
    )
    if not october:
        raise RuntimeError("November release table of month rates is missing")
    parsed["oct_pi_mom"] = float(october.group(1))
    parsed["nov_pi_mom_table"] = float(october.group(2))
    parsed["oct_dpi_mom"] = float(october.group(3))
    parsed["oct_real_dpi_mom"] = float(october.group(5))
    parsed["nov_real_dpi_mom"] = float(october.group(6))
    parsed["oct_pce_mom"] = float(october.group(7))
    parsed["oct_real_pce_mom"] = float(october.group(9))
    parsed["oct_price_mom"] = float(october.group(11))
    parsed["oct_core_mom"] = float(october.group(13))
    return parsed


def parse_october(html: str) -> dict:
    text = collapse(html)
    if "Personal Income and Outlays, October 2026" not in text:
        raise RuntimeError("BEA page is not the October 2026 personal income release")
    if "Medicare Improvement Fund premium rebate" not in text:
        raise RuntimeError("October release does not name the Medicare Improvement Fund premium rebate")
    rate = re.search(r"personal saving rate.*?was ([0-9.]+) percent", text)
    if not rate:
        raise RuntimeError("October release is missing the saving rate")
    pi = re.search(r"Personal income increased \$([0-9.]+) billion \(([0-9.]+) percent", text)
    if not pi:
        raise RuntimeError("October release is missing the personal income print")
    embargo = re.search(
        r"8:30 a\.m\. EST, Wednesday, ([A-Za-z]+ \d{1,2}, \d{4})",
        text,
    )
    if not embargo:
        raise RuntimeError("October release is missing the embargo date")
    released = datetime.strptime(embargo.group(1), "%B %d, %Y")
    return {
        "saving_rate": float(rate.group(1)),
        "pi_dol": float(pi.group(1)),
        "pi_mom": float(pi.group(2)),
        "release_on": released,
        "release_date": us_date(released),
        "release_label": f"{released.strftime('%B')} {released.day}",
    }


def hist_xlsx_has_no_rebate_dollar(path: Path) -> None:
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        blob = b" ".join(archive.read(name) for name in names if name.endswith((".xml", ".rels")))
    text = blob.decode("utf-8", "replace").lower()
    if "medicare" in text or "rebate" in text:
        raise RuntimeError("Historical comparison workbook unexpectedly mentions the rebate")
    if "personal saving rate" not in text:
        raise RuntimeError("Historical comparison workbook is missing the saving rate label")


def yoy_pct(monthly: pd.DataFrame, column: str, stamp: pd.Timestamp) -> float:
    return at(monthly, f"{column}_yoy", stamp)


def dol_chg(monthly: pd.DataFrame, column: str, stamp: pd.Timestamp) -> float:
    return at(monthly, f"{column}_yoy_dol", stamp)


def main() -> None:
    STATS_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    monthly = pd.read_csv(CLEAN_DIR / "monthly.csv", index_col="date", parse_dates=True)
    nov_html = (RAW_DIR / "bea_pio_nov2026.html").read_text(encoding="utf-8", errors="replace")
    oct_html = (RAW_DIR / "bea_pio_oct2026.html").read_text(encoding="utf-8", errors="replace")
    sources = json.loads((RAW_DIR / "sources.json").read_text(encoding="utf-8"))
    parsed = parse_november(nov_html)
    october_release = parse_october(oct_html)
    hist_xlsx_has_no_rebate_dollar(RAW_DIR / "bea_pio_nov2026_hist.xlsx")
    if "cms.gov/newsroom/fact-sheets/medicare-improvement-fund-premium-rebate" not in nov_html:
        raise RuntimeError("November BEA release does not link the CMS rebate FAQ")

    require_close("PI dollar", at(monthly, "pi_mom_dol", NOV), parsed["pi_dol"], 0.15)
    require_close("DPI dollar", at(monthly, "dpi_mom_dol", NOV), parsed["dpi_dol"], 0.15)
    require_close("PCE dollar", at(monthly, "pce_mom_dol", NOV), parsed["pce_dol"], 0.15)
    require_close("outlays dollar", at(monthly, "outlays_mom_dol", NOV), parsed["outlays_dol"], 0.15)
    require_close("real PCE dollar", at(monthly, "pce_real_mom_dol", NOV), parsed["real_pce_dol"], 0.15)
    require_close("saving rate", at(monthly, "saving_rate", NOV), parsed["saving_rate"], 0.05)
    require_close("saving level", at(monthly, "saving", NOV) / 1000.0, parsed["saving_trn"], 0.015)
    require_close("PI month", rh(at(monthly, "pi_mom", NOV), "0.1"), parsed["pi_mom"], 0.05)
    require_close("DPI month", rh(at(monthly, "dpi_mom", NOV), "0.1"), parsed["dpi_mom"], 0.05)
    require_close("PCE month", rh(at(monthly, "pce_mom", NOV), "0.1"), parsed["pce_mom"], 0.05)
    require_close("real PCE month", rh(at(monthly, "pce_real_mom", NOV), "0.1"), parsed["real_pce_mom"], 0.05)
    require_close("real DPI month", rh(at(monthly, "dpi_real_mom", NOV), "0.1"), parsed["nov_real_dpi_mom"], 0.05)
    require_close("PCE price month", rh(at(monthly, "pce_price_mom", NOV), "0.1"), parsed["pce_price_mom"], 0.05)
    require_close("core price month", rh(at(monthly, "core_pce_price_mom", NOV), "0.1"), parsed["core_price_mom"], 0.05)
    require_close("PCE price year", rh(yoy_pct(monthly, "pce_price", NOV), "0.1"), parsed["pce_price_yoy"], 0.05)
    require_close("core price year", rh(yoy_pct(monthly, "core_pce_price", NOV), "0.1"), parsed["core_price_yoy"], 0.05)
    require_close("October PI month", rh(at(monthly, "pi_mom", OCT), "0.1"), parsed["oct_pi_mom"], 0.05)
    require_close("October PCE month", rh(at(monthly, "pce_mom", OCT), "0.1"), parsed["oct_pce_mom"], 0.05)
    require_close("October real PCE month", rh(at(monthly, "pce_real_mom", OCT), "0.1"), parsed["oct_real_pce_mom"], 0.05)
    require_close("goods dollar", at(monthly, "pce_goods_mom_dol", NOV), parsed["goods_dol"], 0.15)
    require_close("services dollar", at(monthly, "pce_services_mom_dol", NOV), parsed["services_dol"], 0.15)

    # Identity checks on November levels. Rounding of published tenths can
    # leave a 0.1 billion residual.
    pi = at(monthly, "pi", NOV)
    dpi = at(monthly, "dpi", NOV)
    recon_pi = (
        at(monthly, "compensation", NOV)
        + at(monthly, "proprietors", NOV)
        + at(monthly, "rental", NOV)
        + at(monthly, "interest_income", NOV)
        + at(monthly, "dividends", NOV)
        + at(monthly, "transfers", NOV)
        - at(monthly, "contributions", NOV)
    )
    require_close("PI identity", recon_pi, pi, 0.2)
    require_close("DPI identity", pi - at(monthly, "taxes", NOV), dpi, 0.2)
    require_close(
        "outlays identity",
        at(monthly, "pce", NOV) + at(monthly, "interest_payments", NOV) + at(monthly, "transfer_payments", NOV),
        at(monthly, "outlays", NOV),
        0.2,
    )
    require_close("saving identity", dpi - at(monthly, "outlays", NOV), at(monthly, "saving", NOV), 0.2)

    d_pce = dol_chg(monthly, "pce", NOV)
    d_wages = dol_chg(monthly, "wages", NOV)
    d_supp = at(monthly, "supplements", NOV) - at(monthly, "supplements", NOV_2025)
    d_prop = dol_chg(monthly, "proprietors", NOV)
    d_rent = dol_chg(monthly, "rental", NOV)
    d_int = dol_chg(monthly, "interest_income", NOV)
    d_div = dol_chg(monthly, "dividends", NOV)
    d_gsb = dol_chg(monthly, "gov_benefits", NOV)
    d_oth_tr = at(monthly, "other_transfers", NOV) - at(monthly, "other_transfers", NOV_2025)
    d_contrib = dol_chg(monthly, "contributions", NOV)
    d_tax = dol_chg(monthly, "taxes", NOV)
    d_save = dol_chg(monthly, "saving", NOV)
    d_pip = dol_chg(monthly, "interest_payments", NOV)
    d_ptp = dol_chg(monthly, "transfer_payments", NOV)
    funding_rhs = (
        d_wages + d_supp + d_prop + d_rent + d_int + d_div + d_gsb + d_oth_tr
        - d_contrib - d_tax - d_save - d_pip - d_ptp
    )
    require_close("12-month PCE funding identity", funding_rhs, d_pce, 0.4)

    # Other market income is non-transfer market income, net of taxes and
    # contributions. Transfer receipts stay in their own bucket: PCTR equals
    # government social benefits plus other transfer receipts.
    other_market = d_supp + d_prop + d_rent + d_div - d_contrib - d_tax
    d_transfers = d_gsb + d_oth_tr
    saving_support = -d_save
    payments_drag = -(d_pip + d_ptp)
    grouped = d_wages + d_int + d_transfers + other_market + saving_support + payments_drag
    require_close("grouped funding identity", grouped, d_pce, 0.4)
    require_close("transfer receipts equal benefits plus other transfers", d_transfers, dol_chg(monthly, "transfers", NOV), 0.2)

    fetched = datetime.strptime(sources["fetched_at"], "%Y-%m-%dT%H:%M:%SZ")
    release_on = parsed["release_on"]

    real_pce_yoy = rh(yoy_pct(monthly, "pce_real", NOV), "0.1")
    real_ex_yoy = rh(yoy_pct(monthly, "pi_real_ex_transfers", NOV), "0.1")
    real_dpi_yoy = rh(yoy_pct(monthly, "dpi_real", NOV), "0.1")
    save_now = rh(at(monthly, "saving_rate", NOV), "0.1")
    save_year_ago = rh(at(monthly, "saving_rate", NOV_2025), "0.1")
    save_oct_now = rh(at(monthly, "saving_rate", OCT), "0.1")

    stats = {
        "latest_month": month_label(NOV),
        "prior_month": month_label(OCT),
        "september_month": month_label(SEP),
        "july_month": month_label(JUL),
        "year_ago_month": month_label(NOV_2025),
        "january_month": month_label(pd.Timestamp("2026-01-01")),
        "chart_start_month": month_label(pd.Timestamp("2024-01-01")),
        "real_gap_fig_alt": (
            "Three lines of twelve-month rates from "
            f"{month_label(pd.Timestamp('2024-01-01'))} through {month_label(NOV)}. "
            "Real PCE ends above real disposable income. "
            "Real income excluding transfers ends lowest of the three."
        ),
        "funding_fig_alt": (
            "Horizontal bars of twelve-month dollar changes from "
            f"{month_label(NOV_2025)} to {month_label(NOV)}. "
            "Wages are the longest positive bar. "
            "Interest and transfer payments are a short bar to the left of zero."
        ),
        "rebate_fig_alt": (
            "Paired bars for month changes from "
            f"{month_label(pd.Timestamp('2026-01-01'))} through {month_label(NOV)}. "
            f"Other social benefits spike in {month_label(OCT)} and drop in {month_label(NOV)}. "
            "Medicare bars stay near the same positive height each month."
        ),
        "saving_fig_alt": (
            "A line of the personal saving rate from "
            f"{month_label(pd.Timestamp('2024-01-01'))} through {month_label(NOV)}. "
            f"The line ends lower than the {month_label(NOV_2025)} point. "
            f"An open circle marks {month_label(OCT)}."
        ),
        "release_date": us_date(release_on),
        "release_time": "8:30 a.m. ET",
        "october_release_date": october_release["release_date"],
        "october_release_label": october_release["release_label"],
        "data_current_as_of": us_date(fetched),
        "release_note": (
            f"{month_label(NOV)} personal income and outlays were released at 8:30 a.m. ET on {us_date(release_on)}. "
            "BEA updated estimates for July through October. The personal saving rate is frequently revised."
        ),
        "real_pce_yoy": real_pce_yoy,
        "real_pce_yoy_hundredths": rh(yoy_pct(monthly, "pce_real", NOV), "0.01"),
        "real_ex_transfer_yoy": real_ex_yoy,
        "real_ex_transfer_yoy_hundredths": rh(yoy_pct(monthly, "pi_real_ex_transfers", NOV), "0.01"),
        "real_dpi_yoy": real_dpi_yoy,
        "real_gap_pp": rh(real_pce_yoy - real_ex_yoy, "0.1"),
        "saving_rate": save_now,
        "saving_rate_year_ago": save_year_ago,
        "saving_rate_drop_pp": rh(save_year_ago - save_now, "0.1"),
        "saving_rate_oct": save_oct_now,
        "saving_rate_oct_first": october_release["saving_rate"],
        "saving_rate_sep": rh(at(monthly, "saving_rate", SEP), "0.1"),
        "saving_rate_jul": rh(at(monthly, "saving_rate", JUL), "0.1"),
        "pce_yoy": rh(yoy_pct(monthly, "pce", NOV), "0.1"),
        "pi_yoy": rh(yoy_pct(monthly, "pi", NOV), "0.1"),
        "dpi_yoy": rh(yoy_pct(monthly, "dpi", NOV), "0.1"),
        "wages_yoy": rh(yoy_pct(monthly, "wages", NOV), "0.1"),
        "interest_income_yoy": rh(yoy_pct(monthly, "interest_income", NOV), "0.1"),
        "gov_benefits_yoy": rh(yoy_pct(monthly, "gov_benefits", NOV), "0.1"),
        "transfers_yoy": rh(yoy_pct(monthly, "transfers", NOV), "0.1"),
        "other_benefits_yoy": rh(yoy_pct(monthly, "other_benefits", NOV), "0.1"),
        "medicare_yoy": rh(yoy_pct(monthly, "medicare", NOV), "0.1"),
        "pce_price_yoy": parsed["pce_price_yoy"],
        "core_price_yoy": parsed["core_price_yoy"],
        "pce_price_mom": parsed["pce_price_mom"],
        "core_price_mom": parsed["core_price_mom"],
        "pi_mom": parsed["pi_mom"],
        "dpi_mom": parsed["dpi_mom"],
        "pce_mom": parsed["pce_mom"],
        "real_pce_mom": parsed["real_pce_mom"],
        "real_dpi_mom": parsed["nov_real_dpi_mom"],
        "oct_pi_mom": parsed["oct_pi_mom"],
        "oct_pce_mom": parsed["oct_pce_mom"],
        "oct_real_pce_mom": parsed["oct_real_pce_mom"],
        "oct_real_dpi_mom": parsed["oct_real_dpi_mom"],
        "pi_dol": parsed["pi_dol"],
        "dpi_dol": parsed["dpi_dol"],
        "pce_dol": parsed["pce_dol"],
        "outlays_dol": parsed["outlays_dol"],
        "real_pce_dol": parsed["real_pce_dol"],
        "goods_dol": parsed["goods_dol"],
        "services_dol": parsed["services_dol"],
        "saving_trn": parsed["saving_trn"],
        "saving_dol": rh(at(monthly, "saving", NOV), "0.1"),
        "saving_year_ago_dol": rh(at(monthly, "saving", NOV_2025), "0.1"),
        "pce_12m_dol": rh(d_pce, "0.1"),
        "wages_12m_dol": rh(d_wages, "0.1"),
        "interest_12m_dol": rh(d_int, "0.1"),
        "gov_benefits_12m_dol": rh(d_gsb, "0.1"),
        "other_transfers_12m_dol": rh(d_oth_tr, "0.1"),
        "transfers_12m_dol": rh(d_transfers, "0.1"),
        "other_market_12m_dol": rh(other_market, "0.1"),
        "saving_support_12m_dol": rh(saving_support, "0.1"),
        "payments_drag_12m_dol": rh(payments_drag, "0.1"),
        "supplements_12m_dol": rh(d_supp, "0.1"),
        "proprietors_12m_dol": rh(d_prop, "0.1"),
        "rental_12m_dol": rh(d_rent, "0.1"),
        "dividends_12m_dol": rh(d_div, "0.1"),
        "taxes_12m_dol": rh(d_tax, "0.1"),
        "contributions_12m_dol": rh(d_contrib, "0.1"),
        "interest_payments_12m_dol": rh(d_pip, "0.1"),
        "pi_12m_dol": rh(dol_chg(monthly, "pi", NOV), "0.1"),
        "dpi_12m_dol": rh(dol_chg(monthly, "dpi", NOV), "0.1"),
        "saving_12m_dol": rh(d_save, "0.1"),
        "wages_share_of_pce": rh(d_wages / d_pce * 100.0, "0.1"),
        "interest_share_of_pce": rh(d_int / d_pce * 100.0, "0.1"),
        "benefits_share_of_pce": rh(d_gsb / d_pce * 100.0, "0.1"),
        "transfers_share_of_pce": rh(d_transfers / d_pce * 100.0, "0.1"),
        "saving_share_of_pce": rh(saving_support / d_pce * 100.0, "0.1"),
        "other_benefits_oct_dol": rh(at(monthly, "other_benefits_mom_dol", OCT), "0.1"),
        "other_benefits_nov_dol": rh(at(monthly, "other_benefits_mom_dol", NOV), "0.1"),
        "gov_benefits_oct_dol": rh(at(monthly, "gov_benefits_mom_dol", OCT), "0.1"),
        "gov_benefits_nov_dol": rh(at(monthly, "gov_benefits_mom_dol", NOV), "0.1"),
        "medicare_oct_dol": rh(at(monthly, "medicare_mom_dol", OCT), "0.1"),
        "medicare_nov_dol": rh(at(monthly, "medicare_mom_dol", NOV), "0.1"),
        "transfers_oct_dol": rh(at(monthly, "transfers_mom_dol", OCT), "0.1"),
        "transfers_nov_dol": rh(at(monthly, "transfers_mom_dol", NOV), "0.1"),
        "transfer_payments_nov_dol": rh(at(monthly, "transfer_payments_mom_dol", NOV), "0.1"),
        "pctr_nov_dol": rh(at(monthly, "transfers_mom_dol", NOV), "0.1"),
        "october_release_pi_dol": october_release["pi_dol"],
        "october_release_pi_mom": october_release["pi_mom"],
        "real_pce_level": rh(at(monthly, "pce_real", NOV), "0.1"),
        "real_ex_level": rh(at(monthly, "pi_real_ex_transfers", NOV), "0.1"),
        "funding_residual_dol": rh(d_pce - grouped, "0.1"),
    }

    (STATS_DIR / "summary_stats.json").write_text(
        json.dumps(stats, indent=2) + "\n", encoding="utf-8"
    )
    log = [
        "# Pipeline log",
        "",
        f"Fetched {sources['fetched_at']}. Release page checked out as November 2026 Personal Income and Outlays.",
        "November dollar changes and published month and year rates matched the BEA release within rounding.",
        "The 12-month change in PCE equals the income identity: wages, interest income, personal current transfer receipts, other market income net of taxes and contributions, lower saving, and the change in interest payments and personal transfer payments. Government social benefits account for almost all of the rise in transfer receipts.",
        "BEA names one-time October payments associated with the Medicare Improvement Fund premium rebate and does not publish a dollar amount. The historical comparison workbook does not mention the rebate. The FAQ linked from the release is the CMS page.",
        f"October saving rate in the {october_release['release_label']} release was {october_release['saving_rate']}%. The current snapshot has {save_oct_now}%.",
        f"FRED source: {sources.get('fred_source')}.",
        "",
    ]
    (LOG_DIR / "pipeline_log.md").write_text("\n".join(log), encoding="utf-8")
    print(json.dumps({key: stats[key] for key in [
        "real_pce_yoy", "real_ex_transfer_yoy", "real_dpi_yoy", "real_gap_pp",
        "saving_rate", "saving_rate_year_ago", "saving_rate_drop_pp",
        "saving_rate_oct", "saving_rate_oct_first",
        "pce_12m_dol", "wages_12m_dol", "interest_12m_dol", "gov_benefits_12m_dol",
        "other_transfers_12m_dol", "transfers_12m_dol",
        "other_market_12m_dol", "saving_support_12m_dol", "payments_drag_12m_dol",
        "other_benefits_oct_dol", "other_benefits_nov_dol",
        "pce_price_yoy", "core_price_yoy", "funding_residual_dol",
    ]}, indent=2))


if __name__ == "__main__":
    main()
