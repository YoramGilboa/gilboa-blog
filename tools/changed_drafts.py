#!/usr/bin/env python3
"""List draft posts changed between two git revisions.

Used by the pull request workflows. A draft slug is the folder name under
posts/drafts/, excluding scaffolds whose names start with an underscore
(_template, and any other private folder).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def find_repo_root() -> Path:
    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError("Run this tool inside the blog repository.")
    return Path(result.stdout.strip()).resolve()


def classify_draft_changes(paths: list[str]) -> tuple[list[str], list[str]]:
    """Return (sorted slugs, sorted index.qmd paths) from git diff paths.

    Any file under posts/drafts/<slug>/ counts as a changed draft. Only an
    index.qmd path is returned in the second list, which is what lint_post.py
    accepts.
    """
    slugs: set[str] = set()
    qmds: set[str] = set()
    for raw in paths:
        path = raw.replace("\\", "/").lstrip("./")
        parts = path.split("/")
        if len(parts) < 4 or parts[0] != "posts" or parts[1] != "drafts":
            continue
        slug = parts[2]
        if slug.startswith("_") or SLUG_RE.fullmatch(slug) is None:
            continue
        slugs.add(slug)
        qmd = f"posts/drafts/{slug}/index.qmd"
        if path == qmd:
            qmds.add(qmd)
    return sorted(slugs), sorted(qmds)


def git_diff_paths(base: str, head: str, repo_root: Path | None = None) -> list[str]:
    """Return changed paths under posts/drafts between two revisions.

    ``-z`` keeps non-ASCII names unquoted. ``--no-renames`` lists both the
    removed source path and the added destination path. ``D`` keeps a deleted
    script, data file, or image. ``existing_drafts()`` still drops a slug
    whose ``index.qmd`` is gone, so a removed draft is not rendered.
    """
    root = repo_root if repo_root is not None else find_repo_root()
    result = subprocess.run(
        [
            "git",
            "diff",
            "--name-only",
            "-z",
            "--no-renames",
            "--diff-filter=ACMRD",
            base,
            head,
            "--",
            "posts/drafts",
        ],
        cwd=root,
        check=False,
        capture_output=True,
    )
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip() or "git diff failed"
        raise RuntimeError(detail)
    paths: list[str] = []
    for raw in result.stdout.split(b"\0"):
        if not raw:
            continue
        paths.append(raw.decode("utf-8").replace("\\", "/"))
    return paths


def existing_drafts(slugs: list[str], qmds: list[str], repo_root: Path) -> tuple[list[str], list[str]]:
    kept_slugs = [
        slug
        for slug in slugs
        if (repo_root / "posts" / "drafts" / slug / "index.qmd").is_file()
    ]
    kept_qmds = [path for path in qmds if (repo_root / path).is_file()]
    return kept_slugs, kept_qmds


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="List draft posts changed between two git revisions.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--json-slugs", action="store_true", help="Print a JSON list of draft slugs.")
    mode.add_argument("--qmd", action="store_true", help="Print changed draft index.qmd paths.")
    parser.add_argument("base", help="Base revision (pull request base SHA).")
    parser.add_argument("head", help="Head revision (checked out merge commit).")
    args = parser.parse_args(argv)

    try:
        root = find_repo_root()
        slugs, qmds = classify_draft_changes(git_diff_paths(args.base, args.head, root))
        slugs, qmds = existing_drafts(slugs, qmds, root)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    if args.json_slugs:
        print(json.dumps(slugs, separators=(",", ":")))
    else:
        for path in qmds:
            print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
