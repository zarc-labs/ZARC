#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
[ "$#" = 2 ] || { echo 'usage: sh build.sh FREERTOS_KERNEL NEW_OUTPUT_DIR' >&2; exit 2; }
src=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
kernel=$(CDPATH='' cd -- "$1" && pwd)
[ "$(git -C "$kernel" rev-parse HEAD)" = 0adc196d4bd52a2d91102b525b0aafc1e14a2386 ]
[ -z "$(git -C "$kernel" status --porcelain --untracked-files=no)" ]
mkdir -- "$2"
out=$(CDPATH='' cd -- "$2" && pwd)
arm-none-eabi-gcc -mcpu=cortex-m3 -mthumb -Os -g -ffunction-sections -fdata-sections -Wall -Wextra \
    -I"$src" -I"$kernel/include" -I"$kernel/portable/GCC/ARM_CM3" \
    "$src/startup.S" "$src/main.c" "$kernel/tasks.c" "$kernel/queue.c" "$kernel/list.c" \
    "$kernel/portable/GCC/ARM_CM3/port.c" "$kernel/portable/MemMang/heap_4.c" \
    -nostartfiles -specs=nosys.specs -T "$src/mps2.ld" \
    -Wl,--gc-sections,--build-id=none,-Map,"$out/firmware.map" -o "$out/firmware.elf"
arm-none-eabi-gcc --version > "$out/compiler.txt"
