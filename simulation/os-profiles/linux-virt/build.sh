#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
[ "$#" = 1 ] || { echo 'usage: sh build.sh NEW_OUTPUT_DIR' >&2; exit 2; }
source_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
mkdir -- "$1"
out=$(CDPATH='' cd -- "$1" && pwd)
mkdir -p "$out/root/dev" "$out/root/sys"
aarch64-linux-gnu-gcc -static -pthread -std=c11 -O2 -Wall -Wextra -Werror "$source_dir/init.c" -o "$out/root/init"
(cd "$out/root" && find . | LC_ALL=C sort | cpio --quiet -o -H newc > "$out/initramfs.cpio")
