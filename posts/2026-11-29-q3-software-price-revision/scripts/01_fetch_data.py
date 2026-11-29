"""
01_fetch_data.py
================
The default command checks the locked raw CSVs against snapshot_sha256 in
data/raw/sources.json. It does not download, and it does not need
FRED_API_KEY.

    python scripts/01_fetch_data.py
    python scripts/01_fetch_data.py --refresh

--refresh needs FRED_API_KEY. It writes data/raw/refresh/ only. Quarterly
and monthly extracts use realtime_start and realtime_end of 2026-11-25.
The advance comparison uses 2026-10-29. It does not replace the locked
CSVs. If the pinned refresh disagrees with a figure in the locked
snapshot, the script reports the discrepancy and leaves the snapshot in
place.

The first lock of those files is already in data/raw/. This script will
not invent a new baseline when sources.json is missing.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path

import pandas as pd

POST_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = POST_DIR / "data" / "raw"
REFRESH_DIR = RAW_DIR / "refresh"

ADVANCE_VINTAGE = "2026-10-29"
SECOND_VINTAGE = "2026-11-25"
QUARTER_START = "2016-01-01"
QUARTER_END = "2026-07-01"
PRICE_START = "2026-04-01"
MONTH_START = "2023-01-01"
MONTH_END = "2026-10-01"

QUARTERLY_SERIES = {
    "gdp_saar": "A191RL1Q225SBEA",
    "pdfp_saar": "PB0000031Q225SBEA",
    "gdi_saar": "A261RL1Q225SBEA",
    "pce_saar": "DPCERL1Q225SBEA",
    "nx_pp": "A019RY2Q224SBEA",
    "exports_pp": "A020RY2Q224SBEA",
    "imports_pp": "A021RY2Q224SBEA",
    "exports_saar": "A020RL1Q158SBEA",
    "imports_saar": "A021RL1Q158SBEA",
    "software_pp": "B985RY2Q224SBEA",
    "ip_pp": "Y001RY2Q224SBEA",
    "pce_pp": "DPCERY2Q224SBEA",
    "software_real_saar": "B985RL1Q225SBEA",
    "software_price": "B985RG3Q086SBEA",
    "core_pce_price_saar": "DPCCRV1Q225SBEA",
}
MONTHLY_SERIES = {
    "income": "PI",
    "nominal_pce": "PCE",
    "real_pce": "PCEC96",
    "saving": "PSAVERT",
    "dpi": "DSPI",
    "pce_price": "PCEPI",
    "core_price": "PCEPILFE",
}
VINTAGE_SERIES = {
    "gdp_saar": "A191RL1Q225SBEA",
    "pdfp_saar": "PB0000031Q225SBEA",
    "gdi_saar": "A261RL1Q225SBEA",
    "pce_saar": "DPCERL1Q225SBEA",
    "nx_pp": "A019RY2Q224SBEA",
    "software_pp": "B985RY2Q224SBEA",
    "ip_pp": "Y001RY2Q224SBEA",
    "software_real_saar": "B985RL1Q225SBEA",
    "software_price": "B985RG3Q086SBEA",
    "core_pce_price_saar": "DPCCRV1Q225SBEA",
}
SNAPSHOT_FILES = (
    "fred_quarterly.csv",
    "fred_monthly.csv",
    "vintage_q3.csv",
    "software_price_vintage.csv",
)
HEX_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def snapshot_hashes(directory: Path, names: tuple[str, ...] = SNAPSHOT_FILES) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for name in names:
        path = directory / name
        if not path.is_file():
            raise FileNotFoundError(
                f"Committed snapshot is missing: {path}. "
                "This script will not download a replacement into data/raw/."
            )
        hashes[name] = file_sha256(path)
    return hashes


def load_expected_hashes(sources_path: Path) -> dict[str, str]:
    if not sources_path.is_file():
        raise RuntimeError(
            "Refusing to establish a new snapshot baseline: "
            f"{sources_path} is missing."
        )
    try:
        document = json.loads(sources_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"{sources_path} cannot be read as JSON.") from exc
    recorded = document.get("snapshot_sha256") if isinstance(document, dict) else None
    if not isinstance(recorded, dict):
        raise RuntimeError(f"snapshot_sha256 is missing in {sources_path}.")
    expected: dict[str, str] = {}
    for name in SNAPSHOT_FILES:
        value = recorded.get(name)
        if not isinstance(value, str) or HEX_SHA256.fullmatch(value) is None:
            raise RuntimeError(f"snapshot_sha256[{name}] is missing or malformed.")
        expected[name] = value
    return expected


def verify_snapshots() -> None:
    sources_path = RAW_DIR / "sources.json"
    before = snapshot_hashes(RAW_DIR)
    expected = load_expected_hashes(sources_path)
    for name in SNAPSHOT_FILES:
        if before[name] != expected[name]:
            raise RuntimeError(
                f"{RAW_DIR / name} does not match snapshot_sha256. "
                f"Expected {expected[name]}, found {before[name]}. "
                "No file was modified."
            )
    after = snapshot_hashes(RAW_DIR)
    for name in SNAPSHOT_FILES:
        if after[name] != before[name]:
            raise RuntimeError(f"Verification changed {name}.")
    print("Verified committed snapshots against snapshot_sha256. No files changed. No FRED download.")


def write_csv(frame: pd.DataFrame, path: Path, index: bool = True) -> None:
    frame.to_csv(path, index=index, lineterminator="\n")


def fetch_frame(fred, series_map: dict[str, str], vintage: str, observation_start: str, observation_end: str, quarterly: bool) -> pd.DataFrame:
    frames: dict[str, pd.Series] = {}
    for name, series_id in series_map.items():
        series = fred.get_series(
            series_id,
            observation_start=observation_start,
            observation_end=observation_end,
            realtime_start=vintage,
            realtime_end=vintage,
        )
        if series is None or series.dropna().empty:
            raise RuntimeError(f"FRED returned no rows for {series_id} at {vintage}.")
        series = series.sort_index()
        series.index = pd.to_datetime(series.index)
        if quarterly:
            series.index = series.index.to_period("Q").to_timestamp()
        else:
            series.index = series.index.to_period("M").to_timestamp()
        series = series.groupby(series.index).last().sort_index()
        series.name = name
        frames[name] = series
    frame = pd.DataFrame(frames).sort_index()
    frame.index.name = "date"
    return frame


def fetch_vintage_value(fred, series_id: str, vintage: str) -> float | None:
    series = fred.get_series(
        series_id,
        observation_start=QUARTER_END,
        observation_end=QUARTER_END,
        realtime_start=vintage,
        realtime_end=vintage,
    )
    if series is None or series.dropna().empty:
        return None
    return float(series.dropna().iloc[-1])


def fetch_price_path(fred, vintage: str) -> pd.DataFrame:
    frames = []
    for name, series_id in {
        "software_price": "B985RG3Q086SBEA",
        "software_real_saar": "B985RL1Q225SBEA",
    }.items():
        series = fred.get_series(
            series_id,
            observation_start=PRICE_START,
            observation_end=QUARTER_END,
            realtime_start=vintage,
            realtime_end=vintage,
        )
        if series is None or series.dropna().empty:
            raise RuntimeError(f"FRED returned no price path for {series_id} at {vintage}.")
        series = series.dropna().sort_index()
        series.index = pd.to_datetime(series.index).to_period("Q").to_timestamp()
        frame = series.rename("value").to_frame()
        frame["series"] = name
        frame["vintage"] = vintage
        frames.append(frame)
    out = pd.concat(frames)
    out.index.name = "date"
    return out.reset_index()


def refresh_note() -> dict:
    return {
        "reproduction_mode": "refresh",
        "output_dir": "data/raw/refresh",
        "quarterly_and_monthly_realtime": {
            "realtime_start": SECOND_VINTAGE,
            "realtime_end": SECOND_VINTAGE,
        },
        "advance_realtime": {
            "realtime_start": ADVANCE_VINTAGE,
            "realtime_end": ADVANCE_VINTAGE,
        },
        "observation_windows": {
            "quarterly": {"start": QUARTER_START, "end": QUARTER_END},
            "monthly": {"start": MONTH_START, "end": MONTH_END},
            "q3_comparison": {"start": QUARTER_END, "end": QUARTER_END},
            "software_price_path": {"start": PRICE_START, "end": QUARTER_END},
        },
        "notes": [
            "This directory is a side copy. It does not replace data/raw.",
            "A disagreement with the locked snapshot is reported and is not applied.",
        ],
    }


def values_disagree(locked_value, fresh_value) -> bool:
    locked_missing = pd.isna(locked_value)
    fresh_missing = pd.isna(fresh_value)
    if locked_missing and fresh_missing:
        return False
    if locked_missing or fresh_missing:
        return True
    return abs(float(locked_value) - float(fresh_value)) > 1e-6


def compare_aligned_frames(locked: pd.DataFrame, fresh: pd.DataFrame, label: str, source: str) -> list[str]:
    discrepancies: list[str] = []
    for column in locked.columns:
        if column not in fresh.columns:
            discrepancies.append(f"Refresh {label} is missing {column}. Source: {source}.")
            continue
        for stamp in locked.index.difference(fresh.index):
            discrepancies.append(
                f"{label} {column} {pd.Timestamp(stamp).date()} is missing from the refresh. Source: {source}."
            )
        for stamp in locked.index.intersection(fresh.index):
            locked_value = locked.loc[stamp, column]
            fresh_value = fresh.loc[stamp, column]
            if values_disagree(locked_value, fresh_value):
                discrepancies.append(
                    f"{label} {column} {pd.Timestamp(stamp).date()}: locked snapshot {locked_value}, "
                    f"refresh {fresh_value}. Source: {source}."
                )
    return discrepancies


def compare_refresh(locked_dir: Path, refresh_dir: Path) -> list[str]:
    """Return human-readable disagreements. Do not choose a replacement value."""
    discrepancies: list[str] = []
    locked_q = pd.read_csv(locked_dir / "fred_quarterly.csv", index_col="date", parse_dates=True)
    fresh_q = pd.read_csv(refresh_dir / "fred_quarterly.csv", index_col="date", parse_dates=True)
    discrepancies.extend(
        compare_aligned_frames(
            locked_q,
            fresh_q,
            "Quarterly",
            f"FRED realtime {SECOND_VINTAGE}, observations {QUARTER_START} through {QUARTER_END}",
        )
    )
    locked_m = pd.read_csv(locked_dir / "fred_monthly.csv", index_col="date", parse_dates=True)
    fresh_m = pd.read_csv(refresh_dir / "fred_monthly.csv", index_col="date", parse_dates=True)
    discrepancies.extend(
        compare_aligned_frames(
            locked_m,
            fresh_m,
            "Monthly",
            f"FRED realtime {SECOND_VINTAGE}, observations {MONTH_START} through {MONTH_END}",
        )
    )
    locked_v = pd.read_csv(locked_dir / "vintage_q3.csv")
    fresh_v = pd.read_csv(refresh_dir / "vintage_q3.csv")
    for _, locked_row in locked_v.iterrows():
        match = fresh_v.loc[fresh_v["series"] == locked_row["series"]]
        if match.empty:
            discrepancies.append(f"Refresh vintage file is missing {locked_row['series']}.")
            continue
        fresh_row = match.iloc[0]
        for column, vintage in (("advance", ADVANCE_VINTAGE), ("second", SECOND_VINTAGE)):
            locked_value = locked_row[column]
            fresh_value = fresh_row[column]
            if values_disagree(locked_value, fresh_value):
                discrepancies.append(
                    f"Vintage {locked_row['series']} {column}: locked snapshot {locked_value}, "
                    f"refresh {fresh_value}. Source: FRED realtime {vintage}, observation {QUARTER_END}."
                )
    locked_p = pd.read_csv(locked_dir / "software_price_vintage.csv")
    fresh_p = pd.read_csv(refresh_dir / "software_price_vintage.csv")
    locked_p["date"] = pd.to_datetime(locked_p["date"]).dt.strftime("%Y-%m-%d")
    fresh_p["date"] = pd.to_datetime(fresh_p["date"]).dt.strftime("%Y-%m-%d")
    fresh_p["vintage"] = fresh_p["vintage"].astype(str)
    for _, row in locked_p.iterrows():
        vintage = str(row["vintage"])[:10]
        source = f"FRED realtime {vintage}, observation {row['date']}"
        match = fresh_p[
            (fresh_p["date"] == row["date"])
            & (fresh_p["series"] == row["series"])
            & (fresh_p["vintage"].str.slice(0, 10) == vintage)
        ]
        if match.empty:
            discrepancies.append(
                f"Refresh price path is missing {row['series']} {row['date']} vintage {vintage}. Source: {source}."
            )
            continue
        fresh_value = match.iloc[0]["value"]
        if values_disagree(row["value"], fresh_value):
            discrepancies.append(
                f"Price path {row['series']} {row['date']} vintage {vintage}: "
                f"locked snapshot {row['value']}, refresh {fresh_value}. Source: {source}."
            )
    return discrepancies


def refresh_vintage() -> None:
    before = snapshot_hashes(RAW_DIR)
    api_key = os.environ.get("FRED_API_KEY", "").strip()
    if not api_key:
        raise EnvironmentError(
            "FRED_API_KEY is required for --refresh. "
            "The default command reproduces the post without a key."
        )
    from fredapi import Fred

    REFRESH_DIR.mkdir(parents=True, exist_ok=True)
    fred = Fred(api_key=api_key)
    quarterly = fetch_frame(fred, QUARTERLY_SERIES, SECOND_VINTAGE, QUARTER_START, QUARTER_END, quarterly=True)
    monthly = fetch_frame(fred, MONTHLY_SERIES, SECOND_VINTAGE, MONTH_START, MONTH_END, quarterly=False)
    rows = []
    for name, series_id in VINTAGE_SERIES.items():
        rows.append(
            {
                "series": name,
                "advance": fetch_vintage_value(fred, series_id, ADVANCE_VINTAGE),
                "second": fetch_vintage_value(fred, series_id, SECOND_VINTAGE),
            }
        )
    vintage = pd.DataFrame(rows)
    prices = pd.concat(
        [fetch_price_path(fred, ADVANCE_VINTAGE), fetch_price_path(fred, SECOND_VINTAGE)],
        ignore_index=True,
    )
    write_csv(quarterly, REFRESH_DIR / "fred_quarterly.csv")
    write_csv(monthly, REFRESH_DIR / "fred_monthly.csv")
    write_csv(vintage, REFRESH_DIR / "vintage_q3.csv", index=False)
    write_csv(prices, REFRESH_DIR / "software_price_vintage.csv", index=False)
    (REFRESH_DIR / "sources.json").write_text(json.dumps(refresh_note(), indent=2) + "\n", encoding="utf-8")

    after = snapshot_hashes(RAW_DIR)
    for name, digest in before.items():
        if after[name] != digest:
            raise RuntimeError(f"--refresh changed the committed snapshot: {RAW_DIR / name}")
    discrepancies = compare_refresh(RAW_DIR, REFRESH_DIR)
    if discrepancies:
        report = REFRESH_DIR / "discrepancies.txt"
        report.write_text("\n".join(discrepancies) + "\n", encoding="utf-8")
        preview = "\n".join(discrepancies[:40])
        extra = ""
        if len(discrepancies) > 40:
            extra = f"\n... {len(discrepancies) - 40} more in {report}"
        raise RuntimeError(
            "Pinned refresh disagrees with the locked snapshot. "
            "The locked files were not replaced.\n" + preview + extra
        )
    print(f"Wrote a side copy under {REFRESH_DIR}. Committed snapshots were not replaced. Key figures agree.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify or refresh the Q3 2026 GDP snapshot.")
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Refetch vintages into data/raw/refresh/. Does not replace data/raw CSVs.",
    )
    args = parser.parse_args()
    if args.refresh:
        refresh_vintage()
    else:
        verify_snapshots()


if __name__ == "__main__":
    main()
