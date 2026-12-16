#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Standalone selected SDK pair check recovered from the retired synchronized workflow.
set -euo pipefail
if [[ ! -x "$ZEPHYR_SDK_INSTALL_DIR/riscv64-zephyr-elf/bin/riscv64-zephyr-elf-gcc" ]]; then
  echo "::error::Pinned RISC-V SDK compiler is missing or not executable" >&2
  exit 1
fi
qemu_candidates="$(find "$ZEPHYR_SDK_INSTALL_DIR" \( -type f -o -type l \) -name qemu-system-arm -print)"
sdk_root="$(realpath -e -- "$ZEPHYR_SDK_INSTALL_DIR")"
QEMU_BINARY=
QEMU_RISCV32_BINARY=
while IFS= read -r arm; do
  [[ -n "$arm" ]] || continue
  rv32="$(dirname "$arm")/qemu-system-riscv32"
  [[ -f "$arm" && -x "$arm" && -f "$rv32" && -x "$rv32" ]] || continue
  [[ "$(realpath -e -- "$arm")" == "$sdk_root/"* && "$(realpath -e -- "$rv32")" == "$sdk_root/"* ]] || continue
  if [[ -n "$QEMU_BINARY" ]]; then
    echo "::error::Multiple executable ARM/RV32 QEMU pairs under pinned SDK" >&2
    exit 1
  fi
  QEMU_BINARY="$arm"
  QEMU_RISCV32_BINARY="$rv32"
done <<< "$qemu_candidates"
if [[ -z "$QEMU_BINARY" ]]; then
  echo "::error::No executable ARM/RV32 QEMU pair in the same directory under pinned SDK" >&2
  exit 1
fi
export QEMU_BINARY QEMU_RISCV32_BINARY
printf '%s\n' "$QEMU_BINARY" "$QEMU_RISCV32_BINARY"
