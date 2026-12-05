#!/usr/bin/env bash
# Copy posts/drafts/<slug> to posts/preview/<dest> and drop preview freeze.
# freeze: true would otherwise reuse another draft's output at the same path.
# Usage: tools/stage_preview.sh <slug> <dest>
set -euo pipefail

if [[ $# -ne 2 ]]; then
  echo "Usage: tools/stage_preview.sh <slug> <dest>" >&2
  exit 1
fi

slug=$1
dest_name=$2
slug_re='^[A-Za-z0-9][A-Za-z0-9._-]*$'
if [[ ! $slug =~ $slug_re || ! $dest_name =~ $slug_re ]]; then
  echo "Slug and dest must be a single safe path segment." >&2
  exit 1
fi

# PREVIEW_ROOT is for tests. Normal use is the repository that holds this script.
if [[ -n ${PREVIEW_ROOT:-} ]]; then
  root="$PREVIEW_ROOT"
else
  root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
fi
src="${root}/posts/drafts/${slug}"
dest="${root}/posts/preview/${dest_name}"

if [[ ! -f "${src}/index.qmd" ]]; then
  echo "No draft at posts/drafts/${slug}/index.qmd" >&2
  exit 1
fi

case "$dest" in
  "${root}/posts/preview/"*) ;;
  *)
    echo "Refusing to write outside posts/preview: ${dest}" >&2
    exit 1
    ;;
esac

rm -rf "$dest" "${root}/_freeze/posts/preview"
mkdir -p "${root}/posts/preview"
cp -a "$src" "$dest"
echo "$dest"
