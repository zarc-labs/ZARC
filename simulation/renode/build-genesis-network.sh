#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Candidate virtual bench images. Run only on a provisioned Linux build host.
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
out="${1:?new absolute output directory}"
buildroot="$(realpath "${2:?pinned Buildroot checkout}")"
[[ "$out" == /* && ! -e "$out" && -d "$(dirname "$out")" ]]
test "$(git -C "$buildroot" rev-parse HEAD)" = ffbffaea9f3fa08a5bdbad772441ee8e0e506401
test -z "$(git -C "$buildroot" status --porcelain --untracked-files=no)"
test "$(git -C "${ZEPHYR_BASE:?pinned Zephyr workspace}" rev-parse HEAD)" = 413b789deb391d3a37d06b463288a5fe765ee57e
test -z "$(git -C "$ZEPHYR_BASE" status --porcelain --untracked-files=no)"
mkdir -m 700 -- "$out"
core="$root/src/runtime/core/applications"
roles=(front-left front-right rear-left rear-right cabin)
for i in "${!roles[@]}"; do
  role="${roles[$i]}"
  number=$((i+1))
  ip=$((10+number))
  mkdir "$out/$role"
  printf 'CONFIG_NET_CONFIG_MY_IPV4_ADDR="192.0.2.%s"\n' "$ip" > "$out/$role.conf"
  printf '&mac { local-mac-address = [02 00 00 00 00 %02x]; };\n' "$ip" > "$out/$role.overlay"
  west build -p always -b nucleo_h743zi "$core/genesis-zone" -d "$out/$role" -- \
    "-DGENESIS_ROLE=$number" "-DEXTRA_CONF_FILE=$out/$role.conf" "-DDTC_OVERLAY_FILE=$out/$role.overlay"
done
mkdir "$out/overlay"
aarch64-linux-gnu-gcc -static -std=c11 -O2 -Wall -Wextra -Werror \
  -I "$core/genesis-zone" "$core/genesis-hpc/main.c" -o "$out/overlay/genesis-hpc"
make -C "$buildroot" O="$out/buildroot" qemu_aarch64_virt_defconfig
make -C "$buildroot" O="$out/buildroot" BR2_ROOTFS_OVERLAY="$out/overlay" -j2
for path in "$out/buildroot/images/Image" "$out/buildroot/images/rootfs.ext4"; do
  if [[ -L "$path" ]]; then cp -L -- "$path" "$path.materialized"; mv -f -- "$path.materialized" "$path"; fi
done
git -C "$root" rev-parse HEAD > "$out/source-commit.txt"
(
  cd "$out"
  for role in "${roles[@]}"; do sha256sum "$role/zephyr/zephyr.elf"; done
  sha256sum overlay/genesis-hpc buildroot/images/Image buildroot/images/rootfs.ext4
) > "$out/images.sha256"
