#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
set -euo pipefail
out="$GITHUB_WORKSPACE/build/matrix-evidence"
tmp="$RUNNER_TEMP/silkit"
mkdir -p "$tmp" "$out"
url=https://github.com/vectorgrp/sil-kit/releases/download/v5.0.8/SilKit-5.0.8-ubuntu-24.04-x86_64-gcc.zip
curl --fail --location --retry 3 "$url" -o "$tmp/silkit.zip"
echo "b1dc751c9a44b9dd4a8822b085162a050f3293ff571fbdc9f132b7807ddebbe8  $tmp/silkit.zip" | sha256sum -c -
unzip -q "$tmp/silkit.zip" -d "$tmp/package"
registry="$(find "$tmp/package" -type f -name sil-kit-registry -print -quit)"
test -n "$registry"
pkg="$(dirname "$(dirname "$registry")")"
git clone https://github.com/vectorgrp/sil-kit-adapters-vcan.git "$tmp/adapter"
git -C "$tmp/adapter" checkout --detach 417268f4170e9c7ade901d4c53f1bbc4ddb252e2
git -C "$tmp/adapter" submodule update --init --recursive
git -C "$tmp/adapter" submodule status --recursive > "$out/silkit-adapter-dependencies.txt"
cmake -S "$tmp/adapter" -B "$tmp/adapter/build" -DSILKIT_PACKAGE_DIR="$pkg" -DCMAKE_BUILD_TYPE=Release
cmake --build "$tmp/adapter/build" --parallel 2
# Dedicated virtual interface on an ephemeral Linux runner; never bind physical CAN.
sudo modprobe vcan
sudo ip link add dev zarc_vcan type vcan
pids=()
cleanup() {
  for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
  sudo ip link del dev zarc_vcan || true
  export LD_LIBRARY_PATH="$_old_ld"
}
trap cleanup EXIT
sudo ip link set dev zarc_vcan up
ip -details link show zarc_vcan > "$out/virtual-can.txt"
_old_ld="${LD_LIBRARY_PATH:-}"
export LD_LIBRARY_PATH="$pkg/lib:$tmp/adapter/lib:${LD_LIBRARY_PATH:-}"
"$registry" --listen-uri silkit://127.0.0.1:8501 > "$out/silkit-registry.log" 2>&1 & pids+=("$!")
sleep 2
kill -0 "${pids[0]}"
"$tmp/adapter/bin/sil-kit-adapter-vcan" --can-name zarc_vcan --network CAN1 --registry-uri silkit://127.0.0.1:8501 > "$out/silkit-adapter.log" 2>&1 & pids+=("$!")
"$tmp/adapter/bin/sil-kit-demo-can-echo-device" > "$out/silkit-echo.log" 2>&1 & pids+=("$!")
sleep 3
kill -0 "${pids[1]}"
kill -0 "${pids[2]}"
cd "$GITHUB_WORKSPACE"
renode-test --results-dir "$GITHUB_WORKSPACE/build/matrix-results" simulation/renode/peripherals/silkit.robot 2>&1 | tee "$out/console.log"
