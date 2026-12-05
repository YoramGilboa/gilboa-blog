import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import lint_post
from tools.changed_drafts import classify_draft_changes
from tools.preview_pr_comment import MARKER, build_comment, find_comment_id, validated_slugs


ROOT = Path(__file__).resolve().parents[1]


class DraftChangeTests(unittest.TestCase):
    def test_classify_draft_paths(self):
        slugs, qmds = classify_draft_changes(
            [
                "posts/drafts/2026-01-02-second/stats/summary_stats.json",
                "posts/drafts/2026-01-01-first/index.qmd",
                "posts/drafts/2026-01-01-first/scripts/01_fetch_data.py",
                "posts/drafts/_template/index.qmd",
                "posts/drafts/_metadata.yml",
                "posts/drafts/.gitkeep",
                "posts/2026-01-01-live/index.qmd",
                "posts/drafts/../outside/index.qmd",
                "posts/drafts/bad slug/index.qmd",
                "posts/preview/2026-01-01-first/index.qmd",
            ]
        )
        self.assertEqual(slugs, ["2026-01-01-first", "2026-01-02-second"])
        self.assertEqual(qmds, ["posts/drafts/2026-01-01-first/index.qmd"])

    def test_comment_lists_artifact_and_server(self):
        body = build_comment(
            ["2026-01-01-example"],
            "https://github.com/example/gilboa-blog/actions/runs/7",
        )
        self.assertIn(MARKER, body)
        self.assertIn("preview-2026-01-01-example", body)
        self.assertIn("posts/preview/2026-01-01-example/index.html", body)
        self.assertIn("python -m http.server 8000", body)
        self.assertIn("http://127.0.0.1:8000/posts/preview/2026-01-01-example/", body)
        self.assertIn("gh-pages", body)
        self.assertNotIn("\u2014", body)
        self.assertNotIn("\u2013", body)

    def test_find_comment_id_uses_marker(self):
        comments = [
            {"id": 1, "body": "hello"},
            {"id": 9, "body": f"note\n{MARKER}\nmore"},
        ]
        self.assertEqual(find_comment_id(comments, MARKER), 9)
        self.assertIsNone(find_comment_id(comments, "missing"))

    def test_validated_slugs_rejects_unsafe_names(self):
        self.assertEqual(validated_slugs('["2026-01-01-ok"]'), ["2026-01-01-ok"])
        with self.assertRaises(RuntimeError):
            validated_slugs('["_template"]')
        with self.assertRaises(RuntimeError):
            validated_slugs('["a/b"]')

    def test_discover_published_skips_preview_and_drafts(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for rel in (
                "posts/2026-01-01-real/index.qmd",
                "posts/drafts/2026-01-02-draft/index.qmd",
                "posts/preview/index.qmd",
                "posts/preview/2026-01-03-copy/index.qmd",
            ):
                path = root / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("---\ntitle: T\n---\n", encoding="utf-8")
            with patch.object(lint_post, "REPO_ROOT", root):
                found = [path.relative_to(root).as_posix() for path in lint_post.discover_published()]
        self.assertEqual(found, ["posts/2026-01-01-real/index.qmd"])

    def test_project_excludes_preview_from_render_and_git(self):
        quarto = (ROOT / "_quarto.yml").read_text(encoding="utf-8")
        gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("!posts/drafts/**", quarto)
        self.assertIn("!posts/preview/**", quarto)
        self.assertIn("posts/preview/", gitignore)
        self.assertIn("_freeze/posts/preview/", gitignore)

    def test_stage_preview_copies_draft_and_rejects_bad_slug(self):
        script = ROOT / "tools" / "stage_preview.sh"
        self.assertTrue(os.access(script, os.X_OK))
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            draft = root / "posts" / "drafts" / "2026-01-01-example"
            draft.mkdir(parents=True)
            (draft / "index.qmd").write_text("---\ndraft: true\n---\nBody\n", encoding="utf-8")
            (draft / "stats").mkdir()
            (draft / "stats" / "summary_stats.json").write_text("{}\n", encoding="utf-8")
            freeze = root / "_freeze" / "posts" / "preview" / "draft" / "index"
            freeze.mkdir(parents=True)
            (freeze / "stale.txt").write_text("old", encoding="utf-8")

            env = {**os.environ, "PREVIEW_ROOT": str(root)}
            bad = subprocess.run(
                ["bash", str(script), "../escape", "draft"],
                check=False,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertNotEqual(bad.returncode, 0)
            self.assertFalse((root / "posts" / "preview").exists())

            copied = subprocess.run(
                ["bash", str(script), "2026-01-01-example", "draft"],
                check=False,
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(copied.returncode, 0, copied.stderr)
            dest = root / "posts" / "preview" / "draft" / "index.qmd"
            self.assertTrue(dest.is_file())
            self.assertIn("draft: true", dest.read_text(encoding="utf-8"))
            self.assertTrue((root / "posts" / "preview" / "draft" / "stats" / "summary_stats.json").is_file())
            self.assertFalse((root / "_freeze" / "posts" / "preview").exists())

    def test_preview_scripts_are_executable(self):
        for rel in (
            ".devcontainer/post-create.sh",
            "tools/install_quarto.sh",
            "tools/install_source_sans.sh",
            "tools/stage_preview.sh",
            "tools/preview_draft.sh",
            "tools/render_draft_preview.sh",
        ):
            path = ROOT / rel
            self.assertTrue(path.is_file(), rel)
            self.assertTrue(os.access(path, os.X_OK), rel)

    def test_new_docs_have_no_unicode_dashes(self):
        paths = [
            ROOT / "docs" / "pr-review.md",
            ROOT / ".github" / "pull_request_template.md",
            ROOT / ".github" / "instructions" / "review.instructions.md",
            ROOT / ".github" / "workflows" / "pr-checks.yml",
            ROOT / ".github" / "workflows" / "pr-preview.yml",
            ROOT / "tools" / "preview_pr_comment.py",
            ROOT / "tools" / "changed_drafts.py",
            ROOT / "tools" / "preview_draft.sh",
            ROOT / "tools" / "render_draft_preview.sh",
            ROOT / "tools" / "stage_preview.sh",
            ROOT / "tools" / "install_quarto.sh",
            ROOT / "tools" / "install_source_sans.sh",
            ROOT / ".devcontainer" / "devcontainer.json",
            ROOT / ".devcontainer" / "post-create.sh",
        ]
        for path in paths:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("\u2014", text, path.name)
            self.assertNotIn("\u2013", text, path.name)


if __name__ == "__main__":
    unittest.main()
