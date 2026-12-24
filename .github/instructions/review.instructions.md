---
applyTo: "posts/**/*.qmd,posts/**/scripts/**/*.py,posts/**/stats/summary_stats.json,posts/**/*.css,styles.css,posts/**/logs/*.md,tests/**/*.py,llms.txt"
---

# Code review for posts

Use this when a pull request changes a post. House rules stay in the files
below. Flag violations. Do not restate those rules, and do not invent missing
facts to fill a gap.

This file is a second pair of eyes for GitHub Copilot alongside `@blog-editor`.
Prioritize data accuracy, accounting logic, and reader clarity.

- `.github/instructions/posts.instructions.md` for **Frontmatter**,
  **Reader-facing years**, **Writing**, and **Chart blocks**
- `.github/instructions/pipelines.instructions.md` for fetch scripts and
  `stats/summary_stats.json`

## Flag

- An em dash or en dash anywhere in reader-facing text. That includes the
  body, tables, cards, callouts, chart ticks and in-chart labels, `fig-cap`,
  `fig-alt`, `image-alt`, and source lines. See **Writing**.
- A number in the post that is not read from that post's
  `stats/summary_stats.json`. Flag a hardcoded figure in prose, cards,
  captions, or alt text. See **Writing** and **Metric cards**.
- A print, FRED series id, or date that was not taken from that post's stats
  or a cited primary source. Do not invent any of them. Dates in prose follow
  **Dates in prose**. Series ids follow the pipeline instructions.
- A reader-facing year that breaks **Reader-facing years**.
- A chart chunk missing `fig-alt` or `fig-cap`. Caption and source-line rules
  are in **Chart blocks**.
- Frontmatter that breaks **Frontmatter** (`title`, `description`,
  `pagetitle`, no `subtitle`).

## Voice and readability

- Flag AI-sounding cadence: choppy "Not X. Y." crutches, repetitive short
  declarative bursts, and mechanical transitions.
- Flag an economic term used near the top without a quick plain-English
  explanation. Example: "transfers".
- Flag inline FRED series IDs that clutter body prose. Those IDs belong in
  Quarto footnotes (`^[FRED series \`ID\`.]`), Methodology, and chart source
  lines.

## Analytical and accounting logic

Flag a claim that mismatches the window or the series. Examples:

- Attributing a one-month timing swing to a 12-month gap.
- Listing a component such as wages as covering a gap above market income
  when that component is part of market income.
- Dropping a seasonally adjusted versus unadjusted distinction.
- Mixing receipts and payments across monthly and yearly stats keys.

## Top-of-post anti-repetition

Review `title`, `description`, opening paragraphs, and stat tiles as one
unit. Flag sentences or number checklists repeated across layers.

- `title` hooks.
- `description` states the thesis or contrast for SEO in 150 to 160
  characters and does not echo `title`.
- The opening moves into mechanism and stakes.
- Stat tiles carry the scoreboard.

## Mobile layout and tables

- Flag chart CSS that forces wide horizontal scroll, or that clips endpoints
  or labels on a 400px screen, instead of scaling to the column
  (`width: 100%; max-width: 100%; height: auto`).
- Flag a missing table caption.
- Flag an unnecessary mobile scroll note.

## Publish readiness and pipeline traps

- Flag a test that locates real post artifacts and hardcodes
  `posts/drafts/<slug>/` instead of resolving both the draft path and the
  published path. Intentional draft-only fixtures, such as
  `tests/test_audit_repository.py` or `tests/test_draft_review.py`, stay
  draft-only.
- Flag `../../../styles.css` left in a promoted post under `posts/<slug>/`.
- Flag a `--refresh` path that fails to pin FRED `realtime_start` and
  `realtime_end` to the release vintage.
- Flag a chart script that reads `stats/summary_stats.json` and runs before
  that file is written. A chart script that reads only cleaned data may run
  as `03_visualizations.py` before `04_compute_stats.py`, matching
  pipelines.instructions.md.
- Flag `llms.txt` modified on a draft branch, or drifting from `description`
  at publish.
- Flag a wrong release date in `logs/pipeline_log.md`.

## Signal to noise

Post at most one comment per distinct issue on a given line. Do not post
duplicate comments. Prioritize data accuracy, accounting logic, and reader
clarity over style nitpicks.
