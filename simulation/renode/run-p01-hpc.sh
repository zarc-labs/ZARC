#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Run only on a trusted disposable Linux runner; no external interfaces attached.
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$root"
e=build/p01-hpc-evidence
mkdir -p "$e"
sha256sum -c build/p01-network-evidence/images.sha256
sha256sum -c "$e/images.sha256"
test "$(cat build/p01-network-evidence/source-commit.txt)" = "$(git rev-parse HEAD)"
test "$(cat "$e/source-commit.txt")" = "$(git rev-parse HEAD)"
bridge="zpbr$$"; ren="zpren$$"; qtap="zpq$$"
created=(); qpid=""
cleanup() {
  if [[ -n "$qpid" ]]; then kill "$qpid" 2>/dev/null || true; wait "$qpid" 2>/dev/null || true; fi
  for ((i=${#created[@]}-1;i>=0;i--)); do sudo ip link delete "${created[$i]}" || true; done
}
trap cleanup EXIT
sudo ip link add "$bridge" type bridge
created+=("$bridge")
for tap in "$ren" "$qtap"; do
  sudo ip tuntap add dev "$tap" mode tap user "$(id -u)"
  created+=("$tap")
  sudo ip link set "$tap" master "$bridge"
  sudo ip link set "$tap" up
done
sudo ip link set "$bridge" up
sudo ip addr add 192.0.2.9/24 dev "$bridge"
# Only this isolated bridge has the grant master address; no gateway, uplink or NAT.
qemu-system-aarch64 -machine virt -cpu cortex-a53 -m 512 -smp 1 \
  -nographic -monitor none -no-reboot \
  -kernel build/p01-hpc/buildroot/images/Image \
  -append 'rootwait root=/dev/vda ro init=/p01-hpc console=ttyAMA0 panic=1' \
  -drive file=build/p01-hpc/buildroot/images/rootfs.ext4,if=none,format=raw,id=root,readonly=on \
  -device virtio-blk-pci,drive=root \
  -netdev "tap,id=p01,ifname=$qtap,script=no,downscript=no" \
  -device virtio-net-pci,netdev=p01,mac=02:00:00:00:00:10 \
  > "$e/hpc-uart.log" 2>&1 </dev/null &
qpid=$!
for ((i=0;i<180;i++)); do
  kill -0 "$qpid"
  if grep -Fq 'ZARC-P01-HPC READY runtime=1 zones=2' "$e/hpc-uart.log"; then break; fi
  sleep 1
done
grep -Fq 'ZARC-P01-HPC READY runtime=1 zones=2' "$e/hpc-uart.log"
rm -f robot_output.xml
renode-test --results-dir build/p01-hpc-results --include hpc --variable "TAP:$ren" simulation/renode/p01-network.robot 2>&1 | tee "$e/renode-console.log"
mkdir -p build/p01-hpc-results
test -s robot_output.xml
mv robot_output.xml build/p01-hpc-results/robot_output.xml
kill -0 "$qpid"
kill "$qpid"
wait "$qpid" || true
qpid=""
python3 simulation/renode/verify_p01_hpc.py "$e/hpc-uart.log"
sha256sum -c build/p01-network-evidence/images.sha256
sha256sum -c "$e/images.sha256"
sha256sum "$e/hpc-uart.log" "$e/renode-console.log" > "$e/capture.sha256"
# Start a fresh guest for the separate plant scenario: sequence identities
# are not transferable across simulator restarts.
qemu-system-aarch64 -machine virt -cpu cortex-a53 -m 512 -smp 1 \
  -nographic -monitor none -no-reboot \
  -kernel build/p01-hpc/buildroot/images/Image \
  -append 'rootwait root=/dev/vda ro init=/p01-hpc console=ttyAMA0 panic=1' \
  -drive file=build/p01-hpc/buildroot/images/rootfs.ext4,if=none,format=raw,id=root,readonly=on \
  -device virtio-blk-pci,drive=root \
  -netdev "tap,id=p01,ifname=$qtap,script=no,downscript=no" \
  -device virtio-net-pci,netdev=p01,mac=02:00:00:00:00:10 \
  > "$e/plant-hpc-uart.log" 2>&1 </dev/null &
qpid=$!
for ((i=0;i<180;i++)); do
  kill -0 "$qpid"
  if grep -Fq 'ZARC-P01-HPC READY runtime=1 zones=2' "$e/plant-hpc-uart.log"; then break; fi
  sleep 1
done
grep -Fq 'ZARC-P01-HPC READY runtime=1 zones=2' "$e/plant-hpc-uart.log"
rm -f robot_output.xml
renode-test --results-dir build/p01-plant-hpc-results --include plant-hpc --variable "TAP:$ren" simulation/renode/p01-network.robot 2>&1 | tee "$e/plant-console.log"
mkdir -p build/p01-plant-hpc-results
test -s robot_output.xml
mv robot_output.xml build/p01-plant-hpc-results/robot_output.xml
kill -0 "$qpid"
kill "$qpid"
wait "$qpid" || true
qpid=""
python3 simulation/renode/verify_p01_plant.py build/p01-plant-evidence/hpc/grants.jsonl "$e/plant-hpc-uart.log"
sha256sum -c build/p01-network-evidence/images.sha256
sha256sum -c "$e/images.sha256"
sha256sum "$e/plant-hpc-uart.log" "$e/plant-console.log" build/p01-plant-evidence/hpc/grants.jsonl > "$e/plant-capture.sha256"
printf 'PASS: selected five-node virtual telemetry integration; physical acceptance NOT RUN\n' > "$e/scope.txt"
