#!/usr/bin/env bash
# Install Source Sans Pro TTFs into ~/.fonts and clear the matplotlib cache.
# Charts request this family. Without it, matplotlib writes
# "findfont: Font family Source Sans Pro not found" into the rendered page.
set -euo pipefail

url="https://github.com/adobe-fonts/source-sans/releases/download/2.040R-ro%2F1.090R-it/source-sans-pro-2.040R-ro-1.090R-it.zip"

run_root() {
  if [[ $(id -u) -eq 0 ]]; then
    DEBIAN_FRONTEND=noninteractive "$@"
  else
    sudo DEBIAN_FRONTEND=noninteractive "$@"
  fi
}

need=()
command -v curl >/dev/null 2>&1 || need+=(curl)
command -v unzip >/dev/null 2>&1 || need+=(unzip)
command -v fc-cache >/dev/null 2>&1 || need+=(fontconfig)
if [[ ${#need[@]} -gt 0 ]]; then
  run_root apt-get update
  run_root apt-get install -y ca-certificates "${need[@]}"
fi

font_dir="${HOME}/.fonts"
mkdir -p "$font_dir"

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
curl -fsSL -o "${work}/source-sans.zip" "$url"
unzip -q "${work}/source-sans.zip" -d "${work}/src"

count=0
while IFS= read -r -d '' ttf; do
  cp "$ttf" "${font_dir}/"
  count=$((count + 1))
done < <(find "${work}/src" -type f -path '*/TTF/*.ttf' -print0)

if [[ $count -eq 0 ]]; then
  echo "No TTF files found under */TTF/ in the Source Sans Pro zip." >&2
  exit 1
fi

fc-cache -f "$font_dir"
rm -rf "${HOME}/.cache/matplotlib"
echo "Installed ${count} Source Sans Pro font file(s) into ${font_dir} and cleared the matplotlib font cache."
