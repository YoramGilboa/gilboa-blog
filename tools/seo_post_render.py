#!/usr/bin/env python3
"""Post-render SEO hygiene for the Quarto website output.

Quarto emits sitemap locs with ``/index.html`` (and sometimes root ``index.html``).
Canonical tags (via ``format.html.canonical-url: true``) already prefer clean URLs
like ``https://gilboa.blog/posts/slug/``. This script rewrites ``sitemap.xml`` so
sitemap suggestions match those canonicals.

It also injects JSON-LD that should stay behind the scenes:

- ``BlogPosting`` on published post pages, built from the rendered title,
  description, date, image, and canonical URL. Pages that already contain
  Article or BlogPosting JSON-LD are left unchanged.
- ``FAQPage`` on ``about.html``, built from the visible FAQ questions and
  answers so the schema stays in sync with the page text.

Run automatically via ``project.post-render`` in ``_quarto.yml``.
Safe to run standalone: ``python tools/seo_post_render.py``.
"""

from __future__ import annotations

import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SITE_DIR = REPO_ROOT / "_site"
SITEMAP = SITE_DIR / "sitemap.xml"
SITE_URL = "https://gilboa.blog"
PERSON_ID = "https://gilboa.blog/#person"
PERSON_NAME = "Yoram Gilboa"
PERSON_URL = "https://gilboa.blog/about.html"
POST_SLUG_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*$")
ARTICLE_MARKER = "gilboa-schema:blogposting"
FAQ_MARKER = "gilboa-schema:faqpage"
EXISTING_ARTICLE_RE = re.compile(
    r'"@type"\s*:\s*"(?:Article|BlogPosting)"',
    re.IGNORECASE,
)
MARKED_BLOCK_RE = re.compile(
    r"\n?<!-- {marker} -->\s*<script type=\"application/ld\+json\">.*?</script>",
    re.DOTALL,
)

# Match <loc>...</loc> bodies; only rewrite absolute gilboa.blog URLs we own.
LOC_RE = re.compile(
    r"(<loc>)(https://gilboa\.blog[^<]*)(</loc>)",
    re.IGNORECASE,
)
HEAD_CLOSE_RE = re.compile(r"</head>", re.IGNORECASE)
TITLE_H1_RE = re.compile(
    r'<h1\b[^>]*class="[^"]*\btitle\b[^"]*"[^>]*>(.*?)</h1>',
    re.IGNORECASE | re.DOTALL,
)
META_RE = re.compile(
    r"<meta\b([^>]*?)/?>",
    re.IGNORECASE | re.DOTALL,
)
CANONICAL_RE = re.compile(
    r'<link\b[^>]*rel=["\']canonical["\'][^>]*>',
    re.IGNORECASE,
)
HREF_RE = re.compile(r'\bhref=["\']([^"\']+)["\']', re.IGNORECASE)
ATTR_RE = re.compile(
    r"""\b([a-zA-Z_:][-a-zA-Z0-9_:.]*)\s*=\s*(?:"([^"]*)"|'([^']*)')"""
)
PUBLISHED_RE = re.compile(
    r'quarto-title-meta-heading">\s*Published\s*</div>\s*'
    r'<div class="quarto-title-meta-contents">\s*<p class="date">(.*?)</p>',
    re.IGNORECASE | re.DOTALL,
)
FAQ_HEADING_RE = re.compile(
    r"<h3\b[^>]*>\s*Frequently asked questions\s*</h3>",
    re.IGNORECASE,
)
NEXT_HEADING_RE = re.compile(r"<h[23]\b", re.IGNORECASE)
PARAGRAPH_RE = re.compile(r"<p\b[^>]*>(.*?)</p>", re.IGNORECASE | re.DOTALL)
STRONG_ONLY_RE = re.compile(
    r"^\s*<strong\b[^>]*>(.*?)</strong>\s*$",
    re.IGNORECASE | re.DOTALL,
)
STRONG_LEAD_RE = re.compile(
    r"^\s*<strong\b[^>]*>(.*?)</strong>\s*(.*)$",
    re.IGNORECASE | re.DOTALL,
)
TAG_RE = re.compile(r"<[^>]+>")
YAML_DATE_RE = re.compile(r'^date:\s*["\']?(\d{4}-\d{2}-\d{2})["\']?\s*$', re.MULTILINE)


def clean_url(url: str) -> str:
    """Map filesystem-style URLs to clean public URLs."""
    url = url.strip()
    # Root index
    if url in {"https://gilboa.blog/index.html", "https://gilboa.blog/index.htm"}:
        return "https://gilboa.blog/"
    # Directory indexes: .../slug/index.html -> .../slug/
    if url.endswith("/index.html"):
        return url[: -len("index.html")]
    if url.endswith("/index.htm"):
        return url[: -len("index.htm")]
    return url


