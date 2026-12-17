"""
03_compute_stats.py
===================
STEP 3 of the data pipeline. Run after 02_clean_data.py and before
04_visualizations.py.

Writes stats/summary_stats.json. The post reads every cited number from
that file. Dates a reader sees are US month/day strings built here.

Published one-decimal prints are parsed from the BLS news release and
checked against the rounded index changes. If they disagree, the script
stops. The prose reads the rounded index changes, which have matched the
release. Series titles are checked against the BLS catalog pages saved
by 01_fetch_data.py.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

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

# Phrases that must appear in the BLS catalog title for that id.
# Source pages: https://data.bls.gov/timeseries/<id>
TITLE_CHECKS = {
    "WPS0571": "Gasoline",
    "WPS58F": "Fuels and lubricants retailing",
    "WPS3022": "Airline passenger services",
    "WPU3022": "Airline passenger services",
    "WPU401": "Securities brokerage",
    "WPU402": "Portfolio management",
    "WPU11786199": "Printed circuit assemblies",
    "WPS1178": "Electronic components and accessories",
    "WPU1178": "Electronic components and accessories",
}


def rh(value: float, places: str) -> float:
    return float(Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_UP))


def month_label(stamp: pd.Timestamp) -> str:
    """November 2026 prints as November 26. Any other year stays four digits."""
    year = "26" if stamp.year == 2026 else str(stamp.year)
    return f"{stamp.strftime('%B')} {year}"


def us_date(stamp: datetime) -> str:
    return f"{stamp.month}/{stamp.day}/{str(stamp.year)[2:] if stamp.year == 2026 else stamp.year}"


def collapse(text: str) -> str:
    text = text.replace("\xa0", " ")
    text = re.sub(r"-\s*\n\s*", "", text)
    return re.sub(r"\s+", " ", text)


def row_values(html: str, label: str) -> tuple[list[str], list[float], bool]:
    """Read the first table row whose label is exactly this string.

    Returns commodity or group codes, the numeric cells, and whether the
    row carries footnote 2 (BLS: not seasonally adjusted).
    """
    pattern = rf'<p class="sub\d">{re.escape(label)}(?=<span|</p>)'
    match = re.search(pattern, html)
    if not match:
        raise RuntimeError(f"Release table has no row named {label!r}")
    tr_end = html.find("</tr>", match.start())
    chunk = html[match.start() : tr_end]
    codes = re.findall(r'class="textvalue">([^<]+)', chunk)
    values = [float(item) for item in re.findall(r'class="datavalue">([^<]+)', chunk)]
    # Footnote 2: seasonal tests found no seasonality, so the cell is not adjusted.
    not_adjusted = bool(re.search(r'ppi_nrtable\d+\.f\.2"', chunk))
    if not values:
        raise RuntimeError(f"Release row {label!r} has no numeric cells")
    return codes, values, not_adjusted


def november_and_year(values: list[float]) -> tuple[float, float]:
    """Table 1 has a weight, then the year rate, then five months.

    Table 2 has the year rate, then five months. The last cell is the
    October-to-November change in either table.
    """
    if len(values) == 7:
        return values[-1], values[1]
    if len(values) == 6:
        return values[-1], values[0]
    raise RuntimeError(f"Unexpected cell count {len(values)}: {values}")


def require_title(titles: dict, bls_id: str, phrase: str) -> None:
    title = titles.get(bls_id, "")
    if phrase not in title:
        raise RuntimeError(f"{bls_id} title {title!r} does not contain {phrase!r}")


def parse_release(html: str) -> dict:
    pres = re.findall(r"<pre[^>]*>(.*?)</pre>", html, flags=re.I | re.S)
    if not pres:
        raise RuntimeError("PPI release has no text block")
    text = collapse(pres[0])
    if "NOVEMBER 2026" not in text and "November 2026" not in text:
        raise RuntimeError("PPI release text is not the November 2026 release")
    embargo = re.search(
        r"8:30 a\.m\. \(ET\) [A-Za-z]+, ([A-Za-z]+ \d{1,2}, \d{4})",
        text,
    )
    if not embargo:
        raise RuntimeError("PPI release is missing the embargo date")
    released = datetime.strptime(embargo.group(1), "%B %d, %Y")

    goods_floor = re.search(
        r"Over (\d+) percent of the November decrease in the index for final demand goods",
        text,
    )
    services_floor = re.search(
        r"Over (\d+) percent of the November increase in prices for final demand services",
        text,
    )
    assemblies = re.search(
        r"printed circuit assemblies, boards, modules, and modems rose ([\d.]+) percent",
        text,
    )
    if not goods_floor or not services_floor or not assemblies:
        raise RuntimeError("PPI release is missing a gasoline, margin, or assemblies attribution")

    rows = {
        "headline": row_values(html, "Final demand"),
        "goods": row_values(html, "Final demand goods"),
        "foods": row_values(html, "Final demand foods"),
        "energy": row_values(html, "Final demand energy"),
        "core_goods": row_values(html, "Final demand goods less foods and energy"),
        "services": row_values(html, "Final demand services"),
        "trade": row_values(html, "Final demand trade services"),
        "transport": row_values(html, "Final demand transportation and warehousing services"),
        "other_services": row_values(
            html, "Final demand services less trade, transportation, and warehousing"
        ),
        "core": row_values(html, "Final demand less foods, energy, and trade services"),
        "ex_food_energy": row_values(html, "Final demand less foods and energy"),
        "gasoline": row_values(html, "Gasoline"),
        "margin": row_values(html, "Fuels and lubricants retailing"),
        "airline": row_values(html, "Airline passenger services"),
        "broker": row_values(
            html, "Securities brokerage, dealing, investment advice, and related services"
        ),
        "portfolio": row_values(html, "Portfolio management"),
        "components": row_values(html, "Electronic components and accessories"),
    }
    parsed = {}
    for name, (_codes, values, not_adjusted) in rows.items():
        month, year = november_and_year(values)
        parsed[name] = {"mom": month, "yoy": year, "not_adjusted": not_adjusted}
    parsed["release_on"] = released
    parsed["goods_floor"] = int(goods_floor.group(1))
    parsed["services_floor"] = int(services_floor.group(1))
    parsed["assemblies_mom"] = float(assemblies.group(1))
    return parsed


def parse_bea(html: str) -> tuple[str, str, str]:
    """The November 2026 personal income row on the BEA schedule.

    The date cell in that row does not repeat the year. The title in the
    same row says November 2026, and the date is December 23, so the
    release year is 2026. The clock is copied from the row.
    https://www.bea.gov/news/schedule
    """
    marker = "Personal Income and Outlays, November 2026"
    start = html.find(marker)
    if start < 0:
        raise RuntimeError("BEA schedule has no November 2026 personal income row")
    row_start = html.rfind("<tr", 0, start)
    chunk = html[row_start:start]
    date_match = re.search(r'class="release-date">([^<]+)', chunk)
    time_match = re.search(r'class="text-muted">([^<]+)', chunk)
    if not date_match or not time_match:
        raise RuntimeError("BEA personal income row is missing a date or a clock")
    raw_date = date_match.group(1).strip()
    raw_time = time_match.group(1).strip()
    if not raw_date.startswith("December"):
        raise RuntimeError(f"Unexpected BEA date cell: {raw_date}")
    parsed = datetime.strptime(f"{raw_date} 2026", "%B %d %Y")
    clock = raw_time.lower().replace(" ", "")
    if clock != "8:30am":
        raise RuntimeError(f"Unexpected BEA clock: {raw_time}")
    return us_date(parsed), "8:30 a.m.", f"{parsed.strftime('%B')} {parsed.day}"


def repo_root(start: Path) -> Path:
    """Directory that contains _quarto.yml, from a draft or a published post."""
    for folder in (start, *start.parents):
        if (folder / "_quarto.yml").is_file():
            return folder
    raise RuntimeError(f"Could not find _quarto.yml above {start}")


def prior_cpi_labels() -> dict[str, str]:
    """Date of the published November CPI post, read from its front matter.

    Walk to the repo root first. A fixed parents[1] path only works while
    this post sits in posts/drafts/.
    """
    qmd = repo_root(POST_DIR) / "posts" / "2026-12-10-fed-hike-dots-november-cpi" / "index.qmd"
    if not qmd.is_file():
        raise RuntimeError(f"Published CPI post is missing: {qmd}")
    match = re.search(r'^date:\s*"(\d{4}-\d{2}-\d{2})"', qmd.read_text(encoding="utf-8"), re.M)
    if not match:
        raise RuntimeError(f"{qmd} has no date field")
    stamp = datetime.strptime(match.group(1), "%Y-%m-%d")
    return {
        "prior_cpi_post_date": us_date(stamp),
        "prior_cpi_post_label": f"{stamp.strftime('%B')} {stamp.day}",
    }


def check_print(name: str, computed: float, published: float) -> None:
    rounded = rh(computed, "0.1")
    if rounded != published:
        raise RuntimeError(
            f"{name}: index change rounds to {rounded}, release table says {published}"
        )


def at(monthly: pd.DataFrame, column: str, stamp: pd.Timestamp) -> float:
    value = monthly.loc[stamp, column]
    if pd.isna(value):
        raise RuntimeError(f"{column} is blank on {stamp.date()}")
    return float(value)


def main() -> None:
    STATS_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    monthly = pd.read_csv(CLEAN_DIR / "monthly.csv", index_col="date", parse_dates=True)
    html = (RAW_DIR / "bls_ppi_release.html").read_text(encoding="utf-8", errors="replace")
    bea_html = (RAW_DIR / "bea_schedule.html").read_text(encoding="utf-8", errors="replace")
    titles = json.loads((RAW_DIR / "bls_series_titles.json").read_text(encoding="utf-8"))
    sources = json.loads((RAW_DIR / "sources.json").read_text(encoding="utf-8"))
    for bls_id, phrase in TITLE_CHECKS.items():
        require_title(titles, bls_id, phrase)

    parsed = parse_release(html)
    pce_date, pce_time, pce_label = parse_bea(bea_html)
    prior_cpi = prior_cpi_labels()

    # Adjusted prints use the seasonally adjusted index. Brokerage and
    # portfolio management carry footnote 2, so their published month
    # change is the unadjusted index.
    checks = [
        ("headline", "headline_sa_mom", False),
        ("goods", "goods_sa_mom", False),
        ("foods", "foods_sa_mom", False),
        ("energy", "energy_sa_mom", False),
        ("core_goods", "core_goods_sa_mom", False),
        ("services", "services_sa_mom", False),
        ("trade", "trade_sa_mom", False),
        ("transport", "transport_sa_mom", False),
        ("other_services", "other_services_sa_mom", False),
        ("core", "core_sa_mom", False),
        ("ex_food_energy", "ex_food_energy_sa_mom", False),
        ("gasoline", "gasoline_sa_mom", False),
        ("margin", "margin_sa_mom", False),
        ("airline", "airline_sa_mom", False),
        ("broker", "broker_nsa_mom", True),
        ("portfolio", "portfolio_nsa_mom", True),
        ("components", "components_sa_mom", False),
    ]
    for name, column, expect_unadjusted in checks:
        if parsed[name]["not_adjusted"] != expect_unadjusted:
            raise RuntimeError(
                f"{name}: footnote-2 flag is {parsed[name]['not_adjusted']}, expected {expect_unadjusted}"
            )
        check_print(name, at(monthly, column, NOV), parsed[name]["mom"])

    year_checks = [
        ("headline", "headline_nsa_yoy"),
        ("core", "core_nsa_yoy"),
        ("ex_food_energy", "ex_food_energy_nsa_yoy"),
        ("gasoline", "gasoline_nsa_yoy"),
        ("margin", "margin_nsa_yoy"),
        ("airline", "airline_nsa_yoy"),
        ("broker", "broker_nsa_yoy"),
        ("portfolio", "portfolio_nsa_yoy"),
        ("components", "components_nsa_yoy"),
    ]
    for name, column in year_checks:
        check_print(name + " year rate", at(monthly, column, NOV), parsed[name]["yoy"])
    check_print(
        "assemblies",
        at(monthly, "assemblies_nsa_mom", NOV),
        parsed["assemblies_mom"],
    )

    assemblies_2026 = monthly.loc["2026-01-01":"2026-11-01", "assemblies_nsa_mom"].astype(float)
    peak_stamp = assemblies_2026.idxmax()

    headline_yoy = rh(at(monthly, "headline_nsa_yoy", NOV), "0.1")
    headline_yoy_prior = rh(at(monthly, "headline_nsa_yoy", OCT), "0.1")
    core_yoy = rh(at(monthly, "core_nsa_yoy", NOV), "0.1")
    core_yoy_prior = rh(at(monthly, "core_nsa_yoy", OCT), "0.1")
    gasoline_mom = rh(at(monthly, "gasoline_sa_mom", NOV), "0.1")
    pump_mom = rh(at(monthly, "pump_sa_mom", NOV), "0.1")

    fetched = datetime.strptime(sources["fetched_at"], "%Y-%m-%dT%H:%M:%SZ")
    release_on = parsed["release_on"]

    stats = {
        "latest_month": month_label(NOV),
        "prior_month": month_label(OCT),
        "september_month": month_label(SEP),
        "chart_start_month": month_label(pd.Timestamp("2026-01-01")),
        "dropout_month": month_label(NOV_2025),
        "release_date": us_date(release_on),
        "release_time": "8:30 a.m. ET",
        "pce_release_date": pce_date,
        "pce_release_time": pce_time,
        "pce_release_label": pce_label,
        "prior_cpi_post_date": prior_cpi["prior_cpi_post_date"],
        "prior_cpi_post_label": prior_cpi["prior_cpi_post_label"],
        "data_current_as_of": us_date(fetched),
        "release_note": (
            f"November 2026 producer prices were released at 8:30 a.m. ET on {us_date(release_on)}. "
            "Index levels for the latest four months are preliminary."
        ),
        "headline_mom": rh(at(monthly, "headline_sa_mom", NOV), "0.1"),
        "headline_mom_prior": rh(at(monthly, "headline_sa_mom", OCT), "0.1"),
        "headline_yoy": headline_yoy,
        "headline_yoy_prior": headline_yoy_prior,
        "yoy_step_headline": rh(headline_yoy - headline_yoy_prior, "0.1"),
        "headline_nsa_mom": rh(at(monthly, "headline_nsa_mom", NOV), "0.01"),
        "headline_nsa_dropout": rh(at(monthly, "headline_nsa_mom", NOV_2025), "0.01"),
        "goods_mom": rh(at(monthly, "goods_sa_mom", NOV), "0.1"),
        "foods_mom": rh(at(monthly, "foods_sa_mom", NOV), "0.1"),
        "energy_mom": rh(at(monthly, "energy_sa_mom", NOV), "0.1"),
        "core_goods_mom": rh(at(monthly, "core_goods_sa_mom", NOV), "0.1"),
        "services_mom": rh(at(monthly, "services_sa_mom", NOV), "0.1"),
        "services_mom_prior": rh(at(monthly, "services_sa_mom", OCT), "0.1"),
        "trade_mom": rh(at(monthly, "trade_sa_mom", NOV), "0.1"),
        "transport_mom": rh(at(monthly, "transport_sa_mom", NOV), "0.1"),
        "other_services_mom": rh(at(monthly, "other_services_sa_mom", NOV), "0.1"),
        "core_mom": rh(at(monthly, "core_sa_mom", NOV), "0.1"),
        "core_mom_prior": rh(at(monthly, "core_sa_mom", OCT), "0.1"),
        "core_mom_hundredths": rh(at(monthly, "core_sa_mom", NOV), "0.01"),
        "core_mom_prior_hundredths": rh(at(monthly, "core_sa_mom", OCT), "0.01"),
        "core_yoy": core_yoy,
        "core_yoy_prior": core_yoy_prior,
        "core_yoy_hundredths": rh(at(monthly, "core_nsa_yoy", NOV), "0.01"),
        "core_yoy_prior_hundredths": rh(at(monthly, "core_nsa_yoy", OCT), "0.01"),
        "yoy_step_core": rh(core_yoy - core_yoy_prior, "0.1"),
        "core_nsa_mom": rh(at(monthly, "core_nsa_mom", NOV), "0.01"),
        "core_nsa_dropout": rh(at(monthly, "core_nsa_mom", NOV_2025), "0.01"),
        "ex_food_energy_mom": rh(at(monthly, "ex_food_energy_sa_mom", NOV), "0.1"),
        "ex_food_energy_mom_hundredths": rh(at(monthly, "ex_food_energy_sa_mom", NOV), "0.01"),
        "ex_food_energy_yoy": rh(at(monthly, "ex_food_energy_nsa_yoy", NOV), "0.1"),
        "ex_food_energy_yoy_hundredths": rh(at(monthly, "ex_food_energy_nsa_yoy", NOV), "0.01"),
        "gasoline_mom": gasoline_mom,
        "gasoline_mom_prior": rh(at(monthly, "gasoline_sa_mom", OCT), "0.1"),
        "gasoline_mom_sep": rh(at(monthly, "gasoline_sa_mom", SEP), "0.1"),
        "gasoline_yoy": rh(at(monthly, "gasoline_nsa_yoy", NOV), "0.1"),
        "pump_mom": pump_mom,
        "pump_mom_prior": rh(at(monthly, "pump_sa_mom", OCT), "0.1"),
        "pump_yoy": rh(at(monthly, "pump_nsa_yoy", NOV), "0.1"),
        "pump_share_of_gate": rh(abs(pump_mom / gasoline_mom) * 100.0, "0.1"),
        "pump_gap_pp": rh(abs(gasoline_mom) - abs(pump_mom), "0.1"),
        "margin_mom": rh(at(monthly, "margin_sa_mom", NOV), "0.1"),
        "margin_mom_prior": rh(at(monthly, "margin_sa_mom", OCT), "0.1"),
        "margin_mom_sep": rh(at(monthly, "margin_sa_mom", SEP), "0.1"),
        "margin_yoy": rh(at(monthly, "margin_nsa_yoy", NOV), "0.1"),
        "goods_share_floor": parsed["goods_floor"],
        "services_share_floor": parsed["services_floor"],
        "assemblies_mom": rh(at(monthly, "assemblies_nsa_mom", NOV), "0.1"),
        "assemblies_mom_prior": rh(at(monthly, "assemblies_nsa_mom", OCT), "0.1"),
        "assemblies_yoy": rh(at(monthly, "assemblies_nsa_yoy", NOV), "0.1"),
        "assemblies_peak_mom": rh(float(assemblies_2026.max()), "0.1"),
        "assemblies_peak_month": month_label(peak_stamp),
        "components_sa_mom": rh(at(monthly, "components_sa_mom", NOV), "0.1"),
        "components_nsa_mom": rh(at(monthly, "components_nsa_mom", NOV), "0.1"),
        "components_yoy": rh(at(monthly, "components_nsa_yoy", NOV), "0.1"),
        "airline_sa_mom": rh(at(monthly, "airline_sa_mom", NOV), "0.1"),
        "airline_nsa_mom": rh(at(monthly, "airline_nsa_mom", NOV), "0.1"),
        "airline_yoy": rh(at(monthly, "airline_nsa_yoy", NOV), "0.1"),
        "broker_mom": rh(at(monthly, "broker_nsa_mom", NOV), "0.1"),
        "broker_yoy": rh(at(monthly, "broker_nsa_yoy", NOV), "0.1"),
        "portfolio_mom": rh(at(monthly, "portfolio_nsa_mom", NOV), "0.1"),
        "portfolio_yoy": rh(at(monthly, "portfolio_nsa_yoy", NOV), "0.1"),
        "cpi_core_goods_mom": rh(at(monthly, "cpi_core_goods_sa_mom", NOV), "0.1"),
        "assemblies_series": "WPU11786199",
        "airline_series_sa": "WPS3022",
        "airline_series_nsa": "WPU3022",
        "gasoline_series_sa": "WPS0571",
        "margin_series_sa": "WPS58F",
        "broker_series": "WPU401",
        "portfolio_series": "WPU402",
        "components_series_sa": "WPS1178",
        "components_series_nsa": "WPU1178",
    }

    (STATS_DIR / "summary_stats.json").write_text(
        json.dumps(stats, indent=2) + "\n", encoding="utf-8"
    )
    log = [
        "# Pipeline log",
        "",
        f"Fetched {sources['fetched_at']}. Release page checked out as the November 2026 PPI.",
        "Every published one-decimal print used below matched the rounded BLS index change.",
        f"Assemblies series {titles['WPU11786199']}.",
        f"Airline series {titles['WPS3022']}.",
        f"FRED probe: {sources.get('fred_probe', {}).get('status')}.",
        "A FRED download of WPSFD4 did not return a file when this snapshot was locked. The history in the post is the BLS file.",
        "",
    ]
    (LOG_DIR / "pipeline_log.md").write_text("\n".join(log), encoding="utf-8")
    print(json.dumps({key: stats[key] for key in [
        "gasoline_mom", "pump_mom", "pump_share_of_gate", "pump_gap_pp",
        "margin_mom", "margin_mom_sep", "gasoline_mom_sep",
        "assemblies_mom", "assemblies_peak_mom", "assemblies_peak_month", "assemblies_yoy",
        "components_sa_mom", "components_nsa_mom",
        "headline_mom", "core_mom_hundredths", "core_mom_prior_hundredths",
        "ex_food_energy_mom_hundredths", "ex_food_energy_yoy_hundredths", "core_yoy_hundredths",
        "airline_sa_mom", "airline_nsa_mom", "broker_mom", "portfolio_mom",
        "cpi_core_goods_mom", "pce_release_date",
    ]}, indent=2))


if __name__ == "__main__":
    main()
