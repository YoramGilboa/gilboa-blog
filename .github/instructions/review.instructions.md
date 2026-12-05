---
applyTo: "posts/**/*.qmd,posts/**/scripts/**/*.py,posts/**/stats/summary_stats.json"
---

# Code review for posts

Use this when a pull request changes a post. House rules stay in the files
below. Flag violations. Do not restate those rules, and do not invent missing
facts to fill a gap.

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
