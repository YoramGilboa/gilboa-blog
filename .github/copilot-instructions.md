# gilboa.blog repository instructions

This is the repository-wide operating model. More specific rules:

- `.github/instructions/posts.instructions.md` — post prose and charts
- `.github/instructions/pipelines.instructions.md` — post data pipelines
- `.github/instructions/site.instructions.md` — About, navbar, theme, SEO tabs
- `.github/skills/` — Copilot creation and review workflows
- `~/.grok/skills/blog-*` — Grok factory skills (keep aligned with this file)

## Project

gilboa.blog is a Quarto data-visualization site published to GitHub Pages.
Posts combine QMD prose, Python, matplotlib or seaborn, and committed Quarto
freeze output.

Primary lane: US macro data (CPI, labor, Fed, PPI, BTOS) with reproducible
pipelines. Occasional high-signal one-offs (e.g. open-weight AI / sovereign AI)
are allowed when the human requests them; open with an explicit one-off frame
and keep a chartable data spine. House writing/chart rules live in
`.github/instructions/posts.instructions.md`. Site chrome rules live in
`.github/instructions/site.instructions.md`.

## Working directory

The Git root is `gilboa-blog/` (the folder that contains `_quarto.yml`). Never
treat `tests/` or a post folder as the repo root. Report absolute paths when
creating or editing `.qmd` files.

## Repository rules

- Use one Git repository and one root `.venv`.
- Never create a repository or virtual environment inside a post.
- Commit `_freeze/`; never commit `_site/`, local Quarto caches, or `generated/`
  factory notes.
- Commit each post's `index.qmd`, scripts, stats, images, required source or
  cleaned data, and matching `_freeze/` entry.
- Do not commit regenerable top-level FRED series caches under
  `posts/*/data/*.csv`.
- Do not modify unrelated published posts during new-post work.
- Preserve published folder names because they are public URLs.

## Working post

When the user says "the latest post" or "this post", resolve the target in
this order:

1. The `post/YYYY-MM-DD-slug` branch and `posts/drafts/YYYY-MM-DD-slug/` if
   that draft exists.
2. Otherwise the newest folder under `posts/` that is not `drafts/`.

Do not score or edit a published post while a matching draft is the working
copy. If both a draft and a live post exist, use the draft unless the user
named the live URL.

## Authoring workflow

1. Create branch `post/YYYY-MM-DD-slug`.
2. Copy `posts/drafts/_template/` to `posts/drafts/YYYY-MM-DD-slug/`.
3. Propose the section and chart plan before writing chart code.
4. Draft with `draft: true`.
5. Validate data series before building or changing a pipeline.
6. Run preflight while drafting:
   - `bash scripts/check_post.sh posts/drafts/YYYY-MM-DD-slug/index.qmd --allow-draft`
   - PowerShell: `.\scripts\check_post.ps1 posts\drafts\YYYY-MM-DD-slug\index.qmd -AllowDraft`
7. Run `blog-seo-tags` on the draft (`pagetitle:`, `description:`, and
   `categories:`; not the H1 `title:`), then one `blog-chart-review` after
   the charts are stable, then one `blog-final-review`.
8. Open a draft pull request into `main` while the post is still under
   `posts/drafts/`. Follow `docs/pr-review.md` for checks, the preview
   artifact, Copilot review, and the blog-editor score.
9. After the owner says publish, remove `draft: true`, move the post and
   freeze cache to published paths, and rerender.
10. Run the local release gate, commit on the post branch, and push that
    branch only:
    - `bash scripts/local_release_gate.sh posts/YYYY-MM-DD-slug/index.qmd`
    Do not push `main`. Merging the pull request is what updates `main`.

## Site and experiment workflow

1. Site chrome, About, homepage, theme, or SEO-only front matter: branch
   `site/<name>` (not `post/...`).
2. Do not merge to `main` until the human signs off.
3. Do not undraft or run `check_post` for site-only work. Freeze a published
   post when its YAML `title`, `description`, `pagetitle`, or `categories`
   changed.
