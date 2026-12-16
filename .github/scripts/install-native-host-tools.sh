#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Shared Ubuntu candidate provisioning; exact runner closure still needs review.
set -euo pipefail
case "${1:-renode}" in
  renode) packages=(pkg-config libusb-1.0-0-dev libudev-dev cmake ninja-build gperf ccache device-tree-compiler python3-venv xz-utils file make gcc g++ libsdl2-2.0-0 libglib2.0-0t64 libgtk-3-0t64) ;;
  synchronized) packages=(pkg-config libusb-1.0-0-dev libudev-dev cmake ninja-build gperf ccache device-tree-compiler python3-venv xz-utils file make gcc g++ clang lld libsdl2-2.0-0 libglib2.0-0t64 libgtk-3-0t64) ;;
  virtual-runtime) packages=(pkg-config libusb-1.0-0-dev libudev-dev cmake ninja-build gperf device-tree-compiler python3-venv gcc g++ gcc-multilib g++-multilib make file) ;;
  *) echo "Unknown native host profile" >&2; exit 2 ;;
esac
sudo apt-get update
sudo apt-get install -y "${packages[@]}"
dpkg-query -W -f='${binary:Package}\t${Version}\t${Architecture}\n' | sort > "${RUNNER_TEMP:?runner temporary directory required}/native-host-packages.tsv"
