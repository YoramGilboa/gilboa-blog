"""
01_fetch_data.py
================
STEP 1 of the data pipeline.

Pipeline order
--------------
    python scripts/01_fetch_data.py
    python scripts/02_clean_data.py
    python scripts/04_compute_stats.py

The default command reproduces this post from the committed snapshots. It
checks every file listed in data/raw/sources.json against its
snapshot_sha256 and exits. It does not call FRED and it does not replace
those files. A missing or mismatched hash is an error.

    python scripts/01_fetch_data.py --refresh

--refresh requires FRED_API_KEY and a local copy of the BEA NIPA quarterly
flat file (NipaDataQ.txt, https://apps.bea.gov/national/Release/TXT/NipaDataQ.txt)
passed with --nipa. It writes data/raw/refresh/ only. Promote a refresh to
the committed snapshot with --lock, which rewrites the hashes.

Vintages (FRED realtime_start = realtime_end = vintage date)
------------------------------------------------------------
CES and CPS        2026-12-04  November 2026 Employment Situation
CES prior vintage  2026-11-06  October 2026 Employment Situation (PAYEMS only)
PCE price indexes  2026-11-25  BEA Personal Income and Outlays, October 2026
Fed funds target   2026-12-04  daily, last observation 12/4/2026
NIPA table 1.10    BEA flat file NipaDataQ.txt downloaded 12/3/2026, Q3 2026

Friendly name -> FRED series ID
--------------------------------
payems          PAYEMS          total nonfarm payrolls, thousands
labor_force     CLF16OV         civilian labor force, thousands
employed        CE16OV          household employment, thousands
unrate          UNRATE          unemployment rate, percent
u6rate          U6RATE          U-6 underutilization rate, percent
civpart         CIVPART         labor force participation rate, percent
prime_lfpr      LNS11300060     participation rate, ages 25 to 54, percent
prime_epop      LNS12300060     employment-population ratio, ages 25 to 54
pte_economic    LNS12032194     part time for economic reasons, thousands
ahe             CES0500000003   average hourly earnings, all private, dollars
manufacturing   MANEMP          manufacturing employment, thousands
semis           CES3133440001   semiconductor and electronic components, thousands
financial       USFIRE          financial activities employment, thousands
pce             PCEPI           PCE price index, 2017 = 100
core_pce        PCEPILFE        PCE excluding food and energy, 2017 = 100
fed_upper       DFEDTARU        federal funds target range, upper limit
fed_lower       DFEDTARL        federal funds target range, lower limit

NIPA table 1.10 series codes (millions of dollars, SAAR)
--------------------------------------------------------
A261RC GDI; A4002C compensation of employees, paid; W056RC taxes on
production and imports; A107RC subsidies; W271RC net operating surplus;
W272RC net interest and miscellaneous payments; B029RC business current
transfer payments; A041RC proprietors' income; A048RC rental income;
A445RC corporate profits (domestic industries); A108RC current surplus of
government enterprises; A262RC consumption of fixed capital.

Annual compensation share of GDI: FRED A4002E1A156NBEA (percent, 1929 on).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
from pathlib import Path

import pandas as pd

POST_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = POST_DIR / "data" / "raw"
REFRESH_DIR = RAW_DIR / "refresh"

CES_VINTAGE = "2026-12-04"
CES_PRIOR_VINTAGE = "2026-11-06"
PCE_VINTAGE = "2026-11-25"
OBS_START = "2019-01-01"

MONTHLY = {
    "payems": ("PAYEMS", CES_VINTAGE),
    "labor_force": ("CLF16OV", CES_VINTAGE),
    "employed": ("CE16OV", CES_VINTAGE),
    "unrate": ("UNRATE", CES_VINTAGE),
    "u6rate": ("U6RATE", CES_VINTAGE),
    "civpart": ("CIVPART", CES_VINTAGE),
    "prime_lfpr": ("LNS11300060", CES_VINTAGE),
    "prime_epop": ("LNS12300060", CES_VINTAGE),
    "pte_economic": ("LNS12032194", CES_VINTAGE),
    "ahe": ("CES0500000003", CES_VINTAGE),
    "manufacturing": ("MANEMP", CES_VINTAGE),
    "semis": ("CES3133440001", CES_VINTAGE),
    "financial": ("USFIRE", CES_VINTAGE),
    "pce": ("PCEPI", PCE_VINTAGE),
    "core_pce": ("PCEPILFE", PCE_VINTAGE),
    "payems_prior": ("PAYEMS", CES_PRIOR_VINTAGE),
}
DAILY = {
    "fed_upper": ("DFEDTARU", CES_VINTAGE),
    "fed_lower": ("DFEDTARL", CES_VINTAGE),
}
ANNUAL = {"comp_share_annual": ("A4002E1A156NBEA", "2026-12-03")}
NIPA_CODES = [
    "A261RC", "A4002C", "W056RC", "A107RC", "W271RC", "W272RC", "B029RC",
    "A041RC", "A048RC", "A445RC", "A108RC", "A262RC",
]
SNAPSHOT_FILES = (
    "fred_monthly.csv",
    "fred_daily.csv",
    "fred_annual.csv",
    "nipa_t11000_q.csv",
    "bls_empsit_nov2026.txt",
)
SOURCE_URLS = {
    "bls_release": "https://www.bls.gov/news.release/empsit.nr0.htm",
    "bea_nipa_flat_file": "https://apps.bea.gov/national/Release/TXT/NipaDataQ.txt",
    "bea_table_1_10": "https://apps.bea.gov/iTable/?reqid=19&step=2&isuri=1&categories=survey#eyJhcHBpZCI6MTksInN0ZXBzIjpbMSwyLDNdLCJkYXRhIjpbWyJjYXRlZ29yaWVzIiwiU3VydmV5Il0sWyJOSVBBX1RhYmxlX0xpc3QiLCI1MSJdXX0=",
    "fomc_calendar": "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm",
    "fred": "https://fred.stlouisfed.org/",
}


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch_vintage(fred, series_id: str, vintage: str, start: str | None) -> pd.Series:
    kwargs = {"realtime_start": vintage, "realtime_end": vintage}
    if start:
        kwargs["observation_start"] = start
    series = fred.get_series(series_id, **kwargs)
    if series is None or series.empty:
        raise RuntimeError(f"{series_id} returned no data at vintage {vintage}")
    series.index = pd.to_datetime(series.index)
    return series.sort_index()


def write_nipa(nipa_path: Path, out: Path) -> None:
    rows = []
    with nipa_path.open(encoding="utf-8") as handle:
        reader = csv.reader(handle)
        next(reader)
        for code, period, value in reader:
            if code in NIPA_CODES:
                rows.append((code, period, float(value.replace(",", ""))))
    if not rows:
        raise RuntimeError("No NIPA table 1.10 rows found in the flat file")
    frame = pd.DataFrame(rows, columns=["code", "period", "value"])
    wide = frame.pivot(index="period", columns="code", values="value")[NIPA_CODES]
    missing = wide.loc["2026Q3"].isna()
    if missing.any():
        raise RuntimeError(f"Q3 2026 missing for {list(missing[missing].index)}")
    wide.to_csv(out, float_format="%.0f")


def refresh(nipa_path: Path, bls_text: Path) -> None:
    from fredapi import Fred

    key = os.environ.get("FRED_API_KEY")
    if not key:
        raise SystemExit("FRED_API_KEY is required for --refresh")
    fred = Fred(api_key=key)
    REFRESH_DIR.mkdir(parents=True, exist_ok=True)

    monthly = {}
    for name, (sid, vintage) in MONTHLY.items():
        print(f"Fetching {name} ({sid}) at vintage {vintage}")
        s = fetch_vintage(fred, sid, vintage, OBS_START)
        monthly[name] = s.groupby(s.index.to_period("M").to_timestamp()).last()
    frame = pd.DataFrame(monthly).sort_index()
    frame.index.name = "date"
    frame.to_csv(REFRESH_DIR / "fred_monthly.csv")

    daily = {}
    for name, (sid, vintage) in DAILY.items():
        s = fetch_vintage(fred, sid, vintage, "2026-01-01")
        daily[name] = s.groupby(s.index).last()
    frame = pd.DataFrame(daily).sort_index()
    frame.index.name = "date"
    frame.to_csv(REFRESH_DIR / "fred_daily.csv")

    annual = {}
    for name, (sid, vintage) in ANNUAL.items():
        annual[name] = fetch_vintage(fred, sid, vintage, None)
    frame = pd.DataFrame(annual).sort_index()
    frame.index.name = "date"
    frame.to_csv(REFRESH_DIR / "fred_annual.csv")

    write_nipa(nipa_path, REFRESH_DIR / "nipa_t11000_q.csv")
    shutil.copyfile(bls_text, REFRESH_DIR / "bls_empsit_nov2026.txt")
    write_sources(REFRESH_DIR)
    print("Wrote refresh side copy to", REFRESH_DIR)


def write_sources(folder: Path) -> None:
    doc = {
        "vintages": {
            "ces_cps": CES_VINTAGE,
            "ces_prior": CES_PRIOR_VINTAGE,
            "pce": PCE_VINTAGE,
            "nipa_flat_file_downloaded": "2026-12-03",
        },
        "fred_series": {k: v[0] for k, v in {**MONTHLY, **DAILY, **ANNUAL}.items()},
        "nipa_codes": NIPA_CODES,
        "urls": SOURCE_URLS,
        "snapshot_sha256": {name: file_sha256(folder / name) for name in SNAPSHOT_FILES},
    }
    (folder / "sources.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def lock() -> None:
    for name in SNAPSHOT_FILES:
        shutil.copyfile(REFRESH_DIR / name, RAW_DIR / name)
    write_sources(RAW_DIR)
    print("Locked refresh side copy as the committed snapshot")


def verify() -> None:
    doc_path = RAW_DIR / "sources.json"
    if not doc_path.exists():
        raise SystemExit("data/raw/sources.json is missing. Run --refresh then --lock.")
    doc = json.loads(doc_path.read_text(encoding="utf-8"))
    for name in SNAPSHOT_FILES:
        expected = doc["snapshot_sha256"].get(name)
        path = RAW_DIR / name
        if not path.exists() or expected != file_sha256(path):
            raise SystemExit(f"Snapshot mismatch or missing: {path}")
    print("All committed snapshots match sources.json. Nothing was downloaded.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify or refresh the November 2026 snapshot.")
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--lock", action="store_true")
    parser.add_argument("--nipa", type=Path, default=Path("/tmp/labor/NipaDataQ.txt"))
    parser.add_argument("--bls-text", type=Path, default=RAW_DIR / "bls_empsit_nov2026.txt")
    args = parser.parse_args()
    if args.refresh:
        refresh(args.nipa, args.bls_text)
    elif args.lock:
        lock()
    else:
        verify()


if __name__ == "__main__":
    main()
