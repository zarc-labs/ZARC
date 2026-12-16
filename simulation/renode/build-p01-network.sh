#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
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
west build -p always -b nucleo_h743zi "$app" -d "$out/front-variant" -- -DP01_ROLE=1 -DCMAKE_EXPORT_COMPILE_COMMANDS=ON "-DEXTRA_CONF_FILE=$app/front.conf;$app/variant-25.conf" "-DDTC_OVERLAY_FILE=$app/front.overlay"
cp "$out/front-variant/zephyr/.config" "$out/front-variant/zephyr/zephyr.config"
grep -Fx 'CONFIG_ZARC_P01_PWM_PERMILLE=250' "$out/front-variant/zephyr/zephyr.config"
grep -Fx 'CONFIG_ZARC_P01_PWM_PERMILLE=500' "$out/front/zephyr/zephyr.config"
roles+=(front-variant)
for variant in supply position; do
  west build -p always -b nucleo_h743zi "$app" -d "$out/front-$variant" -- -DP01_ROLE=1 -DCMAKE_EXPORT_COMPILE_COMMANDS=ON "-DEXTRA_CONF_FILE=$app/front.conf;$app/variant-$variant.conf" "-DDTC_OVERLAY_FILE=$app/front.overlay"
  cp "$out/front-$variant/zephyr/.config" "$out/front-$variant/zephyr/zephyr.config"
  roles+=("front-$variant")
done
cd "$root"
git rev-parse HEAD > build/p01-network-evidence/source-commit.txt
for role in "${roles[@]}"; do
  sha256sum build/p01-network/"$role"/zephyr/zephyr.{elf,bin,hex}
done > build/p01-network-evidence/images.sha256