def rewrite_sitemap(path: Path) -> int:
    if not path.is_file():
        print(f"seo_post_render: no sitemap at {path}, skipping", file=sys.stderr)
        return 0

    original = path.read_text(encoding="utf-8")
    changes = 0

    def repl(match: re.Match[str]) -> str:
        nonlocal changes
        before = match.group(2)
        after = clean_url(before)
        if after != before:
            changes += 1
        return f"{match.group(1)}{after}{match.group(3)}"

    rewritten = LOC_RE.sub(repl, original)
    if changes:
        path.write_text(rewritten, encoding="utf-8", newline="\n")
    print(f"seo_post_render: rewrote {changes} sitemap URL(s) in {path}")
    return changes


def visible_text(fragment: str) -> str:
    text = TAG_RE.sub(" ", fragment)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def parse_attrs(blob: str) -> dict[str, str]:
    attrs: dict[str, str] = {}
    for match in ATTR_RE.finditer(blob):
        value = match.group(2) if match.group(2) is not None else match.group(3)
        attrs[match.group(1).lower()] = value or ""
    return attrs


def meta_attrs(page: str) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    for match in META_RE.finditer(page):
        found.append(parse_attrs(match.group(1)))
    return found


def meta_value(page: str, *, name: str | None = None, prop: str | None = None) -> str | None:
    for attrs in meta_attrs(page):
        if name and attrs.get("name", "").lower() == name.lower():
            value = html.unescape(attrs.get("content", "")).strip()
            return value or None
        if prop and attrs.get("property", "").lower() == prop.lower():
            value = html.unescape(attrs.get("content", "")).strip()
            return value or None
    return None


def canonical_url(page: str) -> str | None:
    match = CANONICAL_RE.search(page)
    if not match:
        return None
    href = HREF_RE.search(match.group(0))
    if not href:
        return None
    return clean_url(html.unescape(href.group(1)).strip())


def headline_from_page(page: str) -> str | None:
    match = TITLE_H1_RE.search(page)
    if not match:
        return None
    return visible_text(match.group(1)) or None


def iso_date(value: str) -> str | None:
    text = html.unescape(value).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return text
    for fmt in ("%B %d, %Y", "%b %d, %Y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def date_published(page: str, source_qmd: Path | None = None) -> str | None:
    dcterms = meta_value(page, name="dcterms.date")
    if dcterms:
        parsed = iso_date(dcterms)
        if parsed:
            return parsed
    match = PUBLISHED_RE.search(page)
    if match:
        parsed = iso_date(visible_text(match.group(1)))
        if parsed:
            return parsed
    if source_qmd and source_qmd.is_file():
        yaml_match = YAML_DATE_RE.search(source_qmd.read_text(encoding="utf-8-sig"))
        if yaml_match:
            return yaml_match.group(1)
    return None


def json_ld_script(payload: dict) -> str:
    body = json.dumps(payload, ensure_ascii=False, indent=2)
    return f'<script type="application/ld+json">\n{body}\n</script>'


def marked_block(marker: str, payload: dict) -> str:
    return f"<!-- {marker} -->\n{json_ld_script(payload)}"


def upsert_marked_block(page: str, marker: str, payload: dict) -> str:
    block = marked_block(marker, payload)
    pattern = re.compile(
        MARKED_BLOCK_RE.pattern.format(marker=re.escape(marker)),
        re.DOTALL,
    )
    if pattern.search(page):
        return pattern.sub(lambda _: "\n" + block, page, count=1)
    if not HEAD_CLOSE_RE.search(page):
        raise ValueError("HTML page is missing </head>")
    return HEAD_CLOSE_RE.sub(lambda _: block + "\n</head>", page, count=1)


def article_payload(page: str, source_qmd: Path | None = None) -> dict:
    headline = headline_from_page(page)
    canonical = canonical_url(page)
    published = date_published(page, source_qmd)
    missing = [
        name
        for name, value in (
            ("headline", headline),
            ("canonical URL", canonical),
            ("datePublished", published),
        )
        if not value
    ]
    if missing:
        raise ValueError("missing " + ", ".join(missing))

    payload: dict = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": headline,
        "datePublished": published,
        "author": {
            "@type": "Person",
            "@id": PERSON_ID,
            "name": PERSON_NAME,
            "url": PERSON_URL,
        },
        "publisher": {"@id": PERSON_ID},
        "url": canonical,
        "mainEntityOfPage": {"@type": "WebPage", "@id": canonical},
    }
    description = meta_value(page, name="description")
    if description:
        payload["description"] = description
    image = meta_value(page, prop="og:image")
    if image:
        payload["image"] = image
    return payload


