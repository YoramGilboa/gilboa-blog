"""
01_fetch_data.py
================
STEP 1 of the data pipeline.

    python scripts/01_fetch_data.py            # verify committed snapshots
    python scripts/01_fetch_data.py --refresh  # download into data/raw/refresh
    python scripts/01_fetch_data.py --lock     # promote that side copy

The default command does not download. It checks every file listed in
data/raw/sources.json against its SHA-256. Later scripts read data/raw/,
never the refresh folder.

FRED series are taken from the public graph CSV endpoint. That download
does not use an API key. The public CSV is the current vintage, not a
release-date vintage. Policy documents come from federalreserve.gov.
The November 2026 PCE release comes from BEA.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import urllib.request
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path

import pandas as pd

POST_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = POST_DIR / "data" / "raw"
REFRESH_DIR = RAW_DIR / "refresh"

USER_AGENT = "Mozilla/5.0 (compatible; gilboa-blog/1.0; +https://gilboa.blog)"
FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"

DAILY_SERIES = [
    ("fed_target_upper", "DFEDTARU"),
    ("fed_target_lower", "DFEDTARL"),
    ("dgs2", "DGS2"),
]

MONTHLY_SERIES = [
    ("pce_price", "PCEPI"),
    ("core_pce_price", "PCEPILFE"),
]

SEP_SERIES = [
    ("sep_median_funds", "FEDTARMD"),
    ("sep_median_funds_longer_run", "FEDTARMDLR"),
]

DOCUMENTS = {
    "fomc_minutes_20261209.html": "https://www.federalreserve.gov/monetarypolicy/fomcminutes20261209.htm",
    "fomcminutes20261209.pdf": "https://www.federalreserve.gov/monetarypolicy/files/fomcminutes20261209.pdf",
    "fomc_statement_20261209.html": "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a.htm",
    "fomc_implementation_20261209.html": "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a1.htm",
    "fomc_sep_20261209.html": "https://www.federalreserve.gov/monetarypolicy/fomcprojtabl20261209.htm",
    "fomc_statement_20260729.html": "https://www.federalreserve.gov/newsevents/pressreleases/monetary20260729a.htm",
    "fomc_statement_20260916.html": "https://www.federalreserve.gov/newsevents/pressreleases/monetary20260916a.htm",
    "fomc_statement_20261028.html": "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261028a.htm",
    "bea_pio_nov2026.html": "https://www.bea.gov/news/2026/personal-income-and-outlays-november-2026",
}

SNAPSHOT_FILES = (
    "fred_daily.csv",
    "fred_monthly.csv",
    "fred_sep_median.csv",
    "fred_sep_longer_run.csv",
    *DOCUMENTS.keys(),
)


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch_bytes(url: str, timeout: int) -> bytes:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def fetch_fred_csv(series_id: str) -> pd.Series:
    url = FRED_CSV.format(series_id=series_id)
    body = fetch_bytes(url, timeout=90).decode("utf-8", "replace")
    frame = pd.read_csv(StringIO(body))
    date_col = "observation_date" if "observation_date" in frame.columns else frame.columns[0]
    value_col = [name for name in frame.columns if name != date_col][0]
    frame[date_col] = pd.to_datetime(frame[date_col])
    series = pd.to_numeric(frame.set_index(date_col)[value_col], errors="coerce").sort_index()
    series.name = series_id
    if series.dropna().empty:
        raise RuntimeError(f"FRED CSV returned no observations for {series_id}")
    return series


def fetch_wide(series_list: list[tuple[str, str]], dropna: bool) -> pd.DataFrame:
    columns = {}
    for friendly, series_id in series_list:
        series = fetch_fred_csv(series_id)
        if dropna:
            series = series.dropna()
        columns[friendly] = series
        last = series.dropna().index[-1].date()
        print(f"  {series_id} ({friendly}): {int(series.dropna().shape[0])} rows, last {last}")
    wide = pd.DataFrame(columns).sort_index()
    wide.index.name = "date"
    return wide


def write_sources(folder: Path) -> None:
    doc = {
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fred_source": "public_csv",
        "fred_csv_endpoint": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=<SERIES_ID>",
        "fred_note": (
            "Public FRED graph CSVs, downloaded without an API key. "
            "The files are the current vintage on the fetch date."
        ),
        "minutes_url": DOCUMENTS["fomc_minutes_20261209.html"],
        "minutes_pdf_url": DOCUMENTS["fomcminutes20261209.pdf"],
        "statement_url": DOCUMENTS["fomc_statement_20261209.html"],
        "sep_url": DOCUMENTS["fomc_sep_20261209.html"],
        "bea_url": DOCUMENTS["bea_pio_nov2026.html"],
        "daily_series": [{"name": name, "fred_id": series_id} for name, series_id in DAILY_SERIES],
        "monthly_series": [{"name": name, "fred_id": series_id} for name, series_id in MONTHLY_SERIES],
        "sep_series": [{"name": name, "fred_id": series_id} for name, series_id in SEP_SERIES],
        "documents": DOCUMENTS,
        "snapshot_sha256": {name: file_sha256(folder / name) for name in SNAPSHOT_FILES},
    }
    (folder / "sources.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def refresh() -> None:
    REFRESH_DIR.mkdir(parents=True, exist_ok=True)
    print("Fetching FRED daily series...")
    daily = fetch_wide(DAILY_SERIES, dropna=False)
    if pd.Timestamp("2026-12-10") not in daily.index:
        raise RuntimeError("December 10, 2026 is missing from the daily FRED download")
    if pd.isna(daily.loc[pd.Timestamp("2026-12-10"), "fed_target_upper"]):
        raise RuntimeError("December 10, 2026 target upper bound is blank")
    daily.to_csv(REFRESH_DIR / "fred_daily.csv")

    print("Fetching FRED monthly PCE prices...")
    monthly = fetch_wide(MONTHLY_SERIES, dropna=True)
    if pd.Timestamp("2026-11-01") not in monthly.index:
        raise RuntimeError("November 2026 is missing from the monthly FRED download")
    monthly.to_csv(REFRESH_DIR / "fred_monthly.csv")

    print("Fetching FRED SEP median funds series...")
    sep_median = fetch_fred_csv("FEDTARMD").dropna()
    sep_median.to_csv(REFRESH_DIR / "fred_sep_median.csv", header=True)
    sep_longer = fetch_fred_csv("FEDTARMDLR").dropna()
    sep_longer.to_csv(REFRESH_DIR / "fred_sep_longer_run.csv", header=True)
    if pd.Timestamp("2027-01-01") not in sep_median.index:
        raise RuntimeError("FEDTARMD is missing the 2027 median")
    if pd.Timestamp("2026-12-09") not in sep_longer.index:
        raise RuntimeError("FEDTARMDLR is missing the December 9, 2026 observation")

    for name, url in DOCUMENTS.items():
        print(f"Fetching {name}...")
        body = fetch_bytes(url, 90)
        minimum = 2000 if name.endswith(".pdf") else 800
        if len(body) < minimum:
            raise RuntimeError(f"{name} download is too small to be the document")
        if name.endswith(".html"):
            body = body.replace(b"\r\n", b"\n")
        (REFRESH_DIR / name).write_bytes(body)

    write_sources(REFRESH_DIR)
    print("Wrote refresh side copy to", REFRESH_DIR)


def validate_refresh_dir(refresh_dir: Path) -> dict:
    manifest_path = refresh_dir / "sources.json"
    if not manifest_path.is_file():
        raise RuntimeError(f"Nothing to lock. {manifest_path} is missing. Run --refresh first.")
    try:
        document = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"{manifest_path} cannot be read as JSON.") from exc
    recorded = document.get("snapshot_sha256") if isinstance(document, dict) else None
    if not isinstance(recorded, dict):
        raise RuntimeError(f"{manifest_path} is missing snapshot_sha256.")
    if "fetched_at" not in document or not isinstance(document["fetched_at"], str) or not document["fetched_at"]:
        raise RuntimeError(f"{manifest_path} is missing fetched_at.")
    expected = set(SNAPSHOT_FILES)
    found = set(recorded)
    if found != expected:
        missing = sorted(expected - found)
        extra = sorted(found - expected)
        raise RuntimeError(
            "Refresh manifest file set does not match the snapshot list. "
            f"Missing {missing}. Unexpected {extra}."
        )
    present = {path.name for path in refresh_dir.iterdir() if path.is_file()}
    allowed = expected | {"sources.json"}
    if present != allowed:
        missing = sorted(allowed - present)
        extra = sorted(present - allowed)
        raise RuntimeError(
            "Refresh directory file set does not match the manifest. "
            f"Missing {missing}. Unexpected {extra}. Refusing to lock a mixed snapshot."
        )
    for name in SNAPSHOT_FILES:
        digest = file_sha256(refresh_dir / name)
        if digest != recorded[name]:
            raise RuntimeError(
                f"Refresh file {name} does not match the manifest hash. "
                "Refusing to lock a mixed snapshot."
            )
    return document


def promote_snapshot(refresh_dir: Path, raw_dir: Path) -> dict:
    document = validate_refresh_dir(refresh_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    for name in (*SNAPSHOT_FILES, "sources.json"):
        shutil.copyfile(refresh_dir / name, raw_dir / name)
    return document


def lock() -> None:
    document = promote_snapshot(REFRESH_DIR, RAW_DIR)
    print("Locked refresh side copy as the committed snapshot")
    print("fetched_at", document["fetched_at"])


def verify() -> None:
    doc_path = RAW_DIR / "sources.json"
    if not doc_path.exists():
        raise SystemExit("data/raw/sources.json is missing. Run --refresh then --lock.")
    doc = json.loads(doc_path.read_text(encoding="utf-8"))
    recorded = doc.get("snapshot_sha256") if isinstance(doc, dict) else None
    if not isinstance(recorded, dict):
        raise SystemExit("data/raw/sources.json is missing snapshot_sha256.")
    expected_names = set(SNAPSHOT_FILES)
    found_names = set(recorded)
    if found_names != expected_names:
        missing = sorted(expected_names - found_names)
        extra = sorted(found_names - expected_names)
        raise SystemExit(
            "sources.json snapshot list does not match the snapshot files. "
            f"Missing {missing}. Unexpected {extra}."
        )
    for name in SNAPSHOT_FILES:
        expected = recorded[name]
        path = RAW_DIR / name
        if not path.exists() or expected != file_sha256(path):
            raise SystemExit(f"Snapshot mismatch or missing: {path}")
    print("All committed snapshots match sources.json. Nothing was downloaded.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify or refresh the December 2026 FOMC minutes snapshot.")
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--lock", action="store_true")
    args = parser.parse_args()
    if args.refresh and args.lock:
        raise SystemExit("Use --refresh and --lock as separate commands.")
    if args.refresh:
        refresh()
    elif args.lock:
        lock()
    else:
        verify()


if __name__ == "__main__":
    main()
