#!/usr/bin/env bash
# Codespace setup: Quarto 1.11.9, Python requirements, Source Sans Pro.
set -euo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)

bash "${root}/tools/install_quarto.sh"
bash "${root}/tools/install_source_sans.sh"

python -m pip install --upgrade pip
python -m pip install -r "${root}/requirements.txt"
