"""
02_clean_data.py
================
STEP 2 of the data pipeline.

Reads data/raw/ and writes data/clean/. No chart is drawn here. The rates
below are what the charts and the stats file both use, so a figure label
and a sentence cannot drift apart.

Month changes use seasonally adjusted indexes. Year rates use indexes that
are not seasonally adjusted. October 2025 is a published gap (the 2025
lapse in appropriations). That month stays NaN. shift() then leaves the
next month's change blank too. Do not fill it.

A contribution is the October relative importance times that component's
unrounded seasonally adjusted month change. It is an accounting split of
the November month, not a second official BLS table. Energy excluding
gasoline is the energy contribution minus the gasoline contribution, so
the five bars add to food + energy + core.
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pandas as pd

POST_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = POST_DIR / "data" / "raw"
CLEAN_DIR = POST_DIR / "data" / "clean"

NOV = pd.Timestamp("2026-11-01")
OCT = pd.Timestamp("2026-10-01")
SEP = pd.Timestamp("2026-09-01")


class TableParser(HTMLParser):
    """Collect text tables. Empty cells stay empty so a blank dot is a blank."""

    def __init__(self) -> None:
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._in_table = False
        self._in_cell = False
        self._row: list[str] | None = None
        self._cell: list[str] = []
        self._rows: list[list[str]] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag == "table":
            self._in_table = True
            self._rows = []
        elif self._in_table and tag == "tr":
            self._row = []
        elif self._in_table and tag in ("td", "th"):
            self._cell = []
            self._in_cell = True

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._in_cell:
            text = re.sub(r"\s+", " ", "".join(self._cell)).strip()
            text = text.replace("\xa0", "").replace("–", "-").replace("—", "-")
            self._row.append(text)
            self._in_cell = False
        elif tag == "tr" and self._row is not None:
            if any(self._row):
                self._rows.append(self._row)
            self._row = None
        elif tag == "table" and self._in_table:
            self.tables.append(self._rows)
            self._in_table = False

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._cell.append(data)


def read_html(name: str) -> str:
    return (RAW_DIR / name).read_text(encoding="utf-8", errors="replace")


def tables_of(name: str) -> list[list[list[str]]]:
    parser = TableParser()
    parser.feed(read_html(name))
    return parser.tables


def percent_change(level: pd.Series, periods: int) -> pd.Series:
    """Index percent change. A missing level stays missing. Do not interpolate."""
    previous = level.shift(periods)
    change = (level / previous - 1.0) * 100.0
    change = change.where(level.notna() & previous.notna())
    return change


def build_cpi() -> pd.DataFrame:
    raw = pd.read_csv(RAW_DIR / "bls_cpi_indexes.csv", index_col="date", parse_dates=True)
    raw = raw.sort_index()
    # Keep every month, including the October 2025 hole, so the axis does not skip.
    full = pd.date_range(raw.index.min(), raw.index.max(), freq="MS")
    raw = raw.reindex(full)
    raw.index.name = "date"
    out = pd.DataFrame(index=raw.index)
    out.index.name = "date"
    for column in raw.columns:
        out[column] = raw[column]
        kind = "sa" if column.endswith("_sa") else "nsa"
        stem = column[: -len(kind) - 1]
        if kind == "sa":
            out[f"{stem}_mom"] = percent_change(raw[column], 1)
            out[f"{stem}_ann3"] = ((raw[column] / raw[column].shift(3)) ** 4 - 1.0) * 100.0
            out[f"{stem}_ann3"] = out[f"{stem}_ann3"].where(
                raw[column].notna() & raw[column].shift(3).notna()
            )
        else:
            out[f"{stem}_yoy"] = percent_change(raw[column], 12)
            # The unadjusted month is the row a year rate would subtract.
            # It is not the seasonally adjusted print in the news release.
            out[f"{stem}_nsa_mom"] = percent_change(raw[column], 1)
    if out.loc[NOV, "headline_sa"] != out.loc[NOV, "headline_sa"]:
        raise RuntimeError("November headline index disappeared in cleaning")
    # The year-rate hole is October 2026, because October 2025 was not published.
    if pd.notna(out.loc[pd.Timestamp("2026-10-01"), "headline_yoy"]):
        raise RuntimeError("October 2026 headline year rate should be missing")
    if pd.isna(out.loc[NOV, "headline_yoy"]):
        raise RuntimeError("November headline year rate should exist")
    out.to_csv(CLEAN_DIR / "cpi_monthly.csv")
    return out


def parse_table1_rows() -> pd.DataFrame:
    html = read_html("bls_cpi_table1.html")
    # Labels can contain a footnote link inside the <p>, so capture through
    # </p> and then drop the tags. A [^<]+ pattern skipped owners' equivalent rent.
    found = re.findall(
        r'<p class="sub\d+">(.*?)</p></th>\s*((?:<td[^>]*>.*?</td>\s*)+)',
        html,
        flags=re.S,
    )
    rows = []
    for label, cells in found:
        label = re.sub(r"<[^>]+>", "", label)
        label = re.sub(r"\s+", " ", label).strip()
        values = re.findall(r'class="datavalue">([^<]*)', cells)
        if len(values) < 9:
            continue
        rows.append(
            {
                "component": label,
                "weight": _num(values[0]),
                "nsa_nov_2025": _num(values[1]),
                "nsa_oct_2026": _num(values[2]),
                "nsa_nov_2026": _num(values[3]),
                "yoy": _num(values[4]),
                "nsa_mom": _num(values[5]),
                "sa_sep": _num(values[6]),
                "sa_oct": _num(values[7]),
                "sa_nov": _num(values[8]),
            }
        )
    frame = pd.DataFrame(rows).set_index("component")
    if frame.empty:
        raise RuntimeError("Table 1 parser found no rows")
    frame.to_csv(CLEAN_DIR / "bls_table1.csv")
    return frame


def _span(text: str) -> tuple[float, float]:
    """A SEP range cell is 'low-high' or a single number."""
    text = text.replace("–", "-").replace("—", "-").strip()
    if "-" not in text:
        value = float(text)
        return value, value
    low, high = text.split("-", 1)
    return float(low), float(high)


def _num(text: str) -> float:
    text = text.strip().replace(",", "")
    if text in ("", "-", "–"):
        return float("nan")
    return float(text)


def build_contributions(cpi: pd.DataFrame, table1: pd.DataFrame) -> pd.DataFrame:
    """Weight times the unrounded SA month change. Gasoline is inside energy."""
    specs = [
        ("Food", "food", "Food"),
        ("Energy", "energy", "Energy"),
        ("Gasoline", "gasoline", "Gasoline (all types)"),
        ("Core", "core", "All items less food and energy"),
        ("Core goods", "core_goods", "Commodities less food and energy commodities"),
        ("Services less energy", "services", "Services less energy services"),
        ("Shelter", "shelter", "Shelter"),
    ]
    rows = []
    for label, stem, table_name in specs:
        weight = float(table1.loc[table_name, "weight"])
        mom = float(cpi.loc[NOV, f"{stem}_mom"])
        rows.append(
            {
                "component": label,
                "stem": stem,
                "weight": weight,
                "mom": mom,
                "contribution_pp": weight / 100.0 * mom,
                "in_partition": label not in ("Energy", "Shelter", "Core"),
            }
        )
    frame = pd.DataFrame(rows)
    gasoline = float(frame.loc[frame["component"] == "Gasoline", "contribution_pp"].iloc[0])
    energy = float(frame.loc[frame["component"] == "Energy", "contribution_pp"].iloc[0])
    other = {
        "component": "Other energy",
        "stem": "other_energy",
        "weight": float("nan"),
        "mom": float("nan"),
        "contribution_pp": energy - gasoline,
        "in_partition": True,
    }
    frame = pd.concat([frame, pd.DataFrame([other])], ignore_index=True)
    frame.to_csv(CLEAN_DIR / "contributions.csv", index=False)
    return frame


def build_sep() -> tuple[pd.DataFrame, pd.DataFrame]:
    parsed = tables_of("fomc_sep.html")
    median_table = None
    dot_table = None
    for table in parsed:
        header = " ".join(table[0]) if table else ""
        if header.startswith("Variable") and median_table is None:
            median_table = table
        if "Midpoint of target range" in header and dot_table is None:
            dot_table = table
    if median_table is None or dot_table is None:
        raise RuntimeError("SEP page is missing the median table or the dot table")

    horizons = ["2026", "2027", "2028", "2029", "Longer run"]
    # Row layout: variable name, then five median cells, then ranges we do not use.
    wanted = {
        "Change in real GDP": "gdp",
        "Unemployment rate": "unrate",
        "PCE inflation": "pce",
        "Core PCE inflation4": "core_pce",
        "Federal funds rate": "funds",
    }
    records = []
    pending = None
    for row in median_table[2:]:
        label = row[0]
        key = wanted.get(label)
        if key:
            pending = (key, "December")
            values = row[1:6]
            # Range columns follow five medians and five central-tendency cells.
            # 2027 is the second range cell.
            range_2027 = row[12] if len(row) > 12 else ""
        elif label == "September projection" and pending:
            pending = (pending[0], "September")
            values = row[1:6]
            range_2027 = row[12] if len(row) > 12 else ""
        else:
            continue
        if len(values) < 5:
            raise RuntimeError(f"SEP median row is short: {row}")
        for horizon, value in zip(horizons, values):
            record = {
                "meeting": pending[1],
                "variable": pending[0],
                "horizon": horizon,
                "median": float(value) if value not in ("", "-") else float("nan"),
                "range_low": float("nan"),
                "range_high": float("nan"),
            }
            if pending[0] == "funds" and horizon == "2027" and range_2027:
                record["range_low"], record["range_high"] = _span(range_2027)
            records.append(record)
        if pending[1] == "September":
            pending = None
    medians = pd.DataFrame(records)
    if medians.empty:
        raise RuntimeError("No SEP medians parsed")
    medians.to_csv(CLEAN_DIR / "sep_medians.csv", index=False)

    # Figure 2. A blank cell is zero participants at that eighth.
    dots = []
    for row in dot_table[1:]:
        rate = row[0]
        if not re.fullmatch(r"\d+\.\d+", rate):
            continue
        counts = row[1:6]
        if len(counts) != 5:
            raise RuntimeError(f"Dot row is short: {row}")
        for horizon, count in zip(horizons, counts):
            participants = 0 if count == "" else int(count)
            if participants:
                dots.append(
                    {
                        "horizon": horizon,
                        "rate": float(rate),
                        "participants": participants,
                    }
                )
    dot_frame = pd.DataFrame(dots)
    for horizon, expected in (("2026", 18), ("2027", 18), ("Longer run", 18)):
        total = int(dot_frame.loc[dot_frame["horizon"] == horizon, "participants"].sum())
        if total != expected:
            raise RuntimeError(f"{horizon} dots sum to {total}, expected {expected}")
    dot_frame.to_csv(CLEAN_DIR / "sep_dots.csv", index=False)
    return medians, dot_frame


def build_effr() -> pd.DataFrame:
    payload = json.loads((RAW_DIR / "nyfed_effr.json").read_text(encoding="utf-8"))
    frame = pd.DataFrame(payload["refRates"])
    frame["date"] = pd.to_datetime(frame["effectiveDate"])
    frame = frame.sort_values("date")
    keep = frame.rename(
        columns={
            "percentRate": "effr",
            "targetRateFrom": "target_lower",
            "targetRateTo": "target_upper",
        }
    )[["date", "effr", "target_lower", "target_upper"]]
    keep.to_csv(CLEAN_DIR / "effr.csv", index=False)
    return keep


def build_median_cpi() -> pd.DataFrame:
    frame = pd.read_csv(RAW_DIR / "cleveland_median_cpi.csv")
    frame.columns = [column.strip() for column in frame.columns]
    frame["date"] = pd.to_datetime(frame["date"])
    frame = frame.dropna(subset=["date"]).sort_values("date")
    # The file stores the month change as a decimal and the annualized rate in percent.
    frame["ann_percent"] = frame["mcpi_ann_monthly_chg"]
    frame["month_percent"] = frame["mcpi_monthly_chg"] * 100.0
    frame.to_csv(CLEAN_DIR / "median_cpi.csv", index=False)
    return frame


def build_payems() -> pd.DataFrame:
    frame = pd.read_csv(RAW_DIR / "bls_payems.csv", index_col="date", parse_dates=True).sort_index()
    frame["payems_chg_thousands"] = frame["payems"].diff()
    frame.to_csv(CLEAN_DIR / "payems.csv")
    return frame


def build_two_month(cpi: pd.DataFrame) -> pd.DataFrame:
    """Unadjusted September-to-November change for 2024, 2025, and 2026.

    October 2025 is missing, so a one-month year-rate step cannot be finished.
    September and November were published in each of these years, so the
    two-month window can. The chart and the stats file both read this table.
    """
    rows = []
    for stem in ("headline", "core", "shelter"):
        column = f"{stem}_nsa"
        for year in (2024, 2025, 2026):
            start = float(cpi.loc[pd.Timestamp(f"{year}-09-01"), column])
            end = float(cpi.loc[pd.Timestamp(f"{year}-11-01"), column])
            if pd.isna(start) or pd.isna(end):
                raise RuntimeError(f"{stem} {year} September or November index is missing")
            rows.append(
                {
                    "stem": stem,
                    "year": year,
                    "change_pct": (end / start - 1.0) * 100.0,
                }
            )
    frame = pd.DataFrame(rows)
    frame.to_csv(CLEAN_DIR / "two_month_nsa.csv", index=False)
    return frame


def main() -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    cpi = build_cpi()
    table1 = parse_table1_rows()
    build_contributions(cpi, table1)
    build_sep()
    build_effr()
    build_median_cpi()
    pay = build_payems()
    build_two_month(cpi)
    change = float(pay.loc[NOV, "payems_chg_thousands"])
    print(f"Cleaned CPI through {cpi.index.max().date()}, payroll change {change:.0f} thousand")


if __name__ == "__main__":
    main()
