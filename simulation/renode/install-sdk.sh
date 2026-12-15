#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
base=https://github.com/zephyrproject-rtos/sdk-ng/releases/download/v0.17.2
download() {
  local cache="${ZARC_SDK_DOWNLOAD_CACHE:-}"
  if [[ -n "$cache" ]]; then
    mkdir -p "$cache"
    if [[ -f "$cache/$1" ]] && printf '%s  %s\n' "$2" "$cache/$1" | sha256sum -c -; then
      cp -- "$cache/$1" "$1"
    else
      curl --fail --location --retry 4 "$base/$1" -o "$1"
    fi
  else
    curl --fail --location --retry 4 "$base/$1" -o "$1"
  fi
  printf '%s  %s\n' "$2" "$1" | sha256sum -c -
  if [[ -n "$cache" ]]; then
    cp -- "$1" "$cache/$1.tmp"
    mv -- "$cache/$1.tmp" "$cache/$1"
  fi
}
download zephyr-sdk-0.17.2_linux-x86_64_minimal.tar.xz a95082150d5df6255f682f05eab00228b858444b581db90ec47e5ded090ca74d
download toolchain_linux-x86_64_arm-zephyr-eabi.tar.xz ecbfb362a9347b247848d5d8ffa7bd7ff566689bbb47cddeb7e504c87f143d17
download hosttools_linux-x86_64.tar.xz 01b3878427fc5862e58881f9872ccb68c28d80ddb2059d211d72d8a4bc1e5662
mkdir -p "$RUNNER_TEMP/zephyr-sdk"
tar xf zephyr-sdk-0.17.2_linux-x86_64_minimal.tar.xz -C "$RUNNER_TEMP/zephyr-sdk" --strip-components=1
mv toolchain_linux-x86_64_arm-zephyr-eabi.tar.xz hosttools_linux-x86_64.tar.xz "$RUNNER_TEMP/zephyr-sdk/"
cd "$RUNNER_TEMP/zephyr-sdk"
./setup.sh -t arm-zephyr-eabi -h -c
test -x arm-zephyr-eabi/bin/arm-zephyr-eabi-gcc
