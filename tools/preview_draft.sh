#!/usr/bin/env bash
# Recreate posts/preview/draft from a draft slug and start Quarto preview.
# Usage: tools/preview_draft.sh <slug>
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "Usage: tools/preview_draft.sh <slug>" >&2
  exit 1
fi

slug=$1
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
bash "${root}/tools/stage_preview.sh" "$slug" draft

if ! command -v quarto >/dev/null 2>&1; then
  echo "Quarto is not on PATH. Rebuild the dev container to install Quarto 1.11.9." >&2
  exit 1
fi

echo "Open /posts/preview/draft/"
exec quarto preview "${root}/posts/preview/draft/index.qmd" -M draft:false
