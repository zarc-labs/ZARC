#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Execute only after run-native.sh has built the exact candidate and its inputs.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
cd "$root"
: "${ZARC_EXPECTED_COMMIT:?exact candidate source commit required}"
: "${WEST_WORKSPACE:?pinned Zephyr workspace required}"
: "${ZEPHYR_SDK_INSTALL_DIR:?pinned SDK required}"
: "${REGISTRY:?absolute registry path required}"
: "${QEMU_BINARY:?absolute ARM QEMU path required}"
: "${QEMU_RISCV32_BINARY:?absolute RV32 QEMU path required}"
# Refuse execution in an ordinary host network namespace.
test -z "$(ip -o route show)"
test -z "$(ip -o -6 route show)"
test "$(ip -o link show | wc -l)" -eq 1
ip -o link show lo | grep -q '<[^>]*UP'
test "$(git rev-parse HEAD)" = "$ZARC_EXPECTED_COMMIT"
test -z "$(git status --porcelain --untracked-files=no)"
out="$root/build/runtime-native-evidence"
test "$(cat "$out/source-commit.txt")" = "$ZARC_EXPECTED_COMMIT"
sha256sum -c "$out/inputs.sha256"
for file in qemu-target.status summary.json; do test ! -e "$out/$file"; done
# Real guest: the test executable asserts the single and paired native process scenarios.
timeout --kill-after=5s 120s build/runtime-qemu/test_provider --qemu "$QEMU_BINARY" \
    "$root/build/runtime-qemu-firmware/zephyr/zephyr.elf" > "$out/qemu-target.log" 2>&1
printf 'EXIT 0\n' > "$out/qemu-target.status"
# Use a fresh registry for each native Robot campaign; the previous fixture is unchanged.
registry_pid=''
cleanup() {
    if [[ -n "$registry_pid" ]]; then
        kill "$registry_pid" 2>/dev/null || true
        wait "$registry_pid" 2>/dev/null || true
        registry_pid=''
    fi
}
trap cleanup EXIT
for name in lockstep combined; do
    "$REGISTRY" --listen-uri silkit://127.0.0.1:8501 > "$out/registry-$name.log" 2>&1 &
    registry_pid=$!
    sleep 2
    kill -0 "$registry_pid"
    timeout --kill-after=10s 240s renode-test --results-dir "build/runtime-$name-results" \
        "simulation/providers/runtime-lockstep/$name.robot" > "$out/$name-console.log" 2>&1
    cleanup
done
# Kernel queue/timer/semaphore application fixture on each selected real emulator board.
export ZEPHYR_BASE="$WEST_WORKSPACE/zephyr"
# Both selected QEMU executables must be supplied from the same directory for Zephyr.
test "$(dirname "$QEMU_BINARY")" = "$(dirname "$QEMU_RISCV32_BINARY")"
test "$(basename "$QEMU_BINARY")" = qemu-system-arm
test "$(basename "$QEMU_RISCV32_BINARY")" = qemu-system-riscv32
QEMU_BIN_PATH="$(dirname "$QEMU_BINARY")"
export QEMU_BIN_PATH
for board in qemu_cortex_m3 qemu_riscv32; do
    (
        cd "$WEST_WORKSPACE"
        timeout --kill-after=10s 900s west twister -T "$root/src/runtime/core/bindings/native-app" \
            -p "$board" --outdir "$out/native-app-$board"
    ) > "$out/native-app-$board.log" 2>&1
    # Artifact uploads exclude hidden files by default; retain the exact kernel config.
    mapfile -d '' -t configs < <(find "$out/native-app-$board" -type f -name .config -print0)
    test "${#configs[@]}" -eq 1
    test ! -e "$out/native-app-$board/kernel.config"
    cp -- "${configs[0]}" "$out/native-app-$board/kernel.config"
    cmp -- "${configs[0]}" "$out/native-app-$board/kernel.config"
done
sha256sum -c "$out/inputs.sha256"
test "$(git rev-parse HEAD)" = "$ZARC_EXPECTED_COMMIT"
test -z "$(git status --porcelain --untracked-files=no)"
python3 simulation/providers/runtime-lockstep/verify_native_runtime.py "$root" "$ZARC_EXPECTED_COMMIT"
