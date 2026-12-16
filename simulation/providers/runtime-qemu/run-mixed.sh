#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Source-only campaign entry: trusted pinned local tools and isolated guests.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
: "${WEST_WORKSPACE:?pinned Zephyr workspace required}"
: "${ZEPHYR_SDK_INSTALL_DIR:?pinned SDK required}"
: "${QEMU_BINARY:?absolute ARM QEMU required}"
: "${QEMU_RISCV32_BINARY:?absolute RV32 QEMU required}"
: "${QEMU_RISCV64_BINARY:?absolute RV64 QEMU required}"
: "${ZARC_EXPECTED_COMMIT:?exact candidate source revision required}"
test "$#" -eq 1
[[ "$ZARC_EXPECTED_COMMIT" =~ ^[0-9a-f]{40}$ ]]
test "$(git -C "$root" rev-parse HEAD)" = "$ZARC_EXPECTED_COMMIT"
test -z "$(git -C "$root" status --porcelain --untracked-files=no)"
test "$(git -C "$WEST_WORKSPACE/zephyr" rev-parse HEAD)" = 413b789deb391d3a37d06b463288a5fe765ee57e
test -z "$(git -C "$WEST_WORKSPACE/zephyr" status --porcelain --untracked-files=no)"
test "$(cat "$ZEPHYR_SDK_INSTALL_DIR/sdk_version")" = 0.17.2
for binary in "$QEMU_BINARY" "$QEMU_RISCV32_BINARY" "$QEMU_RISCV64_BINARY"; do
    [[ "$binary" = /* ]]; test -x "$binary"
done
test "$(basename "$QEMU_BINARY")" = qemu-system-arm
test "$(basename "$QEMU_RISCV32_BINARY")" = qemu-system-riscv32
test "$(basename "$QEMU_RISCV64_BINARY")" = qemu-system-riscv64
mkdir -- "$1"
out=$(realpath "$1")
export ZEPHYR_BASE="$WEST_WORKSPACE/zephyr"
cmake -S "$root/simulation/providers/runtime-qemu" -B "$out/host" -DCMAKE_BUILD_TYPE=Release > "$out/host-configure.log" 2>&1
cmake --build "$out/host" --parallel 2 > "$out/host-build.log" 2>&1
ctest --test-dir "$out/host" --no-tests=error --output-on-failure --output-junit "$out/host.xml" > "$out/host.log" 2>&1
for board in qemu_cortex_m3 qemu_riscv32 qemu_riscv64; do
    (
        cd "$WEST_WORKSPACE"
        timeout --kill-after=10s 600s west build -p always -b "$board" "$root/simulation/providers/runtime-qemu/firmware" -d "$out/$board"
    ) > "$out/$board-build.log" 2>&1
    cp -- "$out/$board/zephyr/.config" "$out/$board-kernel.config"
done
{
    printf '%s\n' "$ZARC_EXPECTED_COMMIT"
    "$QEMU_BINARY" --version
    "$QEMU_RISCV32_BINARY" --version
    "$QEMU_RISCV64_BINARY" --version
    west --version
    cc --version
    c++ --version
} > "$out/tool-versions.txt"
(
    cd "$WEST_WORKSPACE"
    west manifest --freeze
) > "$out/workspace.yml"
sha256sum "$QEMU_BINARY" "$QEMU_RISCV32_BINARY" "$QEMU_RISCV64_BINARY" \
    "$out/host/test_provider" "$out/workspace.yml" "$out/tool-versions.txt" \
    "$out/"*-kernel.config "$out/"qemu_*/zephyr/zephyr.elf "$out/"qemu_*/zephyr/zephyr.map > "$out/inputs.sha256"
timeout --kill-after=10s 180s "$out/host/test_provider" --mixed \
    "$QEMU_BINARY" "$out/qemu_cortex_m3/zephyr/zephyr.elf" \
    "$QEMU_RISCV32_BINARY" "$out/qemu_riscv32/zephyr/zephyr.elf" \
    "$QEMU_RISCV64_BINARY" "$out/qemu_riscv64/zephyr/zephyr.elf" > "$out/mixed.log" 2>&1
test "$(grep -c '^ZARC-MIXED ARM RV32 RV64 PASS$' "$out/mixed.log")" -eq 1
sha256sum -c "$out/inputs.sha256" > "$out/post-identity.log"
test "$(git -C "$root" rev-parse HEAD)" = "$ZARC_EXPECTED_COMMIT"
test -z "$(git -C "$root" status --porcelain --untracked-files=no)"
printf '%s\n' 'Selected mixed native guest campaign only; full acceptance NOT RUN' > "$out/scope.txt"
