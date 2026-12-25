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

Monthly income, outlay, and price series come from FRED, which republishes
the BEA NIPA estimates. A vintage-pinned --refresh requires FRED_API_KEY
and requests realtime_start and realtime_end equal to the 2026-12-23
release date. The public CSV endpoint is not vintage-aware, so --refresh
fails without a key. The default verify command checks the committed
snapshot and does not need a key.
The November and October 2026 BEA releases and the November historical
comparison workbook are saved as documents. The CMS FAQ URL is recorded
because the BEA release links it. The FAQ page itself is not stored.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import urllib.error
import urllib.request
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path

import pandas as pd

POST_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = POST_DIR / "data" / "raw"
REFRESH_DIR = RAW_DIR / "refresh"

USER_AGENT = "Mozilla/5.0 (compatible; gilboa-blog/1.0; +https://gilboa.blog)"
ANALYSIS_VINTAGE = "2026-12-23"

# Friendly name, FRED id. Monthly NIPA dollars are seasonally adjusted
# annual rates. Real series are chained 2017 dollars, also annual rates.
SERIES = [
    ("pce_real", "PCEC96"),
    ("pi_real_ex_transfers", "W875RX1"),
    ("dpi_real", "DSPIC96"),
    ("saving_rate", "PSAVERT"),
    ("saving", "PMSAVE"),
    ("pi", "PI"),
    ("dpi", "DSPI"),
    ("pce", "PCE"),
    ("wages", "A576RC1"),
    ("compensation", "W209RC1"),
    ("interest_income", "PII"),
    ("dividends", "PDI"),
    ("proprietors", "A041RC1"),
    ("rental", "A048RC1"),
    ("transfers", "PCTR"),
    ("gov_benefits", "A063RC1"),
    ("social_security", "W823RC1"),
    ("medicare", "W824RC1"),
    ("medicaid", "W729RC1"),
    ("unemployment_insurance", "W825RC1"),
    ("veterans", "W826RC1"),
    ("other_benefits", "W827RC1"),
    ("contributions", "A061RC1"),
    ("taxes", "W055RC1"),
    ("outlays", "A068RC1"),
    ("interest_payments", "B069RC1"),
    ("transfer_payments", "W211RC1"),
    ("pce_price", "PCEPI"),
    ("core_pce_price", "PCEPILFE"),
    ("pce_goods", "DGDSRC1"),
    ("pce_services", "PCES"),
]

DOCUMENTS = {
    "bea_pio_nov2026.html": "https://www.bea.gov/news/2026/personal-income-and-outlays-november-2026",
    "bea_pio_oct2026.html": "https://www.bea.gov/news/2026/personal-income-and-outlays-october-2026",
    "bea_pio_nov2026_hist.xlsx": "https://www.bea.gov/sites/default/files/2026-12/pi1126-hist.xlsx",
}

CMS_FAQ_URL = (
    "https://www.cms.gov/newsroom/fact-sheets/"
    "medicare-improvement-fund-premium-rebate-frequently-asked-questions"
)

