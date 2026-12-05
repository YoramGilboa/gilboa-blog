#!/usr/bin/env bash
# Install the verified Quarto 1.11.9 linux amd64 package.
set -euo pipefail

version=1.11.9
url="https://github.com/quarto-dev/quarto-cli/releases/download/v${version}/quarto-${version}-linux-amd64.deb"

run_root() {
  if [[ $(id -u) -eq 0 ]]; then
    DEBIAN_FRONTEND=noninteractive "$@"
  else
    sudo DEBIAN_FRONTEND=noninteractive "$@"
  fi
}

if command -v quarto >/dev/null 2>&1; then
  current=$(quarto --version 2>/dev/null | tr -d '[:space:]' || true)
  if [[ $current == "$version" ]]; then
    echo "Quarto ${version} already installed."
    exit 0
  fi
fi

run_root apt-get update
run_root apt-get install -y ca-certificates curl

tmp=$(mktemp --suffix=.deb)
trap 'rm -f "$tmp"' EXIT
curl -fsSL -o "$tmp" "$url"
run_root apt-get install -y "$tmp"
installed=$(quarto --version | tr -d '[:space:]')
echo "Installed Quarto ${installed}."
if [[ $installed != "$version" ]]; then
  echo "Expected Quarto ${version}, found ${installed}." >&2
  exit 1
fi
