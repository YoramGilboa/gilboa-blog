"""
01_fetch_data.py
================
STEP 1 of the data pipeline.

    python scripts/01_fetch_data.py            # verify committed snapshots
    python scripts/01_fetch_data.py --refresh  # download into data/raw/refresh
    python scripts/01_fetch_data.py --lock     # promote that side copy

The default command does not download. It checks every file listed in
data/raw/sources.json against its SHA-256. A later script reads data/raw/,
never the refresh folder.

What is downloaded
------------------
CPI index levels come from the BLS public API. Those series are the ones
FRED republishes under the ids in FRED_TO_BLS. On 12/12/26 the FRED graph
endpoint completed the TLS handshake and then returned no bytes, so this
snapshot is the BLS source file rather than a FRED CSV. The script still
tries one FRED series and records the result. It does not invent a FRED row.

The CPI news release and Table 1 are the published one-decimal prints.
The FOMC statement, implementation note, and Summary of Economic
Projections are the policy documents. The New York Fed reference-rate
API is the effective federal funds rate (FRED series EFFR) and the target
range in force that day (FRED series DFEDTARL and DFEDTARU). The Cleveland
Fed median CPI file is the source behind FRED series MEDCPIM158SFRBCLE.
Payroll employment is BLS CES0000000001, the series FRED publishes as PAYEMS.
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
from pathlib import Path

import pandas as pd

POST_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = POST_DIR / "data" / "raw"
REFRESH_DIR = RAW_DIR / "refresh"

USER_AGENT = "Mozilla/5.0 (compatible; gilboa-blog/1.0; +https://gilboa.blog)"

# Friendly name, FRED id, BLS id, adjustment.
# NSA series are the ones a year rate uses. SA series are the month changes.
CPI_SERIES = [
    ("headline_sa", "CPIAUCSL", "CUSR0000SA0"),
    ("headline_nsa", "CPIAUCNS", "CUUR0000SA0"),
    ("core_sa", "CPILFESL", "CUSR0000SA0L1E"),
    ("core_nsa", "CPILFENS", "CUUR0000SA0L1E"),
    ("energy_sa", "CPIENGSL", "CUSR0000SA0E"),
    ("energy_nsa", "CPIENGNS", "CUUR0000SA0E"),
    ("food_sa", "CPIUFDSL", "CUSR0000SAF1"),
    ("food_nsa", "CPIUFDNS", "CUUR0000SAF1"),
    ("gasoline_sa", "CUSR0000SETB01", "CUSR0000SETB01"),
    ("gasoline_nsa", "CUUR0000SETB01", "CUUR0000SETB01"),
    ("shelter_sa", "CUSR0000SAH1", "CUSR0000SAH1"),
    ("shelter_nsa", "CUUR0000SAH1", "CUUR0000SAH1"),
    ("services_sa", "CUSR0000SASLE", "CUSR0000SASLE"),
    ("services_nsa", "CUUR0000SASLE", "CUUR0000SASLE"),
    ("core_goods_sa", "CUSR0000SACL1E", "CUSR0000SACL1E"),
    ("core_goods_nsa", "CUUR0000SACL1E", "CUUR0000SACL1E"),
    ("rent_sa", "CUSR0000SEHA", "CUSR0000SEHA"),
    ("rent_nsa", "CUUR0000SEHA", "CUUR0000SEHA"),
    ("oer_sa", "CUSR0000SEHC", "CUSR0000SEHC"),
    ("oer_nsa", "CUUR0000SEHC", "CUUR0000SEHC"),
]

DOCUMENTS = {
    "bls_cpi_news_release.html": "https://www.bls.gov/news.release/cpi.nr0.htm",
    "bls_cpi_table1.html": "https://www.bls.gov/news.release/cpi.t01.htm",
    "fomc_statement.html": "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a.htm",
    "fomc_implementation.html": "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a1.htm",
    "fomc_sep.html": "https://www.federalreserve.gov/monetarypolicy/fomcprojtabl20261209.htm",
}

SNAPSHOT_FILES = (
    "bls_cpi_indexes.csv",
    "bls_payems.csv",
    "nyfed_effr.json",
    "cleveland_median_cpi.csv",
    *DOCUMENTS.keys(),
)


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch_bytes(url: str, timeout: int) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def try_fred_probe() -> dict:
    """One short attempt. A hang is recorded. It does not stop the snapshot."""
    url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=CPIAUCSL&cosd=2026-10-01"
    try:
        body = fetch_bytes(url, timeout=12)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"status": "unavailable", "detail": type(exc).__name__ + ": " + str(exc)[:240]}
    return {"status": "ok", "bytes": len(body), "starts": body[:80].decode("utf-8", "replace")}


def fetch_bls_indexes() -> pd.DataFrame:
    url = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
    frames = []
    ids = [bls_id for _, _, bls_id in CPI_SERIES]
    # The public API accepts a list. Split so one failure names the batch.
    for start in range(0, len(ids), 8):
        batch = ids[start : start + 8]
        payload = json.dumps({"seriesid": batch, "startyear": "2024", "endyear": "2026"}).encode()
        request = urllib.request.Request(
            url,
            data=payload,
            headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=60) as response:
            parsed = json.loads(response.read().decode())
        if parsed.get("status") != "REQUEST_SUCCEEDED":
            raise RuntimeError(f"BLS API failed: {parsed.get('message')}")
        by_id = {series["seriesID"]: series["data"] for series in parsed["Results"]["series"]}
        for friendly, fred_id, bls_id in CPI_SERIES:
            if bls_id not in by_id:
                continue
            rows = []
            for row in by_id[bls_id]:
                raw = row.get("value", "")
                value = float("nan") if raw in ("", "-") else float(raw)
                rows.append(
                    {
                        "date": f"{row['year']}-{row['period'][1:]}-01",
                        "series": friendly,
                        "fred_id": fred_id,
                        "bls_id": bls_id,
                        "value": value,
                    }
                )
            frames.append(pd.DataFrame(rows))
    if not frames:
        raise RuntimeError("BLS API returned no CPI series")
    long = pd.concat(frames, ignore_index=True)
    wide = long.pivot(index="date", columns="series", values="value").sort_index()
    wide.index.name = "date"
    missing = [name for name, _, _ in CPI_SERIES if name not in wide.columns]
    if missing:
        raise RuntimeError(f"BLS API missed series: {missing}")
    if wide.loc["2026-11-01", "headline_sa"] != wide.loc["2026-11-01", "headline_sa"]:
        raise RuntimeError("November 2026 headline CPI index is missing")
    return wide


def fetch_payems() -> pd.DataFrame:
    url = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
    payload = json.dumps(
        {"seriesid": ["CES0000000001"], "startyear": "2026", "endyear": "2026"}
    ).encode()
    request = urllib.request.Request(
        url,
        data=payload,
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        parsed = json.loads(response.read().decode())
    if parsed.get("status") != "REQUEST_SUCCEEDED":
        raise RuntimeError(f"BLS payroll API failed: {parsed.get('message')}")
    rows = []
    for row in parsed["Results"]["series"][0]["data"]:
        rows.append({"date": f"{row['year']}-{row['period'][1:]}-01", "payems": float(row["value"])})
    frame = pd.DataFrame(rows).set_index("date").sort_index()
    if "2026-11-01" not in frame.index or "2026-10-01" not in frame.index:
        raise RuntimeError("PAYEMS is missing October or November 2026")
    return frame


def write_sources(folder: Path, fred_probe: dict) -> None:
    doc = {
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fred_probe": fred_probe,
        "fred_note": (
            "FRED ids are the republished names of these BLS and Federal Reserve "
            "series. "
            + (
                "A one-series FRED probe returned data on this run. "
                if fred_probe.get("status") == "ok"
                else "The FRED graph download did not return a body on this run. "
            )
            + "The component history in the snapshot is the BLS API file. "
            "The funds rate file is the New York Fed reference-rate API."
        ),
        "fred_to_bls": {fred_id: bls_id for _, fred_id, bls_id in CPI_SERIES},
        "payems": {"fred_id": "PAYEMS", "bls_id": "CES0000000001"},
        "effr": {
            "fred_id": "EFFR",
            "target_lower_fred_id": "DFEDTARL",
            "target_upper_fred_id": "DFEDTARU",
            "url": "https://markets.newyorkfed.org/api/rates/unsecured/effr/last/20.json",
        },
        "median_cpi": {
            "fred_id": "MEDCPIM158SFRBCLE",
            "url": "https://www.clevelandfed.org/-/media/files/webcharts/mediancpi/mcpi_revised.csv",
        },
        "documents": DOCUMENTS,
        "snapshot_sha256": {name: file_sha256(folder / name) for name in SNAPSHOT_FILES},
    }
    (folder / "sources.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def refresh() -> None:
    REFRESH_DIR.mkdir(parents=True, exist_ok=True)
    print("Probing FRED (one series, short timeout)...")
    fred_probe = try_fred_probe()
    print(" ", fred_probe["status"])

    print("Fetching BLS CPI indexes...")
    indexes = fetch_bls_indexes()
    indexes.to_csv(REFRESH_DIR / "bls_cpi_indexes.csv")
    print(f"  {len(indexes)} months, last {indexes.index[-1]}")

    print("Fetching BLS payrolls (PAYEMS / CES0000000001)...")
    payems = fetch_payems()
    payems.to_csv(REFRESH_DIR / "bls_payems.csv")

    print("Fetching New York Fed EFFR...")
    (REFRESH_DIR / "nyfed_effr.json").write_bytes(
        fetch_bytes("https://markets.newyorkfed.org/api/rates/unsecured/effr/last/20.json", 30)
    )

    print("Fetching Cleveland Fed median CPI...")
    (REFRESH_DIR / "cleveland_median_cpi.csv").write_bytes(
        fetch_bytes(
            "https://www.clevelandfed.org/-/media/files/webcharts/mediancpi/mcpi_revised.csv",
            30,
        )
    )

    for name, url in DOCUMENTS.items():
        print(f"Fetching {name}...")
        body = fetch_bytes(url, 60)
        if len(body) < 1000:
            raise RuntimeError(f"{name} download is too small to be the document")
        (REFRESH_DIR / name).write_bytes(body)

    write_sources(REFRESH_DIR, fred_probe)
    print("Wrote refresh side copy to", REFRESH_DIR)


def lock() -> None:
    if not (REFRESH_DIR / "sources.json").exists():
        raise SystemExit("Nothing to lock. Run --refresh first.")
    for name in SNAPSHOT_FILES:
        shutil.copyfile(REFRESH_DIR / name, RAW_DIR / name)
    probe = json.loads((REFRESH_DIR / "sources.json").read_text(encoding="utf-8"))["fred_probe"]
    write_sources(RAW_DIR, probe)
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
    parser = argparse.ArgumentParser(description="Verify or refresh the December 2026 snapshot.")
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--lock", action="store_true")
    args = parser.parse_args()
    if args.refresh:
        refresh()
    elif args.lock:
        lock()
    else:
        verify()


if __name__ == "__main__":
    main()
