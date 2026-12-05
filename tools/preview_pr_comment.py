#!/usr/bin/env python3
"""Create or update the draft-preview comment on a pull request.

Reads SLUGS_JSON, RUN_URL, PR_NUMBER, GITHUB_REPOSITORY, and GITHUB_TOKEN.
Does not print the token. A later run updates the comment that contains the
marker instead of posting a second copy.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request

MARKER = "<!-- draft-preview -->"
API = "https://api.github.com"
SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
# GITHUB_TOKEN comments are authored by this bot, not by a person.
WORKFLOW_BOT_LOGIN = "github-actions[bot]"


def build_comment(slugs: list[str], run_url: str) -> str:
    """Instructions for opening a rendered draft from the Actions artifact."""
    lines = [
        MARKER,
        "",
        "## Draft preview",
        "",
        "Rendered HTML for the changed drafts is attached to this workflow run.",
        "It is not published to gh-pages or gilboa.blog.",
        "",
        f"Run: {run_url}",
        "",
        "Artifacts (kept 14 days):",
        "",
    ]
    for slug in slugs:
        lines.append(
            f"- `{slug}`: download `preview-{slug}`. "
            f"Page file: `posts/preview/{slug}/index.html`. "
            f"After you serve the site, open `http://127.0.0.1:8000/posts/preview/{slug}/`."
        )
    lines.extend(
        [
            "",
            "How to open one:",
            "",
            "1. Download the artifact from the run link and unzip it.",
            "2. The zip root is the rendered site (the same layout as `_site`). "
            "If the zip has a single top folder, enter it. You should see `index.html` and `posts/`.",
            "3. Styles, figures, and navbar links are relative to that site root, "
            "so keep the folders intact. You can open `posts/preview/<slug>/index.html` directly "
            "for the article and figures.",
            "4. Quarto loads some scripts as modules. Those do not run from a `file://` page. "
            "From the unzipped site root, serve it and use the local URL instead:",
            "",
            "```bash",
            "python -m http.server 8000",
            "```",
            "",
            "5. Open `http://127.0.0.1:8000/posts/preview/<slug>/`.",
            "",
            "Links that already point at `https://gilboa.blog/` leave the artifact and open the live site.",
            "",
        ]
    )
    return "\n".join(lines)


def marker_is_standalone(body: str, marker: str) -> bool:
    """True when the marker is a whole line, not a quote inside a sentence."""
    return any(line.strip() == marker for line in body.splitlines())


def is_workflow_bot(comment: dict) -> bool:
    user = comment.get("user") or {}
    return user.get("login") == WORKFLOW_BOT_LOGIN


def find_comment_id(comments: list[dict], marker: str) -> int | None:
    for comment in comments:
        if not is_workflow_bot(comment):
            continue
        body = comment.get("body") or ""
        if not marker_is_standalone(body, marker):
            continue
        comment_id = comment.get("id")
        if isinstance(comment_id, int):
            return comment_id
    return None


def github_request(method: str, url: str, token: str, payload: dict | None = None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    req.add_header("User-Agent", "gilboa-blog-preview")
    if payload is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub API {method} failed with HTTP {exc.code}: {detail}") from exc


def list_comments(repo: str, pr_number: str, token: str) -> list[dict]:
    comments: list[dict] = []
    for page in range(1, 11):
        url = f"{API}/repos/{repo}/issues/{pr_number}/comments?per_page=100&page={page}"
        batch = github_request("GET", url, token)
        if not batch:
            break
        comments.extend(batch)
        if len(batch) < 100:
            break
    return comments


def upsert_comment(repo: str, pr_number: str, token: str, body: str) -> str:
    existing = find_comment_id(list_comments(repo, pr_number, token), MARKER)
    if existing is None:
        github_request(
            "POST",
            f"{API}/repos/{repo}/issues/{pr_number}/comments",
            token,
            {"body": body},
        )
        return "created"
    github_request(
        "PATCH",
        f"{API}/repos/{repo}/issues/comments/{existing}",
        token,
        {"body": body},
    )
    return "updated"


def validated_slugs(raw: str) -> list[str]:
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"SLUGS_JSON is not JSON: {exc}") from exc
    if not isinstance(parsed, list) or not all(isinstance(item, str) for item in parsed):
        raise RuntimeError("SLUGS_JSON must be a list of strings.")
    slugs: list[str] = []
    for slug in parsed:
        if SLUG_RE.fullmatch(slug) is None or slug.startswith("_"):
            raise RuntimeError(f"Refusing to comment with an unsafe slug: {slug}")
        slugs.append(slug)
    return slugs


def main() -> int:
    raw_slugs = os.environ.get("SLUGS_JSON", "[]")
    try:
        slugs = validated_slugs(raw_slugs)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if not slugs:
        print("No draft previews to announce.")
        return 0

    missing = [
        name
        for name in ("RUN_URL", "PR_NUMBER", "GITHUB_REPOSITORY", "GITHUB_TOKEN")
        if not os.environ.get(name)
    ]
    if missing:
        print(f"Missing environment: {', '.join(missing)}", file=sys.stderr)
        return 1

    body = build_comment(slugs, os.environ["RUN_URL"])
    try:
        action = upsert_comment(
            os.environ["GITHUB_REPOSITORY"],
            os.environ["PR_NUMBER"],
            os.environ["GITHUB_TOKEN"],
            body,
        )
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(f"Preview comment {action} for {len(slugs)} draft(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
