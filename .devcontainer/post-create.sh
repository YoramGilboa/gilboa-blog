#!/usr/bin/env bash
# Codespace setup: Quarto 1.11.9, Python requirements, chart fonts.
set -euo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)

bash "${root}/tools/install_quarto.sh"
bash "${root}/tools/install_source_sans.sh"
bash "${root}/tools/install_calibri_alias.sh"

python -m pip install --upgrade pip
python -m pip install -r "${root}/requirements.txt"

# Matplotlib is installed above. Register the Calibri alias and drop any
# font cache built before Carlito was available.
bash "${root}/tools/install_calibri_alias.sh"