def inject_article_schema(page: str, source_qmd: Path | None = None) -> str:
    if EXISTING_ARTICLE_RE.search(page) and ARTICLE_MARKER not in page:
        return page
    return upsert_marked_block(page, ARTICLE_MARKER, article_payload(page, source_qmd))


def faq_pairs_from_page(page: str) -> list[tuple[str, str]]:
    heading = FAQ_HEADING_RE.search(page)
    if not heading:
        raise ValueError("About page is missing the FAQ heading")
    rest = page[heading.end() :]
    next_heading = NEXT_HEADING_RE.search(rest)
    section = rest[: next_heading.start()] if next_heading else rest

    pairs: list[tuple[str, str]] = []
    pending_question: str | None = None
    pending_answer: list[str] = []

    def flush() -> None:
        nonlocal pending_question, pending_answer
        if pending_question and pending_answer:
            pairs.append((pending_question, " ".join(pending_answer).strip()))
        pending_question = None
        pending_answer = []

    for raw in PARAGRAPH_RE.findall(section):
        strong_only = STRONG_ONLY_RE.match(raw)
        if strong_only:
            flush()
            pending_question = visible_text(strong_only.group(1))
            continue
        lead = STRONG_LEAD_RE.match(raw)
        if lead and visible_text(lead.group(1)).endswith("?"):
            flush()
            pending_question = visible_text(lead.group(1))
            answer = visible_text(lead.group(2))
            if answer:
                pending_answer.append(answer)
            continue
        if pending_question:
            text = visible_text(raw)
            if text:
                pending_answer.append(text)
    flush()
    if len(pairs) < 1:
        raise ValueError("About FAQ section has no question and answer pairs")
    return pairs


def faq_payload(page: str) -> dict:
    entities = []
    for question, answer in faq_pairs_from_page(page):
        entities.append(
            {
                "@type": "Question",
                "name": question,
                "acceptedAnswer": {"@type": "Answer", "text": answer},
            }
        )
    canonical = canonical_url(page) or f"{SITE_URL}/about.html"
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "url": canonical,
        "mainEntity": entities,
    }


def inject_faq_schema(page: str) -> str:
    return upsert_marked_block(page, FAQ_MARKER, faq_payload(page))


def published_post_html(site_dir: Path) -> list[Path]:
    posts_root = site_dir / "posts"
    if not posts_root.is_dir():
        return []
    found: list[Path] = []
    for html_path in sorted(posts_root.glob("*/index.html")):
        slug = html_path.parent.name
        if POST_SLUG_RE.fullmatch(slug):
            found.append(html_path)
    return found


def source_qmd_for_post(html_path: Path, repo_root: Path) -> Path:
    return repo_root / "posts" / html_path.parent.name / "index.qmd"


def write_if_changed(path: Path, original: str, updated: str) -> bool:
    if updated == original:
        return False
    path.write_text(updated, encoding="utf-8", newline="\n")
    return True


def inject_site_schema(site_dir: Path, repo_root: Path) -> tuple[int, int]:
    articles = 0
    skipped = 0
    for html_path in published_post_html(site_dir):
        original = html_path.read_text(encoding="utf-8")
        try:
            updated = inject_article_schema(
                original, source_qmd_for_post(html_path, repo_root)
            )
        except ValueError as exc:
            raise SystemExit(f"seo_post_render: {html_path}: {exc}") from exc
        if updated == original and EXISTING_ARTICLE_RE.search(original):
            skipped += 1
            continue
        if write_if_changed(html_path, original, updated):
            articles += 1

    about = site_dir / "about.html"
    faqs = 0
    if about.is_file():
        original = about.read_text(encoding="utf-8")
        try:
            updated = inject_faq_schema(original)
        except ValueError as exc:
            raise SystemExit(f"seo_post_render: {about}: {exc}") from exc
        if write_if_changed(about, original, updated):
            faqs = 1
    else:
        print(f"seo_post_render: no about.html at {about}, skipping FAQ schema", file=sys.stderr)

    print(
        "seo_post_render: injected BlogPosting on "
        f"{articles} post(s), left {skipped} existing Article/BlogPosting page(s), "
        f"FAQPage updates: {faqs}"
    )
    return articles, faqs


def main() -> int:
    rewrite_sitemap(SITEMAP)
    inject_site_schema(SITE_DIR, REPO_ROOT)
    robots = SITE_DIR / "robots.txt"
    if robots.is_file():
        text = robots.read_text(encoding="utf-8")
        if "/posts/drafts/" not in text:
            print(
                "seo_post_render: WARNING robots.txt missing Disallow for /posts/drafts/",
                file=sys.stderr,
            )
    else:
        print("seo_post_render: WARNING no robots.txt in _site/", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
