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

Index levels come from the BLS public API. The news release is the
published one-decimal print. Series titles come from the BLS time-series
pages, which is how the commodity ids below were matched to the release
wording. A short FRED probe is recorded and is not required to succeed.
FRED may lag the BLS release. This snapshot does not invent a FRED row.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

POST_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = POST_DIR / "data" / "raw"
REFRESH_DIR = RAW_DIR / "refresh"

USER_AGENT = "Mozilla/5.0 (compatible; gilboa-blog/1.0; +https://gilboa.blog)"

# Friendly name, BLS id, adjustment. Commodity ids are also the FRED ids.
# Final-demand aggregation ids are the BLS ids. FRED republishes some of
# them under different names. The probe below records whether that
# republished file was reachable. It is not the history used in the post.
SERIES = [
    ("headline_sa", "WPSFD4", "sa"),
    ("headline_nsa", "WPUFD4", "nsa"),
    ("goods_sa", "WPSFD41", "sa"),
    ("foods_sa", "WPSFD411", "sa"),
    ("energy_sa", "WPSFD412", "sa"),
    ("core_goods_sa", "WPSFD413", "sa"),
    ("services_sa", "WPSFD42", "sa"),
    ("trade_sa", "WPSFD423", "sa"),
    ("transport_sa", "WPSFD422", "sa"),
    ("other_services_sa", "WPSFD421", "sa"),
    ("core_sa", "WPSFD49116", "sa"),
    ("core_nsa", "WPUFD49116", "nsa"),
    ("ex_food_energy_sa", "WPSFD49104", "sa"),
    ("ex_food_energy_nsa", "WPUFD49104", "nsa"),
    ("gasoline_sa", "WPS0571", "sa"),
    ("gasoline_nsa", "WPU0571", "nsa"),
    ("margin_sa", "WPS58F", "sa"),
    ("margin_nsa", "WPU58F", "nsa"),
    ("airline_sa", "WPS3022", "sa"),
    ("airline_nsa", "WPU3022", "nsa"),
    ("broker_nsa", "WPU401", "nsa"),
    ("portfolio_nsa", "WPU402", "nsa"),
    ("assemblies_nsa", "WPU11786199", "nsa"),
    ("components_sa", "WPS1178", "sa"),
    ("components_nsa", "WPU1178", "nsa"),
    ("pump_sa", "CUSR0000SETB01", "sa"),
    ("pump_nsa", "CUUR0000SETB01", "nsa"),
    ("cpi_core_goods_sa", "CUSR0000SACL1E", "sa"),
]

DOCUMENTS = {
    "bls_ppi_release.html": "https://www.bls.gov/news.release/archives/ppi_12152026.htm",
    "bea_schedule.html": "https://www.bea.gov/news/schedule",
}

TITLE_IDS = [
    "WPS0571",
    "WPS58F",
    "WPS3022",
    "WPU3022",
    "WPU401",
    "WPU402",
    "WPU11786199",
    "WPS1178",
    "WPU1178",
]

SNAPSHOT_FILES = (
    "bls_indexes.csv",
    "bls_series_titles.json",
    *DOCUMENTS.keys(),
)


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch_bytes(url: str, timeout: int) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def fetch_bls_indexes() -> pd.DataFrame:
    url = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
    frames = []
    ids = [bls_id for _, bls_id, _ in SERIES]
    found: set[str] = set()
    for start in range(0, len(ids), 10):
        batch = ids[start : start + 10]
        payload = json.dumps(
            {"seriesid": batch, "startyear": "2023", "endyear": "2026"}
        ).encode()
        request = urllib.request.Request(
            url,
            data=payload,
            headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=90) as response:
            parsed = json.loads(response.read().decode())
        if parsed.get("status") != "REQUEST_SUCCEEDED":
            raise RuntimeError(f"BLS API failed for {batch}: {parsed.get('message')}")
        by_id = {series["seriesID"]: series.get("data") or [] for series in parsed["Results"]["series"]}
        for friendly, bls_id, _adjustment in SERIES:
            if bls_id not in by_id:
                continue
            if bls_id in found:
                continue
            rows = []
            for row in by_id[bls_id]:
                if not str(row.get("period", "")).startswith("M"):
                    continue
                raw = row.get("value", "")
                value = float("nan") if raw in ("", "-") else float(raw)
                rows.append({"date": f"{row['year']}-{row['period'][1:]}-01", "series": friendly, "value": value})
            if not rows:
                raise RuntimeError(f"BLS API returned no monthly rows for {bls_id}")
            frames.append(pd.DataFrame(rows))
            found.add(bls_id)
    missing = [bls_id for _name, bls_id, _adj in SERIES if bls_id not in found]
    if missing:
        raise RuntimeError(f"BLS API missed series: {missing}")
    long = pd.concat(frames, ignore_index=True)
    wide = long.pivot(index="date", columns="series", values="value").sort_index()
    wide.index.name = "date"
    if "2026-11-01" not in wide.index:
        raise RuntimeError("November 2026 is missing from the BLS download")
    if wide.loc["2026-11-01"].isna().any():
        empty = [name for name in wide.columns if pd.isna(wide.loc["2026-11-01", name])]
        raise RuntimeError(f"November 2026 is blank for {empty}")
    return wide


