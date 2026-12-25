"""Pipeline order and snapshot lock for the November 2026 PCE draft."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SLUG = "2026-12-24-november-pce-spending-outruns-income"
DRAFT = ROOT / "posts" / "drafts" / SLUG
PUBLISHED = ROOT / "posts" / SLUG
POST = DRAFT if DRAFT.is_dir() else PUBLISHED
SCRIPTS = POST / "scripts"


def load_fetch():
    spec = importlib.util.spec_from_file_location(
        "pce_fetch", SCRIPTS / "01_fetch_data.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def relative_luminance(hex_color: str) -> float:
    value = hex_color.lstrip("#")
    channels = [int(value[i : i + 2], 16) / 255 for i in (0, 2, 4)]

    def linear(channel: float) -> float:
        if channel <= 0.04045:
            return channel / 12.92
        return ((channel + 0.055) / 1.055) ** 2.4

    red, green, blue = (linear(channel) for channel in channels)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast_ratio(foreground: str, background: str) -> float:
    lighter = max(relative_luminance(foreground), relative_luminance(background))
    darker = min(relative_luminance(foreground), relative_luminance(background))
    return (lighter + 0.05) / (darker + 0.05)


def write_refresh(folder: Path, fetch, fetched_at: str, mutate: str | None = None) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name in fetch.SNAPSHOT_FILES:
        (folder / name).write_bytes(f"{name}-bytes\n".encode())
    document = {
        "fetched_at": fetched_at,
        "snapshot_sha256": {name: sha256(folder / name) for name in fetch.SNAPSHOT_FILES},
        "fred_source": "fredapi",
    }
    (folder / "sources.json").write_text(json.dumps(document), encoding="utf-8")
    if mutate == "replace-csv":
        (folder / "fred_monthly.csv").write_bytes(b"different-csv\n")
    elif mutate == "extra-file":
        (folder / "leftover.csv").write_bytes(b"old\n")
    elif mutate == "drop-file":
        (folder / "bea_pio_oct2026.html").unlink()


class NovemberPcePipelineTests(unittest.TestCase):
    def test_stats_script_runs_before_charts(self):
        names = sorted(
            path.name
            for path in SCRIPTS.glob("*.py")
            if path.name[:2].isdigit()
        )
        self.assertEqual(
            names,
            [
                "01_fetch_data.py",
                "02_clean_data.py",
                "03_compute_stats.py",
                "04_visualizations.py",
            ],
        )
        callout = (POST / "index.qmd").read_text(encoding="utf-8")
        bullets = [
            line
            for line in callout.splitlines()
            if line.startswith("- `scripts/")
        ]
        self.assertEqual(
            [line.split("`")[1] for line in bullets],
            [
                "scripts/01_fetch_data.py",
                "scripts/02_clean_data.py",
                "scripts/03_compute_stats.py",
                "scripts/04_visualizations.py",
            ],
        )

    def test_lock_rejects_a_mixed_snapshot_before_copying(self):
        fetch = load_fetch()
        with tempfile.TemporaryDirectory() as tmp:
            refresh = Path(tmp) / "refresh"
            raw = Path(tmp) / "raw"
            write_refresh(refresh, fetch, "2026-12-24T18:30:00Z", mutate="replace-csv")
            with self.assertRaises(RuntimeError) as caught:
                fetch.promote_snapshot(refresh, raw)
            self.assertIn("mixed snapshot", str(caught.exception))
            self.assertFalse(raw.exists())

    def test_lock_rejects_an_extra_refresh_file(self):
        fetch = load_fetch()
        with tempfile.TemporaryDirectory() as tmp:
            refresh = Path(tmp) / "refresh"
            raw = Path(tmp) / "raw"
            raw.mkdir()
            (raw / "sentinel.txt").write_text("keep", encoding="utf-8")
            write_refresh(refresh, fetch, "2026-12-24T18:30:00Z", mutate="extra-file")
            with self.assertRaises(RuntimeError) as caught:
                fetch.promote_snapshot(refresh, raw)
            self.assertIn("file set", str(caught.exception))
            self.assertEqual((raw / "sentinel.txt").read_text(encoding="utf-8"), "keep")
            self.assertFalse((raw / "sources.json").exists())

    def test_lock_keeps_the_refresh_fetched_at(self):
        fetch = load_fetch()
        with tempfile.TemporaryDirectory() as tmp:
            refresh = Path(tmp) / "refresh"
            raw = Path(tmp) / "raw"
            write_refresh(refresh, fetch, "2026-12-24T18:30:00Z")
            document = fetch.promote_snapshot(refresh, raw)
            locked = json.loads((raw / "sources.json").read_text(encoding="utf-8"))
            self.assertEqual(document["fetched_at"], "2026-12-24T18:30:00Z")
            self.assertEqual(locked["fetched_at"], "2026-12-24T18:30:00Z")
            self.assertEqual(
                locked["snapshot_sha256"]["fred_monthly.csv"],
                sha256(raw / "fred_monthly.csv"),
            )

    def test_source_line_contrast(self):
        text = (POST / "index.qmd").read_text(encoding="utf-8")
        self.assertIn("font-size: 0.74rem; color: #6b6b6b;", text)
        self.assertNotIn("#8a8a8a", text)

    def test_figure_source_contrast_on_white(self):
        css = (POST / "mobile-figures.css").read_text(encoding="utf-8")
        match = re.search(
            r"\.figure-source[^{]*\{[^}]*color:\s*(#[0-9a-fA-F]{6})",
            css,
        )
        self.assertIsNotNone(match, "mobile-figures.css must set .figure-source color")
        ratio = contrast_ratio(match.group(1), "#ffffff")
        self.assertGreaterEqual(ratio, 4.5)

    def test_table_caption_contrast_on_white(self):
        css = (POST / "mobile-figures.css").read_text(encoding="utf-8")
        match = re.search(
            r"caption[^{]*\{[^}]*color:\s*(#[0-9a-fA-F]{6})",
            css,
        )
        self.assertIsNotNone(match, "mobile-figures.css must set table caption color")
        ratio = contrast_ratio(match.group(1), "#ffffff")
        self.assertGreaterEqual(ratio, 4.5)

    def test_refresh_without_key_requires_fred_api_key(self):
        fetch = load_fetch()
        old = __import__("os").environ.pop("FRED_API_KEY", None)
        try:
            with self.assertRaises(RuntimeError) as caught:
                fetch.fetch_fred_monthly()
            self.assertIn("FRED_API_KEY", str(caught.exception))
        finally:
            if old is not None:
                __import__("os").environ["FRED_API_KEY"] = old

    def test_api_fetch_pins_the_release_vintage(self):
        fetch = load_fetch()
        self.assertEqual(fetch.ANALYSIS_VINTAGE, "2026-12-23")
        source = (SCRIPTS / "01_fetch_data.py").read_text(encoding="utf-8")
        self.assertIn("realtime_start=ANALYSIS_VINTAGE", source)
        self.assertIn("realtime_end=ANALYSIS_VINTAGE", source)

    def test_draft_flag_and_headline_stats(self):
        text = (POST / "index.qmd").read_text(encoding="utf-8")
        if POST == DRAFT:
            self.assertIn("draft: true", text)
        stats = json.loads((POST / "stats" / "summary_stats.json").read_text(encoding="utf-8"))
        self.assertEqual(stats["real_pce_yoy"], 2.5)
        self.assertEqual(stats["real_ex_transfer_yoy"], 0.9)
        self.assertEqual(stats["saving_rate"], 4.2)
        self.assertEqual(stats["saving_rate_year_ago"], 4.9)
        self.assertEqual(stats["transfers_nov_dol"], -18.9)
        self.assertEqual(stats["other_transfers_12m_dol"], 3.9)
        self.assertEqual(stats["gov_benefits_12m_dol"], 256.3)
        self.assertEqual(stats["transfers_12m_dol"], 260.2)
        self.assertEqual(stats["other_market_12m_dol"], 376.3)
        self.assertAlmostEqual(
            stats["wages_12m_dol"]
            + stats["interest_12m_dol"]
            + stats["transfers_12m_dol"]
            + stats["other_market_12m_dol"]
            + stats["saving_support_12m_dol"]
            + stats["payments_drag_12m_dol"],
            stats["pce_12m_dol"] - stats["funding_residual_dol"],
            places=1,
        )
        self.assertIn("stats['saving_fig_alt']", text)
        self.assertIn("Transfer receipts", text)
        self.assertNotIn("and other transfers, then subtracts", text)
        self.assertEqual(stats["october_release_date"], "11/25/26")
        self.assertIn(
            'description: "Household purchases ran ahead of market income through November. Ongoing transfers and a lower saving rate covered the twelve-month gap between the two."',
            text,
        )

    def test_fig_alt_has_no_hardcoded_calendar_dates(self):
        text = (POST / "index.qmd").read_text(encoding="utf-8")
        fig_alt_lines = [
            line for line in text.splitlines() if line.lstrip().startswith("#| fig-alt:")
        ]
        self.assertEqual(len(fig_alt_lines), 4)
        month = re.compile(
            r"\b(January|February|March|April|May|June|July|August|"
            r"September|October|November|December)\b"
        )
        year = re.compile(r"\b(?:19|20)\d{2}\b|\b26\b")
        for line in fig_alt_lines:
            self.assertIsNone(month.search(line), line)
            self.assertIsNone(year.search(line), line)
            self.assertIn("stats[", line)


if __name__ == "__main__":
    unittest.main()
