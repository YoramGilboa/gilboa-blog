## Summary

<!-- What changed, and which draft slug if this is a post. -->

## Checklist

- [ ] Post work is on `post/<slug>`, and the draft stays in `posts/drafts/<slug>/` with `draft: true` until the owner says publish
- [ ] Pull request checks passed (lint, unit tests, repository audit, and lint of any changed `posts/drafts/<slug>/index.qmd`)
- [ ] For each changed draft, artifact `preview-<slug>` was opened from the unzipped site (`posts/preview/<slug>/index.html`, or `python -m http.server` from that site root)
- [ ] Copilot review comments are resolved (`.github/instructions/review.instructions.md`)
- [ ] Blog-editor score is posted on this pull request. Pass: overall >= 9.5 and every component >= 8. One fix round, then stop
- [ ] The owner said publish before merge
- [ ] This diff does not add `posts/preview/`, `_site/`, or a direct push to `main`

Site-only pull requests can leave the preview and editor-score items unchecked and say so in the summary.
