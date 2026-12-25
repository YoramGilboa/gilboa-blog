"""Regression tests for the fig-alt post-render expander."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "expand_fig_alt", ROOT / "tools" / "expand_fig_alt.py"
)
expand = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(expand)


class ExpandFigAltTests(unittest.TestCase):
    def test_two_encoded_placeholders_expand_separately(self):
        stats = {
            "real_gap_fig_alt": "Real gap chart.",
            "saving_fig_alt": "Saving rate chart.",
        }
        page = (
            '<img alt="{python} stats[&#39;real_gap_fig_alt&#39;]">'
            '<img alt="{python} stats[&#39;saving_fig_alt&#39;]">'
        )
        updated = expand.expand_html(page, stats, Path("index.html"))
        self.assertIn('alt="Real gap chart."', updated)
        self.assertIn('alt="Saving rate chart."', updated)
        self.assertNotIn("{python}", updated)
        self.assertNotIn("real_gap_fig_alt", updated)

    def test_html_replacement_escapes_quotes_and_ampersands(self):
        stats = {"saving_fig_alt": 'Household "saving" & income.'}
        page = '<img alt="{python} stats[&#39;saving_fig_alt&#39;]">'
        updated = expand.expand_html(page, stats, Path("index.html"))
        self.assertIn('alt="Household &quot;saving&quot; &amp; income."', updated)
        self.assertNotIn('alt="Household "saving"', updated)


if __name__ == "__main__":
    unittest.main()
