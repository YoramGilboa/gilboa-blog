"""Regression tests for sitemap cleanup and JSON-LD post-render injection."""

from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "seo_post_render", ROOT / "tools" / "seo_post_render.py"
)
seo = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(seo)


POST_HTML = """<!DOCTYPE html>
<html>
<head>
<title>November 2026 PPI</title>
<meta name="dcterms.date" content="2026-12-17">
<meta name="description" content="Why did pump prices fall less than refinery prices in November?">
<meta property="og:image" content="https://gilboa.blog/posts/2026-12-17-november-ppi/images/gate-pump-margin.png">
<link rel="canonical" href="https://gilboa.blog/posts/2026-12-17-november-ppi/">
</head>
<body>
<h1 class="title">Refinery Gasoline Fell 15.6%. The Pump Fell 8.6%.</h1>
<div class="quarto-title-meta-heading">Published</div>
<div class="quarto-title-meta-contents">
<p class="date">December 17, 2026</p>
</div>
</body>
</html>
"""

EXISTING_BLOGPOSTING_HTML = """<!DOCTYPE html>
<html>
<head>
<title>June 2026 Dot Plot</title>
<link rel="canonical" href="https://gilboa.blog/posts/2026-06-20-fed-dot-plot-june-2026-hawkish-shift/">
<script type="application/ld+json">
{"@type": "BlogPosting", "headline": "June 2026 Dot Plot: 40 bp Hawkish Shift"}
</script>
</head>
<body>
<h1 class="title">June 2026 Dot Plot: 40 bp Hawkish Shift</h1>
</body>
</html>
"""

ABOUT_HTML = """<!DOCTYPE html>
<html>
<head>
<title>About Yoram Gilboa: How to Read CPI, PPI, and PCE Reports</title>
<link rel="canonical" href="https://gilboa.blog/about.html">
</head>
<body>
<h3 id="frequently-asked-questions">Frequently asked questions</h3>
<p><strong>How do I read the CPI report?</strong></p>
<p>Start with the monthly change.</p>
<p><strong>Can I reproduce the charts?</strong></p>
<p>Yes. Most posts include the full Python pipeline.</p>
<h3 id="elsewhere">Elsewhere</h3>
</body>
</html>
"""


def extract_json_ld(page: str) -> list[dict]:
    blocks = []
    needle = '<script type="application/ld+json">'
    start = 0
    while True:
        i = page.find(needle, start)
        if i < 0:
            break
        j = page.find("</script>", i)
        payload = page[i + len(needle) : j].strip()
        blocks.append(json.loads(payload))
        start = j + len("</script>")
    return blocks


class SeoPostRenderTests(unittest.TestCase):
    def test_clean_url_strips_index_html(self):
        self.assertEqual(
            seo.clean_url("https://gilboa.blog/posts/slug/index.html"),
            "https://gilboa.blog/posts/slug/",
        )
        self.assertEqual(
            seo.clean_url("https://gilboa.blog/index.html"),
            "https://gilboa.blog/",
        )

    def test_inject_blogposting_from_rendered_post(self):
        updated = seo.inject_article_schema(POST_HTML)
        blocks = extract_json_ld(updated)
        self.assertEqual(len(blocks), 1)
        article = blocks[0]
        self.assertEqual(article["@type"], "BlogPosting")
        self.assertEqual(
            article["headline"],
            "Refinery Gasoline Fell 15.6%. The Pump Fell 8.6%.",
        )
        self.assertEqual(article["datePublished"], "2026-12-17")
        self.assertEqual(
            article["description"],
            "Why did pump prices fall less than refinery prices in November?",
        )
        self.assertEqual(
            article["image"],
            "https://gilboa.blog/posts/2026-12-17-november-ppi/images/gate-pump-margin.png",
        )
        self.assertEqual(
            article["url"],
            "https://gilboa.blog/posts/2026-12-17-november-ppi/",
        )
        self.assertEqual(
            article["mainEntityOfPage"]["@id"],
            "https://gilboa.blog/posts/2026-12-17-november-ppi/",
        )
        self.assertEqual(article["author"]["@id"], "https://gilboa.blog/#person")
        self.assertEqual(article["author"]["name"], "Yoram Gilboa")

    def test_double_quoted_description_keeps_embedded_apostrophe(self):
        description = (
            "BEA's annual update cut July core PCE from 3.3% to 3.0%, "
            "set August at 3.0%, and revised Q2 GDP to 2.2%."
        )
        page = POST_HTML.replace(
            'content="Why did pump prices fall less than refinery prices in November?"',
            f'content="{description}"',
        )
        updated = seo.inject_article_schema(page)
        article = extract_json_ld(updated)[0]
        self.assertEqual(article["description"], description)
        self.assertIn("BEA's annual update", article["description"])
        self.assertNotEqual(article["description"], "BEA")

    def test_date_published_falls_back_to_visible_published_line(self):
        page = POST_HTML.replace(
            '<meta name="dcterms.date" content="2026-12-17">\n',
            "",
        )
        self.assertEqual(seo.date_published(page), "2026-12-17")

    def test_existing_blogposting_is_left_unchanged(self):
        updated = seo.inject_article_schema(EXISTING_BLOGPOSTING_HTML)
        self.assertEqual(updated, EXISTING_BLOGPOSTING_HTML)

    def test_article_injection_is_idempotent(self):
        once = seo.inject_article_schema(POST_HTML)
        twice = seo.inject_article_schema(once)
        self.assertEqual(once, twice)
        self.assertEqual(len(extract_json_ld(twice)), 1)

    def test_faqpage_matches_visible_questions_and_answers(self):
        updated = seo.inject_faq_schema(ABOUT_HTML)
        faq = extract_json_ld(updated)[0]
        self.assertEqual(faq["@type"], "FAQPage")
        names = [item["name"] for item in faq["mainEntity"]]
        answers = [item["acceptedAnswer"]["text"] for item in faq["mainEntity"]]
        self.assertEqual(
            names,
            ["How do I read the CPI report?", "Can I reproduce the charts?"],
        )
        self.assertEqual(
            answers,
            [
                "Start with the monthly change.",
                "Yes. Most posts include the full Python pipeline.",
            ],
        )

    def test_site_injection_writes_about_and_posts(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp) / "_site"
            repo = Path(tmp)
            post_dir = site / "posts" / "2026-12-17-november-ppi"
            post_dir.mkdir(parents=True)
            (post_dir / "index.html").write_text(POST_HTML, encoding="utf-8")
            existing_dir = site / "posts" / "2026-06-20-fed-dot-plot-june-2026-hawkish-shift"
            existing_dir.mkdir(parents=True)
            (existing_dir / "index.html").write_text(
                EXISTING_BLOGPOSTING_HTML, encoding="utf-8"
            )
            (site / "about.html").write_text(ABOUT_HTML, encoding="utf-8")
            articles, faqs = seo.inject_site_schema(site, repo)
            self.assertEqual(articles, 1)
            self.assertEqual(faqs, 1)
            post_page = (post_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn("gilboa-schema:blogposting", post_page)
            about_page = (site / "about.html").read_text(encoding="utf-8")
            self.assertIn("gilboa-schema:faqpage", about_page)
            existing_page = (existing_dir / "index.html").read_text(encoding="utf-8")
            self.assertEqual(existing_page, EXISTING_BLOGPOSTING_HTML)


if __name__ == "__main__":
    unittest.main()
