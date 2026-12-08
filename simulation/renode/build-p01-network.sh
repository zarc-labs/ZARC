#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
app="$root/src/runtime/core/applications/p01-network"
out="$root/build/p01-network"
mkdir -p "$out" "$root/build/p01-network-evidence"
roles=(front rear body power)
for i in "${!roles[@]}"; do
  role="${roles[$i]}"
  args=()
  if ((i<2)); then
    args+=("-DEXTRA_CONF_FILE=$app/$role.conf" "-DDTC_OVERLAY_FILE=$app/$role.overlay")
  fi
  west build -p always -b nucleo_h743zi "$app" -d "$out/$role" -- "-DP01_ROLE=$((i+1))" -DCMAKE_EXPORT_COMPILE_COMMANDS=ON "${args[@]}"
  cp "$out/$role/zephyr/.config" "$out/$role/zephyr/zephyr.config"
done
cd "$root"
git rev-parse HEAD > build/p01-network-evidence/source-commit.txt
for role in "${roles[@]}"; do
  sha256sum build/p01-network/"$role"/zephyr/zephyr.{elf,bin,hex}
done > build/p01-network-evidence/artifacts.sha256