def fetch_titles() -> dict[str, str]:
    titles = {}
    for bls_id in TITLE_IDS:
        body = fetch_bytes(f"https://data.bls.gov/timeseries/{bls_id}", 60).decode("utf-8", "replace")
        match = re.search(r'Series Title:</th><td class="catalog">([^<]+)', body)
        if not match:
            raise RuntimeError(f"No series title on the BLS page for {bls_id}")
        titles[bls_id] = re.sub(r"\s+", " ", match.group(1)).strip()
    return titles


def try_fred_probe() -> dict:
    """One short attempt. A miss is recorded. It does not stop the snapshot."""
    url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=WPSFD4&cosd=2026-10-01"
    try:
        body = fetch_bytes(url, timeout=12)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"status": "unavailable", "detail": type(exc).__name__ + ": " + str(exc)[:240]}
    text = body.decode("utf-8", "replace")
    return {"status": "ok", "bytes": len(body), "starts": text[:180]}


def write_sources(folder: Path, fred_probe: dict) -> None:
    doc = {
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "release_url": DOCUMENTS["bls_ppi_release.html"],
        "bea_schedule_url": DOCUMENTS["bea_schedule.html"],
        "bls_api": "https://api.bls.gov/publicAPI/v2/timeseries/data/",
        "fred_probe": fred_probe,
        "fred_note": (
            "Commodity series ids are the ids FRED uses for those BLS indexes. "
            "The history in this snapshot is the BLS API file. "
            + (
                "A one-series FRED probe of WPSFD4 returned a body on this run."
                if fred_probe.get("status") == "ok"
                else "The FRED graph download did not return a body on this run."
            )
        ),
        "series": [
            {"name": name, "bls_id": bls_id, "adjustment": adjustment}
            for name, bls_id, adjustment in SERIES
        ],
        "documents": DOCUMENTS,
        "snapshot_sha256": {name: file_sha256(folder / name) for name in SNAPSHOT_FILES},
    }
    (folder / "sources.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def refresh() -> None:
    REFRESH_DIR.mkdir(parents=True, exist_ok=True)
    print("Fetching BLS indexes...")
    indexes = fetch_bls_indexes()
    indexes.to_csv(REFRESH_DIR / "bls_indexes.csv")
    print(f"  {len(indexes)} months, last {indexes.index[-1]}")

    print("Fetching BLS series titles...")
    titles = fetch_titles()
    (REFRESH_DIR / "bls_series_titles.json").write_text(
        json.dumps(titles, indent=2) + "\n", encoding="utf-8"
    )
    for bls_id, title in titles.items():
        print(f"  {bls_id}: {title}")

    for name, url in DOCUMENTS.items():
        print(f"Fetching {name}...")
        body = fetch_bytes(url, 90)
        if len(body) < 1000:
            raise RuntimeError(f"{name} download is too small to be the document")
        (REFRESH_DIR / name).write_bytes(body)

    print("Probing FRED (one series, short timeout)...")
    fred_probe = try_fred_probe()
    print(" ", fred_probe["status"])
    write_sources(REFRESH_DIR, fred_probe)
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
    parser = argparse.ArgumentParser(description="Verify or refresh the November 2026 PPI snapshot.")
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
