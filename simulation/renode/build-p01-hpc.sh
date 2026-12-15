#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
src="$(realpath "${1:?pinned Buildroot checkout}")"
out="$root/build/p01-hpc"
test "$(git -C "$src" rev-parse HEAD)" = ffbffaea9f3fa08a5bdbad772441ee8e0e506401
test -z "$(git -C "$src" status --porcelain --untracked-files=no)"
mkdir -p "$out/overlay" "$root/build/p01-hpc-evidence"
core="$root/src/runtime/core"
aarch64-linux-gnu-gcc -static -std=c11 -O2 -Wall -Wextra -Werror \
  -I "$core/include" -I "$core/applications/p01-network" \
  "$core/applications/p01-hpc/main.c" "$core/src/core.c" "$core/src/native_app.c" \
  "$core/src/native_observation.c" "$core/src/native_queue.c" -o "$out/overlay/p01-hpc"
make -C "$src" O="$out/buildroot" qemu_aarch64_virt_defconfig
make -C "$src" O="$out/buildroot" BR2_ROOTFS_OVERLAY="$out/overlay" -j2
cd "$root"
sha256sum build/p01-hpc/overlay/p01-hpc build/p01-hpc/buildroot/images/Image build/p01-hpc/buildroot/images/rootfs.ext4 > build/p01-hpc-evidence/images.sha256
git rev-parse HEAD > build/p01-hpc-evidence/source-commit.txt
git -C "$src" rev-parse HEAD > build/p01-hpc-evidence/buildroot-commit.txt
aarch64-linux-gnu-gcc --version > build/p01-hpc-evidence/compiler-version.txt
qemu-system-aarch64 --version > build/p01-hpc-evidence/qemu-version.txt
cp "$out/buildroot/.config" build/p01-hpc-evidence/buildroot.config
