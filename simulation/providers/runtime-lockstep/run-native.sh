#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Prepare the new native runtime campaign after existing lockstep firmware provisioning.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
cd "$root"
: "${ZARC_EXPECTED_COMMIT:?exact candidate source commit required}"
: "${WEST_WORKSPACE:?pinned Zephyr west workspace required}"
: "${ZEPHYR_SDK_INSTALL_DIR:?pinned SDK required}"
: "${RENODE_CLIENT:?pinned external control client directory required}"
: "${SILKIT_PREFIX:?pinned SIL Kit package prefix required}"
: "${REGISTRY:?absolute registry path required}"
: "${QEMU_BINARY:?absolute ARM QEMU path required}"
: "${QEMU_RISCV32_BINARY:?absolute RV32 QEMU path required}"
[[ "$ZARC_EXPECTED_COMMIT" =~ ^[0-9a-f]{40}$ ]]
test "$(git rev-parse HEAD)" = "$ZARC_EXPECTED_COMMIT"
test -z "$(git status --porcelain --untracked-files=no)"
test "$(git -C "$WEST_WORKSPACE/zephyr" rev-parse HEAD)" = 413b789deb391d3a37d06b463288a5fe765ee57e
test -z "$(git -C "$WEST_WORKSPACE/zephyr" status --porcelain --untracked-files=no)"
test "$(cat "$ZEPHYR_SDK_INSTALL_DIR/sdk_version")" = 0.17.2
test "$(git -C "$RENODE_CLIENT" rev-parse HEAD)" = e91f8232b77f0b73d8f0804da6d2b231be4af046
test -z "$(git -C "$RENODE_CLIENT" status --porcelain --untracked-files=no)"
for binary in "$REGISTRY" "$QEMU_BINARY" "$QEMU_RISCV32_BINARY"; do
    [[ "$binary" = /* ]]; test -x "$binary"
done
test -f "$RENODE_CLIENT/lib/CMakeLists.txt"
test -d "$SILKIT_PREFIX/lib"
# These two existing firmware outputs must be produced in the same provisioned job.
sha256sum -c build/lockstep-evidence/elf.sha256
sha256sum -c build/lockstep-evidence/data-elf.sha256
for target in runtime-native-evidence runtime-qemu runtime-qemu-firmware runtime-lockstep runtime-lockstep-evidence runtime-combined-evidence; do
    test ! -e "build/$target"
done
mkdir -p build/runtime-native-evidence build/runtime-lockstep-evidence build/runtime-combined-evidence
out="$root/build/runtime-native-evidence"
export ZEPHYR_BASE="$WEST_WORKSPACE/zephyr"
printf '%s\n' "$ZARC_EXPECTED_COMMIT" > "$out/source-commit.txt"
{
    cmake --version; ctest --version; cc --version; c++ --version; west --version
    "$QEMU_BINARY" --version; "$QEMU_RISCV32_BINARY" --version
    printf 'zephyr_commit=%s\nrenode_client_commit=%s\nsdk_version=0.17.2\n' \
        "$(git -C "$ZEPHYR_BASE" rev-parse HEAD)" "$(git -C "$RENODE_CLIENT" rev-parse HEAD)"
    printf 'SIL Kit 5.0.8 package is supplied by the existing checksum-verified provisioning job\n'
} > "$out/tool-versions.txt" 2>&1
cmake -S simulation/providers/runtime-qemu -B build/runtime-qemu -DCMAKE_BUILD_TYPE=Release 2>&1 | tee "$out/qemu-configure.log"
cmake --build build/runtime-qemu --parallel 2 2>&1 | tee "$out/qemu-build.log"
ctest --test-dir build/runtime-qemu --output-on-failure --no-tests=error --output-junit "$out/qemu-host.xml" 2>&1 | tee "$out/qemu-host.log"
(
    cd "$WEST_WORKSPACE"
    west build -p always -b qemu_cortex_m3 "$root/simulation/providers/runtime-qemu/firmware" -d "$root/build/runtime-qemu-firmware"
) 2>&1 | tee "$out/qemu-firmware.log"
cmake -S simulation/providers/runtime-lockstep -B build/runtime-lockstep -DCMAKE_BUILD_TYPE=Debug \
    -DRENODE_CLIENT="$RENODE_CLIENT" -DCMAKE_PREFIX_PATH="$SILKIT_PREFIX" 2>&1 | tee "$out/lockstep-configure.log"
cmake --build build/runtime-lockstep --parallel 2 2>&1 | tee "$out/lockstep-build.log"
sha256sum "$QEMU_BINARY" "$QEMU_RISCV32_BINARY" "$REGISTRY" \
    build/lockstep-firmware/zephyr/zephyr.elf build/lockstep-data-firmware/zephyr/zephyr.elf \
    build/runtime-qemu-firmware/zephyr/zephyr.elf build/runtime-qemu/test_provider \
    build/runtime-lockstep/zarc-runtime-lockstep build/runtime-lockstep/zarc-runtime-combined > "$out/inputs.sha256"
test "$(git rev-parse HEAD)" = "$ZARC_EXPECTED_COMMIT"
test -z "$(git status --porcelain --untracked-files=no)"