SNAPSHOT_FILES = (
    "fred_monthly.csv",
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


def fetch_fred_api(series_id: str, api_key: str) -> pd.Series:
    from fredapi import Fred

    series = Fred(api_key=api_key).get_series(
        series_id,
        realtime_start=ANALYSIS_VINTAGE,
        realtime_end=ANALYSIS_VINTAGE,
    )
    series.index = pd.to_datetime(series.index)
    series = pd.to_numeric(series, errors="coerce").dropna().sort_index()
    series.name = series_id
    if series.empty:
        raise RuntimeError(f"FRED API returned no observations for {series_id}")
    return series


def fetch_fred_csv(series_id: str) -> pd.Series:
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
    body = fetch_bytes(url, timeout=60).decode("utf-8", "replace")
    frame = pd.read_csv(StringIO(body))
    date_col = "observation_date" if "observation_date" in frame.columns else frame.columns[0]
    value_col = [name for name in frame.columns if name != date_col][0]
    frame[date_col] = pd.to_datetime(frame[date_col])
    series = pd.to_numeric(frame.set_index(date_col)[value_col], errors="coerce").dropna().sort_index()
    series.name = series_id
    if series.empty:
        raise RuntimeError(f"FRED CSV returned no observations for {series_id}")
    return series


def fetch_fred_monthly() -> tuple[pd.DataFrame, str]:
    api_key = os.environ.get("FRED_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "Vintage-pinned --refresh requires FRED_API_KEY. "
            "The default command verifies the committed snapshot without a key."
        )
    source = "fredapi"
    columns = {}
    for friendly, series_id in SERIES:
        series = fetch_fred_api(series_id, api_key)
        columns[friendly] = series
        print(f"  {series_id} ({friendly}): {len(series)} rows, last {series.index[-1].date()}")
    wide = pd.DataFrame(columns).sort_index()
    wide.index.name = "date"
    last = pd.Timestamp("2026-11-01")
    if last not in wide.index:
        raise RuntimeError("November 2026 is missing from the FRED download")
    if wide.loc[last].isna().any():
        empty = [name for name in wide.columns if pd.isna(wide.loc[last, name])]
        raise RuntimeError(f"November 2026 is blank for {empty}")
    return wide, source


def write_sources(folder: Path, fred_source: str) -> None:
    doc = {
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "release_url": DOCUMENTS["bea_pio_nov2026.html"],
        "october_release_url": DOCUMENTS["bea_pio_oct2026.html"],
        "hist_url": DOCUMENTS["bea_pio_nov2026_hist.xlsx"],
        "cms_faq_url": CMS_FAQ_URL,
        "fred_source": fred_source,
        "fred_vintage": ANALYSIS_VINTAGE,
        "fred_csv_endpoint": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=<SERIES_ID>",
        "series": [{"name": name, "fred_id": series_id} for name, series_id in SERIES],
        "documents": DOCUMENTS,
        "snapshot_sha256": {name: file_sha256(folder / name) for name in SNAPSHOT_FILES},
        "bea_rebate_note": (
            "The November 2026 BEA release names one-time October payments "
            "associated with the Medicare Improvement Fund premium rebate. "
            "It does not publish a dollar amount for that rebate. The linked "
            "FAQ is the CMS page, not a BEA table."
        ),
    }
    (folder / "sources.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def refresh() -> None:
    REFRESH_DIR.mkdir(parents=True, exist_ok=True)
    print("Fetching FRED monthly series...")
    monthly, fred_source = fetch_fred_monthly()
    monthly.to_csv(REFRESH_DIR / "fred_monthly.csv")
    print(f"  {len(monthly)} months, last {monthly.index[-1].date()}, via {fred_source}")

    for name, url in DOCUMENTS.items():
        print(f"Fetching {name}...")
        body = fetch_bytes(url, 90)
        if len(body) < 500:
            raise RuntimeError(f"{name} download is too small to be the document")
        (REFRESH_DIR / name).write_bytes(body)

    write_sources(REFRESH_DIR, fred_source)
    print("Wrote refresh side copy to", REFRESH_DIR)


def validate_refresh_dir(refresh_dir: Path) -> dict:
    """Check the refresh folder against its own manifest. Copy nothing.

    An interrupted --refresh can leave a new file next to an old manifest.
    Locking must refuse that mix before any committed snapshot is replaced.
    """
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
    """Copy a validated refresh folder. The manifest, including fetched_at, is kept."""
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
    for name in SNAPSHOT_FILES:
        expected = doc["snapshot_sha256"].get(name)
        path = RAW_DIR / name
        if not path.exists() or expected != file_sha256(path):
            raise SystemExit(f"Snapshot mismatch or missing: {path}")
    print("All committed snapshots match sources.json. Nothing was downloaded.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify or refresh the November 2026 PCE snapshot.")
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
