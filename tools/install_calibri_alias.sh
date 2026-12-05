#!/usr/bin/env bash
# Install Carlito and alias the house chart family Calibri to it.
# Does not download or install Microsoft Calibri.
set -euo pipefail

run_root() {
  if [[ $(id -u) -eq 0 ]]; then
    DEBIAN_FRONTEND=noninteractive "$@"
  else
    sudo DEBIAN_FRONTEND=noninteractive "$@"
  fi
}

run_root apt-get update
run_root apt-get install -y fontconfig fonts-crosextra-carlito

conf_name="30-calibri-carlito.conf"
user_dir="${HOME}/.config/fontconfig/conf.d"
mkdir -p "$user_dir"
tmp_conf=$(mktemp)
trap 'rm -f "$tmp_conf"' EXIT
cat > "$tmp_conf" << 'EOF'
<?xml version="1.0"?>
<fontconfig>
  <alias binding="strong">
    <family>Calibri</family>
    <prefer>
      <family>Carlito</family>
    </prefer>
  </alias>
</fontconfig>
EOF
cp "$tmp_conf" "${user_dir}/${conf_name}"
run_root cp "$tmp_conf" "/etc/fonts/conf.d/${conf_name}"

fc-cache -f
rm -rf "${HOME}/.cache/matplotlib"

if python -c "import matplotlib" >/dev/null 2>&1; then
  site=$(python -c "import sysconfig; print(sysconfig.get_path('purelib'))")
  root=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
  if [[ -w "$site" ]]; then
    cp "${root}/calibri_carlito.py" "${site}/calibri_carlito.py"
    printf '%s\n' "import calibri_carlito" > "${site}/calibri_carlito.pth"
  else
    run_root cp "${root}/calibri_carlito.py" "${site}/calibri_carlito.py"
    printf '%s\n' "import calibri_carlito" | run_root tee "${site}/calibri_carlito.pth" >/dev/null
  fi
  python -c "import calibri_carlito"
  rm -rf "${HOME}/.cache/matplotlib"
  echo "Carlito is installed. fontconfig maps Calibri to Carlito, and matplotlib rewrites that family."
else
  echo "Carlito is installed and fontconfig maps Calibri to Carlito. Rerun after pip so matplotlib can rewrite the family."
fi
