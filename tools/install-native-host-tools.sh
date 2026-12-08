#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Common provisioning for native Zephyr/Renode CI on Ubuntu 24.04.
# Package snapshot/lock admission is separate; this preserves current packages.
set -euo pipefail
sudo apt-get update
sudo apt-get install -y cmake ninja-build gperf ccache device-tree-compiler python3-venv xz-utils file make gcc g++ libsdl2-2.0-0 libglib2.0-0t64 libgtk-3-0t64
