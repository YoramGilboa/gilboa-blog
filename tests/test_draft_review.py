import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import lint_post
from tools.calibri_carlito import retarget_families, retarget_prop
from tools.changed_drafts import classify_draft_changes, existing_drafts, git_diff_paths
from tools.preview_pr_comment import MARKER, WORKFLOW_BOT_LOGIN, build_comment, find_comment_id, validated_slugs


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

    def test_find_comment_id_matches_only_the_workflow_bot(self):
        bot = {"login": WORKFLOW_BOT_LOGIN, "type": "Bot"}
        human = {"login": "ada", "type": "User"}
        comments = [
            {"id": 1, "user": human, "body": f"See the marker {MARKER} in the bot comment."},
            {"id": 2, "user": human, "body": f"{MARKER}\nI pasted the marker on its own line."},
            {"id": 3, "user": bot, "body": f"The marker is {MARKER} inside a sentence."},
            {"id": 9, "user": bot, "body": f"{MARKER}\n## Draft preview\n"},
        ]
        self.assertEqual(find_comment_id(comments, MARKER), 9)
        self.assertIsNone(find_comment_id(comments, "missing"))

    def test_deleted_draft_file_is_previewed_until_the_post_is_gone(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            draft = root / "posts" / "drafts" / "2026-01-01-example"
            (draft / "scripts").mkdir(parents=True)
            (draft / "index.qmd").write_text("draft\n", encoding="utf-8")
            script = draft / "scripts" / "01_fetch_data.py"
            script.write_text("fetch\n", encoding="utf-8")
            env = {**os.environ, "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com",
                   "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com"}

            def git(*args: str) -> None:
                subprocess.run(["git", *args], cwd=root, check=True, env=env, capture_output=True, text=True)

            git("init", "-b", "main")
            git("add", ".")
            git("commit", "-m", "add draft")
            script.unlink()
            git("add", "-A")
            git("commit", "-m", "drop script")
            paths = git_diff_paths("HEAD~1", "HEAD", root)
            self.assertIn("posts/drafts/2026-01-01-example/scripts/01_fetch_data.py", paths)
            slugs, _qmds = existing_drafts(*classify_draft_changes(paths), root)
            self.assertEqual(slugs, ["2026-01-01-example"])

            (draft / "index.qmd").unlink()
            git("add", "-A")
            git("commit", "-m", "drop draft")
            paths = git_diff_paths("HEAD~1", "HEAD", root)
            slugs, qmds = existing_drafts(*classify_draft_changes(paths), root)
            self.assertEqual(slugs, [])
            self.assertEqual(qmds, [])

    def test_rename_and_unicode_paths_still_select_the_draft(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "posts" / "drafts" / "2026-01-01-source"
            dest = root / "posts" / "drafts" / "2026-01-02-dest"
            (source / "data" / "raw").mkdir(parents=True)
            (dest).mkdir(parents=True)
            (source / "index.qmd").write_text("source\n", encoding="utf-8")
            (dest / "index.qmd").write_text("dest\n", encoding="utf-8")
            moved = source / "data" / "raw" / "series.csv"
            moved.write_text("1\n", encoding="utf-8")
            cafe = source / "data" / "raw" / "café.csv"
            cafe.write_text("a\n", encoding="utf-8")
            env = {
                **os.environ,
                "GIT_AUTHOR_NAME": "Test",
                "GIT_AUTHOR_EMAIL": "test@example.com",
                "GIT_COMMITTER_NAME": "Test",
                "GIT_COMMITTER_EMAIL": "test@example.com",
            }

            def git(*args: str) -> None:
                subprocess.run(
                    ["git", *args],
                    cwd=root,
                    check=True,
                    env=env,
                    capture_output=True,
                    text=True,
                )

            git("init", "-b", "main")
            git("config", "core.quotepath", "true")
            git("add", ".")
            git("commit", "-m", "add drafts")
            (dest / "data" / "raw").mkdir(parents=True)
            moved.rename(dest / "data" / "raw" / "series.csv")
            cafe.write_text("b\n", encoding="utf-8")
            git("add", "-A")
            git("commit", "-m", "move series and edit cafe")
            paths = git_diff_paths("HEAD~1", "HEAD", root)
            self.assertIn("posts/drafts/2026-01-01-source/data/raw/series.csv", paths)
            self.assertIn("posts/drafts/2026-01-02-dest/data/raw/series.csv", paths)
            self.assertIn("posts/drafts/2026-01-01-source/data/raw/café.csv", paths)
            self.assertFalse(any(path.startswith('"') for path in paths))
            slugs, _qmds = existing_drafts(*classify_draft_changes(paths), root)
            self.assertEqual(slugs, ["2026-01-01-source", "2026-01-02-dest"])

    def test_calibri_request_becomes_carlito(self):
        self.assertEqual(retarget_families(["Calibri", "Arial"]), ["Carlito", "Arial"])
        self.assertEqual(retarget_prop("Calibri"), "Carlito")
        self.assertEqual(retarget_prop("Calibri:weight=bold"), "Carlito:weight=bold")
        self.assertEqual(retarget_prop(["Calibri"]), ["Carlito"])
        self.assertEqual(retarget_prop("Source Sans Pro"), "Source Sans Pro")

        class _Prop:
            def __init__(self):
                self.family = ["Calibri"]

            def get_family(self):
                return self.family

            def set_family(self, families):
                self.family = families

        prop = _Prop()
        retarget_prop(prop)
        self.assertEqual(prop.family, ["Carlito"])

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

    def test_preview_stays_in_the_project_and_out_of_git(self):
        quarto = (ROOT / "_quarto.yml").read_text(encoding="utf-8")
        gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("!posts/drafts/**", quarto)
        self.assertNotIn("!posts/preview/**", quarto)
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
            "tools/install_calibri_alias.sh",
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
            ROOT / "tools" / "install_calibri_alias.sh",
            ROOT / "tools" / "calibri_carlito.py",
            ROOT / ".github" / "skills" / "blog-post-create" / "SKILL.md",
            ROOT / ".devcontainer" / "devcontainer.json",
            ROOT / ".devcontainer" / "post-create.sh",
        ]
        for path in paths:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("\u2014", text, path.name)
            self.assertNotIn("\u2013", text, path.name)


if __name__ == "__main__":
    unittest.main()
