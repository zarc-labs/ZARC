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
# Buildroot propagates -j into every package sub-make, so this is the whole
# system build's parallelism: the fixed 2-job cap left a hosted runner's extra
# cores idle (52.9 min of the 96.6 min p01-hpc leg in run 50214128531), while a
# cap taken only from the core count can exhaust RAM inside the internal
# toolchain build. Take the smaller of the two at ~3 GiB per job.
cores="$(nproc)"
gib="$(awk '/MemAvailable/ {print int($2 / 1048576)}' /proc/meminfo)"
jobs=$((gib / 3))
if [ "$jobs" -gt "$cores" ]; then jobs="$cores"; fi
if [ "$jobs" -lt 1 ]; then jobs=1; fi
echo "P01 HPC Buildroot build: $cores cores, ${gib} GiB available, $jobs jobs"
make -C "$src" O="$out/buildroot" BR2_ROOTFS_OVERLAY="$out/overlay" "-j$jobs"
# Materialize the HPC inventory images as regular files before hashing them.
# Buildroot can emit images (e.g. rootfs.ext4) as symlinks. The Studio-owned
# native preflight (engineering.simulation.lockstep_native_campaign.hash_file)
# rejects symlinked artifacts with "required regular artifact missing", while
# this workflow's own `sha256sum -c` follows symlinks and passes. Dereferencing
# here at the build step makes the uploaded evidence regular files without
# changing any content or digest; the preflight still fails closed on genuinely
# missing files. See .github/workflows/verify-renode.yml (p01-hpc job).
for img in "$out/overlay/p01-hpc" "$out/buildroot/images/Image" "$out/buildroot/images/rootfs.ext4"; do
  if [ -L "$img" ]; then
    cp -L -- "$img" "$img.materialized"
    rm -f -- "$img"
    mv -f -- "$img.materialized" "$img"
  fi
done
cd "$root"
sha256sum build/p01-hpc/overlay/p01-hpc build/p01-hpc/buildroot/images/Image build/p01-hpc/buildroot/images/rootfs.ext4 > build/p01-hpc-evidence/images.sha256
git rev-parse HEAD > build/p01-hpc-evidence/source-commit.txt
git -C "$src" rev-parse HEAD > build/p01-hpc-evidence/buildroot-commit.txt
aarch64-linux-gnu-gcc --version > build/p01-hpc-evidence/compiler-version.txt
qemu-system-aarch64 --version > build/p01-hpc-evidence/qemu-version.txt
cp "$out/buildroot/.config" build/p01-hpc-evidence/buildroot.config
