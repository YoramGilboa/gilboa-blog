# Pull request review

Posts reach `main` through a pull request. Merging that pull request is the
push that runs `.github/workflows/publish.yml`. Do not push `main` yourself.

## Flow

1. Branch `post/<slug>` from `main`. Keep the post in `posts/drafts/<slug>/`
   with `draft: true`.
2. Open a draft pull request into `main`.
3. Automatic checks run (`.github/workflows/pr-checks.yml`). If a draft folder
   changed, `.github/workflows/pr-preview.yml` uploads a rendered site artifact.
4. Copilot code review uses `.github/instructions/review.instructions.md` on
   post files. It points at the house rules. It does not replace them.
5. The blog editor posts a score as a pull request comment. Pass means the
   overall score is at least 9.5 and every component is at least 8. If it
   fails, fix the named items once and ask for one new score. Do not keep
   rescoring.
6. When the owner says publish, remove `draft: true`, move the folder to
   `posts/<slug>/`, refresh `_freeze/`, and push the same branch. A draft
   that listed `../../../styles.css` was counting on the extra `drafts/`
   folder. The site project already includes `styles.css`. Drop that
   relative path, or rewrite it to `../../styles.css`, before the move.
   `mobile-figures.css` sits next to the post and does not change.
7. Merge the pull request. `publish.yml` deploys `main` to `gh-pages`.

The checklist in `.github/pull_request_template.md` matches these steps.

## Checks

`pr-checks.yml` runs on every pull request to `main`. It does not deploy and
it does not use secrets. The commands match the start of `publish.yml`:

```bash
python tools/lint_post.py --all
python -m unittest discover -s tests -v
python tools/audit_repository.py
```

It also lints each changed `posts/drafts/<slug>/index.qmd` by passing those
paths to `tools/lint_post.py` (strict mode). `--all` does not scan drafts.
`_template` is not a draft post.

Python is 3.11, the same version `publish.yml` uses. `requirements.txt` needs
Python >= 3.11 because of pandas 3.

## Downloadable preview

For each changed folder under `posts/drafts/` (not `_template`), the preview
workflow copies it to `posts/preview/<slug>`, installs Quarto 1.11.9, the
Python requirements, and Source Sans Pro, renders the frozen site, then
renders that page with `-M draft:false`. The same copy step is
`tools/stage_preview.sh`. The artifact name is `preview-<slug>`. It is the
`_site` tree, kept 14 days. Nothing is published to `gh-pages`.

`FRED_API_KEY` is not provided. Published pages reuse committed `_freeze/`.
A draft executes because the preview path has no freeze. Commit the inputs
that execution needs. A fetch that requires a key fails the preview job.

How to read an artifact:

1. Open the workflow run and download `preview-<slug>`.
2. Unzip it. The zip root is the rendered site. If there is a single top
   folder, enter it. You should see `index.html` and `posts/`.
3. Styles, figures, and navbar links are relative to that root. Keep the
   folders intact. The article is `posts/preview/<slug>/index.html`.
4. Quarto module scripts do not run from a `file://` page. From the unzipped
   site root:

```bash
python -m http.server 8000
```

5. Open `http://127.0.0.1:8000/posts/preview/<slug>/`.

Links that already point at `https://gilboa.blog/` open the live site.

This repository is public. Anyone who can open the Actions run can download
the artifact. The HTML is still off gilboa.blog.

## Codespace

`.devcontainer/devcontainer.json` uses the Python 3.12 dev container image.
On create, `.devcontainer/post-create.sh` installs Quarto 1.11.9, runs
`pip install -r requirements.txt`, installs Source Sans Pro into `~/.fonts`,
installs Carlito (`fonts-crosextra-carlito`), and clears
`~/.cache/matplotlib`. Source Sans Pro is the verified 2.040 zip (TTF files
under `*/TTF/`). Without that family, matplotlib writes
`findfont: Font family Source Sans Pro not found` into the page. Chart code
still asks for Calibri. fontconfig aliases that name to Carlito, and
matplotlib rewrites the request, because it matches the family stored in
the font file. Microsoft Calibri is not installed.

Preview one draft locally:

```bash
bash tools/preview_draft.sh YYYY-MM-DD-slug
```

The script recreates `posts/preview/draft` from `posts/drafts/<slug>` and
runs `quarto preview posts/preview/draft/index.qmd -M draft:false`. Open
`/posts/preview/draft/`. `quarto preview` on the draft path itself fails with
`No output created` because of `website.draft-mode: gone`.

`posts/preview/` and `_freeze/posts/preview/` are gitignored. The preview
copy stays in the Quarto project so the rendered page is
`_site/posts/preview/<slug>/index.html` and uses the site theme. A normal
render does not publish that article: the copy keeps `draft: true` and
`website.draft-mode` is gone. `tools/audit_repository.py` does not treat
that tree as a published post. A tracked file under either path fails the
audit (`tracked-preview`).

## What the owner still sets

- Actions must be allowed to run on pull requests.
- The preview job needs `actions: write` so it can upload artifacts. The
  comment job needs `pull-requests: write` on a same-repository pull request.
  A fork pull request skips the comment, because that token cannot write.
  An organization policy that blocks the scopes will fail the job.
- Copilot code review has to be enabled for the repository if Copilot should
  apply `.github/instructions/review.instructions.md`.
- Codespace create needs network access to `github.com` for the Quarto package
  and the font zip.