4. After sign-off, use **Publishing site changes** below.

## Orchestration

Grok factory order (do not skip SEO meta):

`blog-topic-selection` → `blog-post-architect` → `blog-data-engineer` →
`blog-viz-specialist` → `blog-narrative-writer` → `blog-seo-tags`
(`pagetitle:`, `description:`, `categories:`; not H1 `title:`) →
`blog-editor` → human OK → `blog-publish`.

Copilot factory order is `.github/skills/blog-post-create/SKILL.md` (same
SEO step as 3b). The prompt `.github/prompts/new-post.prompt.md` launches
that skill.

## Drafting pace

Render the charts once, when the chart code is finished. Render the
canonical post page once, at the review gate. Show sentence edits in
`index.qmd` and wait until that section is stable before rendering again.
Render again only when a number, a chart, or a sentence the human asked to
see on the page has changed.

A prose-only render reuses frozen cell output. Render that post qmd only.
Do not render the homepage, and do not edit `_quarto.yml` to put a draft on
the listing. Before the release audit, delete a leftover
`_freeze/posts/drafts/<slug>/` from a preview.

Take one desktop look at the charts after the last chart change. A later
prose edit does not reopen the chart gate.

One editor gate and one final-review file. Fold external notes in before
that gate. If the gate fails, fix the named items together and re-score
once. Do not rescore, and do not rewrite `stats/final_review_status.json`,
after each paragraph. If the bar is met, stop and show the human. Do not
ask which skill is next when the review already named an owner. `seo_tags`
owns pagetitle, description, and categories. Re-open chart review only when
a fix changes a figure.

In sessions longer than ~15 turns, suggest the user run /compact after post approval and before publishing.

Ready for human review is not published. Publish only after the owner says
publish on the pull request. See `docs/pr-review.md`.

## Path and artifact contract

- While drafting, create and update post files only under
  `posts/drafts/YYYY-MM-DD-slug/`.
- For published posts, source files live under `posts/YYYY-MM-DD-slug/`.
- Rendered review HTML is read from `_site/posts/.../index.html`.
- Do not treat source-folder `index.html` files as canonical review artifacts.

## Guardrails

- `python tools/lint_post.py <post-dir>` checks one post.
- `python tools/lint_post.py --staged` is the pre-commit check.
- `python tools/lint_post.py --all` is the CI lint gate.
- `python tools/audit_repository.py` checks repository hygiene.
- Post pull request review: `.github/instructions/review.instructions.md`
  and `docs/pr-review.md`.
- `scripts/check_post.*` runs per-post preflight and rendering.
- `scripts/local_release_gate.sh` blocks publishing without a passing final
  review artifact.

These tools check form and repository state. Visual quality and analytical
truth still require the chart and final-review skills.

## Local preview

Standard review server:

```powershell
quarto preview --port 4200 --no-browser
```

On Windows the watcher often serves a stale page or a `Quarto Render Error`
(`Bad resource ID` / Sass cache) for root pages such as `about.qmd`.

- Never `quarto render` while preview is holding files (locks `_freeze` / `_site`).
- After a site-page edit: stop preview **and** leftover `deno`/`quarto` on port
  4200, `quarto render <file>`, restart preview.
- Before telling the human localhost is updated, fetch the preview URL and
  confirm the new copy. Reject bodies that contain `Quarto Render Error`.
- When asked to stop preview, kill the process **and** anything still listening
  on 4200.

Drafts are not on that server. The render list excludes `posts/drafts/**`,
and `website.draft-mode: gone` makes `quarto preview posts/drafts/<slug>/index.qmd`
emit no page. Use `bash tools/preview_draft.sh <slug>` and open
`/posts/preview/draft/`. That copy is gitignored and excluded from render.

## Interaction contracts

- If the user asks for raw generated QMD output only, return content without
  writing files unless they explicitly ask to save it.
- When files are created or moved, always report final absolute paths.
- In `[[PLAN]]` mode, use read-only analysis only. Do not run mutating file or
  shell actions until approval is granted.
