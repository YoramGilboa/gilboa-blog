---
name: blog-post-create
description: Orchestrate a new gilboa.blog data-visualization post from topic through pipeline, charts, prose, review, and human approval. Use when the user asks to create or write a post.
argument-hint: "<topic, optional date, and optional slug>"
---

# Blog post creation

Coordinate the full post workflow without bypassing approval gates.

Resolve the working post per `.github/copilot-instructions.md` **Working post**.
Do not review a live URL when `posts/drafts/` on the current `post/...` branch
is the work.

## 1. Architecture and chart plan

1. Create `posts/drafts/YYYY-MM-DD-slug/` from the template.
2. Create branch `post/YYYY-MM-DD-slug`.
3. Propose:
   - `title` (H1 finding), `description` (thesis or contrast dek), and
     `pagetitle` (Google tab) as three fields per posts.instructions.md;
   - framing (for non-macro one-offs: explicit "this blog is usually
     macro viz; today is a deliberate exception" frame);
   - three to five headline metrics;
   - two to five analytical sections with unnumbered `##` titles (one-offs may
     need more for multi-metric comparison);
   - conclusion with `### What it means for` audience lead-ins when multiple
     reader groups matter.
4. For each chart, list its `fig-` label, purpose, chart type, and required
   FRED IDs, BEA tables, curated files, or public benchmark sources.
5. Flag composite metrics that need peer comparison and underperformance
   subsections.
6. Stop and obtain explicit chart-plan approval before chart implementation
   unless the human already ordered full orchestration.
7. Name the join in **Connect the dots** below. The dek adds that link. It
   does not restate the H1.

## Connect the dots

The join is two or more official facts that are easy to treat as one fact. State each fact, then only the link the release or the stats support.

When two surveys print the same shock in one month, they are different objects. Same-month movement is co-movement. A margin or a basket difference is the link only when that print is in the plan. Do not turn one survey's print into the other's. The leftover after removing food and energy on one index is not the other index's core. Name both baskets.

When a month change and a year rate diverge, plan the twelve-month window: the month that enters and the month that leaves. If the published month is seasonally adjusted and the year rate is not, each box shows both readings and the subtraction uses the unadjusted row. If the picture is drawn for the headline series, the caption says the other series follows the same step. A reader who sees only the figure must get that.

## 2. Data

1. Invoke `blog-data-validate` for every proposed FRED/BEA series.
2. For curated non-FRED posts, still use 01/02/04 and `data/raw/sources.json`
   (see pipelines instructions).
3. Choose inline fetching only for simple, single-source work. Otherwise use:
   - `scripts/01_fetch_data.py`
   - `scripts/02_clean_data.py`
   - optional `scripts/03_visualizations.py`
   - `scripts/04_compute_stats.py`
4. Compute all prose and card values in `stats/summary_stats.json`.
5. Format prose-facing calendar dates in stats as US month/day (e.g. `8/19`).
6. Run the pipeline and verify required keys and date coverage.

Follow `.github/instructions/pipelines.instructions.md`.

## 3. Write

Follow `.github/instructions/posts.instructions.md`:

- complete frontmatter with `draft: true`; set `title`, `description`, and
  `pagetitle` as three fields per posts.instructions.md;
- draft `categories:` from the preferred list in posts.instructions.md;
- reproducing callout says "this post", not "this draft";
- hidden setup, opening then callouts then metric cards;
- approved analytical sections and charts (unnumbered `##` titles);
- inline stats rather than hard-coded key values (every `{python}` backticked);
- dates from stats, US month/day; sparse bold; no single-item bullet lists;
- interpretive captions and standalone `.figure-source` lines;
- dual-meaning chart series labeled; no non-record scatter under frontiers;
- conclusion, audience implications, limitations, methodology, and data date;
- the closing section states the **Connect the dots** join as separate
  sentences. Name the series. Do not open with "Its" for the index. The
  sentence above a multi-line chart names which line is which. A series that
  is only in the prose is not a line on that figure.

## 3b. SEO tags and meta

Follow `.github/skills/blog-seo-tags/SKILL.md` on the draft `index.qmd` after
prose exists and before `blog-chart-review`. It may rewrite `pagetitle:`,
`description:`, and `categories:`. It does not rewrite the H1 `title:`.
Then continue.

## 4. Review

Follow `.github/copilot-instructions.md` **Drafting pace**.

1. Run `python tools/validate_expressions.py <post-dir>` and fix any missing
   stats keys or unbackticked inline expressions before rendering.
2. Render the post qmd once, with frozen cells if the charts already ran.
   Do not render the homepage.
3. Run `python tools/validate_rendered_output.py <post-dir>` and fix any raw
   `{python}`, `NaN`, `undefined`, or `None%` in the rendered HTML.
4. Invoke `blog-chart-review` once, after the last chart change.
5. Invoke `blog-final-review` once.
6. If that review fails, fix the named items together and rerun the failed
   gate once. Owner `seo_tags` means re-run `blog-seo-tags`. Re-open chart
   review only when a fix changes a figure.
7. Require `stats/final_review_status.json` to contain `PASS`. Then stop and
   show the human. Do not rewrite that file for a later sentence edit.

## 5. Human handoff and publication

Report H1 `title`, dek `description`, `pagetitle`, tags, sections, chart
count, key metrics, caveats, final-review status, and rendered HTML path.

While the post is still `posts/drafts/YYYY-MM-DD-slug/` with `draft: true`,
open a draft pull request from `post/YYYY-MM-DD-slug` into `main`. Follow
`docs/pr-review.md`: automatic checks, the downloadable preview, Copilot
review, and the blog-editor score. Pass means overall >= 9.5 and every
component >= 8, with one fix round. Do not merge. Do not push `main`.

Wait for the owner to say publish.

After the owner says publish:

1. remove `draft: true`;
2. move source and freeze output to published paths;
3. rerender;
4. run the repository audit and local release gate;
5. commit on the post branch and push that branch;
6. merge the pull request into `main` (that merge runs `publish.yml`);
7. after the live post returns 200, update project-root `llms.txt`. Follow
   `.github/copilot-instructions.md` Publishing requirements. Do not ask for
   a second approval. Do not edit `robots.txt` unless crawl policy changes.

## After Publish Hook

The publish checklist includes `llms.txt`. Use:

- Live post URL in sitemap form (`https://gilboa.blog/posts/YYYY-MM-DD-slug/`)
- One-line factual note for the bullet (the print or the core claim)

Add that bullet under Latest, move the oldest Latest item into its topic
section, and follow Publishing requirements for the `llms.txt` commit.
Confirm the live file.
