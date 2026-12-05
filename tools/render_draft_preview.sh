#!/usr/bin/env bash
# Render the published site, then one draft at posts/preview/<slug>/.
# The site render runs first so the draft copy cannot enter the project render.
# Usage: tools/render_draft_preview.sh <slug>
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "Usage: tools/render_draft_preview.sh <slug>" >&2
  exit 1
fi

slug=$1
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$root" || exit 1

if ! command -v quarto >/dev/null 2>&1; then
  echo "Quarto is not on PATH." >&2
  exit 1
fi

echo "Rendering the frozen site."
quarto render

echo "Staging posts/drafts/${slug} at posts/preview/${slug}."
bash "${root}/tools/stage_preview.sh" "$slug" "$slug"

echo "Rendering the draft page with draft:false."
quarto render "${root}/posts/preview/${slug}/index.qmd" -M draft:false

html="${root}/_site/posts/preview/${slug}/index.html"
if [[ ! -f "$html" ]]; then
  echo "Preview page was not written: ${html}" >&2
  echo "A project render writes that file. A standalone render writes index.html beside the source." >&2
  exit 1
fi
if ! grep -q 'site_libs/' "$html"; then
  echo "Preview page is missing the site theme: ${html}" >&2
  exit 1
fi

echo "Open posts/preview/${slug}/index.html from the rendered site."
