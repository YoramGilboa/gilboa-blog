#!/usr/bin/env python3
"""Fill chart fig-alt text from each post's stats after Quarto writes HTML.

Quarto copies `#| fig-alt:` into the page as literal text. It does not run
inline Python there. This post-render step replaces `{python} stats['key']`
in figure alt attributes and in freeze metadata with the matching string
from stats/summary_stats.json.
"""

from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EXPR = re.compile(
    r"\{python\} stats\[\\?(?:'|&#39;)([A-Za-z0-9_]+)(?:\\'|&#39;|')\]"
)


def load_stats(post_dir: Path) -> dict | None:
    path = post_dir / "stats" / "summary_stats.json"
    if not path.is_file():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise SystemExit(f"stats file is not an object: {path}")
    return payload


def expand_text(text: str, stats: dict, source: Path, escape_html: bool = False) -> str:
    def replace_key(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in stats:
            raise SystemExit(f"{source}: fig-alt stats key '{key}' is missing")
        value = stats[key]
        if not isinstance(value, str):
            raise SystemExit(f"{source}: fig-alt stats key '{key}' is not a string")
        if escape_html:
            return html.escape(value, quote=True)
        return value

    return EXPR.sub(replace_key, text)


def expand_html(page: str, stats: dict, source: Path) -> str:
    return expand_text(page, stats, source, escape_html=True)


def pandoc_fig_alt(value: str) -> str:
    """Quote a fig-alt value so Pandoc Markdown attributes stay balanced."""
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'fig-alt="{escaped}"'


def read_pandoc_attr_value(markdown: str, start: int) -> tuple[str, int] | None:
    """Read a single- or double-quoted Pandoc attribute value.

    start points at the opening quote. Returns the unescaped value and the
    index just after the closing quote.
    """
    if start >= len(markdown) or markdown[start] not in "'\"":
        return None
    quote = markdown[start]
    chars: list[str] = []
    index = start + 1
    while index < len(markdown):
        char = markdown[index]
        if char == "\\" and index + 1 < len(markdown):
            chars.append(markdown[index + 1])
            index += 2
            continue
        if char == quote:
            return "".join(chars), index + 1
        chars.append(char)
        index += 1
    return None


def expand_freeze_markdown(markdown: str, stats: dict, source: Path) -> str:
    """Expand fig-alt placeholders and rewrite each attribute with safe quotes."""
    pieces: list[str] = []
    cursor = 0
    needle = "fig-alt="
    while True:
        found = markdown.find(needle, cursor)
        if found < 0:
            pieces.append(markdown[cursor:])
            break
        pieces.append(markdown[cursor:found])
        parsed = read_pandoc_attr_value(markdown, found + len(needle))
        if parsed is None:
            pieces.append(needle)
            cursor = found + len(needle)
            continue
        value, end = parsed
        if EXPR.search(value) is None:
            pieces.append(markdown[found:end])
            cursor = end
            continue
        expanded = expand_text(value, stats, source, escape_html=False)
        pieces.append(pandoc_fig_alt(expanded))
        cursor = end
    return "".join(pieces)


def expand_freeze(markdown_json: str, stats: dict, source: Path) -> str:
    payload = json.loads(markdown_json)
    markdown = payload.get("result", {}).get("markdown")
    if not isinstance(markdown, str):
        return markdown_json
    updated = expand_freeze_markdown(markdown, stats, source)
    if updated == markdown:
        return markdown_json
    payload["result"]["markdown"] = updated
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def post_dir_for_site_html(html_path: Path) -> Path | None:
    try:
        relative = html_path.resolve().relative_to((REPO_ROOT / "_site").resolve())
    except ValueError:
        return None
    if relative.name != "index.html":
        return None
    candidate = REPO_ROOT / relative.parent
    if (candidate / "stats" / "summary_stats.json").is_file():
        return candidate
    return None


def post_dir_for_review_html(html_path: Path) -> Path | None:
    if html_path.name != "index.html" or html_path.parent.name != ".review-site":
        return None
    post_dir = html_path.parent.parent
    if (post_dir / "stats" / "summary_stats.json").is_file():
        return post_dir
    return None


def post_dir_for_freeze(freeze_json: Path) -> Path | None:
    parts = freeze_json.resolve().parts
    if freeze_json.name != "html.json" or freeze_json.parent.name != "execute-results":
        return None
    # Repo freeze: _freeze/posts/.../index/execute-results/html.json
    try:
        relative = freeze_json.resolve().relative_to((REPO_ROOT / "_freeze").resolve())
        post_rel = relative.parents[2]
        candidate = REPO_ROOT / post_rel
        if (candidate / "stats" / "summary_stats.json").is_file():
            return candidate
    except ValueError:
        pass
    # Draft-local freeze: posts/drafts/<slug>/_freeze/index/execute-results/html.json
    if "_freeze" in freeze_json.parts:
        freeze_root = freeze_json
        while freeze_root.name != "_freeze" and freeze_root != freeze_root.parent:
            freeze_root = freeze_root.parent
        post_dir = freeze_root.parent
        if (post_dir / "stats" / "summary_stats.json").is_file():
            return post_dir
    return None


def rewrite_file(path: Path, stats: dict, kind: str) -> bool:
    original = path.read_text(encoding="utf-8")
    if kind == "html":
        updated = expand_html(original, stats, path)
    else:
        updated = expand_freeze(original, stats, path)
    if updated == original:
        return False
    path.write_text(updated, encoding="utf-8")
    return True


def candidate_html() -> list[tuple[Path, Path]]:
    found: list[tuple[Path, Path]] = []
    site = REPO_ROOT / "_site"
    if site.is_dir():
        for html_path in site.rglob("index.html"):
            post_dir = post_dir_for_site_html(html_path)
            if post_dir is not None:
                found.append((html_path, post_dir))
    drafts = REPO_ROOT / "posts" / "drafts"
    if drafts.is_dir():
        for html_path in drafts.glob("*/.review-site/index.html"):
            post_dir = post_dir_for_review_html(html_path)
            if post_dir is not None:
                found.append((html_path, post_dir))
    return found


def candidate_freeze() -> list[tuple[Path, Path]]:
    found: list[tuple[Path, Path]] = []
    roots = [REPO_ROOT / "_freeze"]
    drafts = REPO_ROOT / "posts" / "drafts"
    if drafts.is_dir():
        roots.extend(drafts.glob("*/_freeze"))
    for root in roots:
        if not root.is_dir():
            continue
        for freeze_json in root.rglob("execute-results/html.json"):
            post_dir = post_dir_for_freeze(freeze_json)
            if post_dir is not None:
                found.append((freeze_json, post_dir))
    return found


def main() -> int:
    changed = 0
    for path, post_dir in candidate_html():
        stats = load_stats(post_dir)
        if stats is None:
            continue
        if rewrite_file(path, stats, "html"):
            changed += 1
            print(f"expand_fig_alt: updated {path.relative_to(REPO_ROOT)}")
    for path, post_dir in candidate_freeze():
        stats = load_stats(post_dir)
        if stats is None:
            continue
        if rewrite_file(path, stats, "freeze"):
            changed += 1
            print(f"expand_fig_alt: updated {path.relative_to(REPO_ROOT)}")
    if changed == 0:
        print("expand_fig_alt: no fig-alt expressions to expand")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