- If a required tool is unavailable, return one concise blocked status and wait
  for new user direction instead of repeating completion messages.

## Review scoring convention

- When both presentation quality and release-readiness are discussed, report
  them as separate scores or clearly separated assessments.
- If these assessments diverge, include a one-line explanation of the gap.

## Skills

- `blog-post-create`: orchestrate a post from topic through human review
- `blog-data-validate`: validate FRED and BEA identifiers and freshness
- `blog-seo-tags`: set YAML `pagetitle:`, `description:`, and `categories:` after prose, before review
- `blog-chart-review`: visual-only desktop and mobile chart QA
- `blog-final-review`: non-visual accuracy, flow, and consistency gate
- External Grok skills (when present): topic-selection, architect,
  data-engineer, viz-specialist, narrative-writer, seo-tags, editor, publish

## Publishing requirements

Before merging a post into `main`, confirm:

- lint, repository audit, preflight, chart review, and final review pass;
- `stats/final_review_status.json` contains `PASS`;
- all inline values render (no raw `{python}` left in HTML) and all chart
  captions have source lines;
- every inline expression is fully backticked in `index.qmd`;
- the homepage card has one description and a valid preview image;
- `_freeze/` has only current outputs for the post, and no leftover
  `_freeze/posts/drafts/<slug>/`;
- no unverified `# MANUAL:`, placeholder, or TODO value ships;
- the data-currency note is accurate;
- draft factory artifacts (`generated/*` reviews, `regen_charts.py`) are not
  required in the published commit.

Publish only after the owner says publish. Then undraft, move out of
`posts/drafts/`, freeze, gate, and commit the post plus freeze on the pull
request branch. Merging that pull request updates `main` and runs
`publish.yml`. Verify Actions.

After the live post returns 200 with the new H1 and `<title>`, update
project-root `llms.txt` in the same publish. Do not ask again. Add the post
under Latest with the sitemap URL and no `index.html`, plus a one-line print.
Move the oldest Latest item into Inflation, Labor market, Fed policy and
growth, or Optional. Leave `robots.txt` unchanged unless crawl policy changes.
Commit only `llms.txt`, push `main`, watch `publish.yml`, then confirm
`https://gilboa.blog/llms.txt` is HTTP 200 and starts with `# gilboa.blog`,
and that `OAI-SearchBot` gets HTTP 200 for the post URL.

Grok: `blog-publish` post mode. Copilot: this checklist.

## Publishing site changes

Use this path for About, `_quarto.yml`, homepage chrome, CSS/theme, or SEO-only
post front matter. Do **not** undraft or run `check_post`.

If `title`, `description`, `pagetitle`, or `categories` change on a published
`index.qmd`, re-render that post and commit `_freeze/posts/<slug>/`. Quarto
stores that YAML inside freeze `html.json`. A YAML-only commit will not update
the live `<title>` tag.

1. Commit only the signed-off files on `site/<name>`. Never `_site/`, never
   `generated/`, never leftover `index.html` next to a post.
2. `git checkout main` && `git pull origin main`.
3. Merge `site/<name>` into `main` locally (prefer fast-forward).
4. Only then `git push origin main`. Pushing the experiment branch alone does
   not update gilboa.blog.
5. `gh run list --workflow=publish.yml --limit 3` then
   `gh run watch <run-id> --exit-status`.
6. Fetch live URLs and confirm the new strings (not only HTTP 200):
   `https://gilboa.blog/`, `/about.html`, and any edited posts. For a post YAML
   change, confirm the live `<title>` tag matches `pagetitle:`.

## Terminal output hygiene

- Pipe long-running or verbose commands through `| tail -n 30`
  (renders, `git push`, freeze runs).
- Use `gh run watch <run-id> --exit-status | tail -n 20`; never dump the
  full Actions log into chat.
- For `quarto render`, capture to a log file and show only the last 30
  lines plus any ERROR lines: `quarto render ... 2>&1 | tee /tmp/render.log | tail -n 30`.

Grok: `blog-publish` site mode. Keep `site/<name>` after merge unless asked to
delete it.
