#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Run only on a trusted disposable Linux runner; no external interfaces attached.
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$root"
inputs=build/p01-hpc-evidence
e="$inputs"
network_results="$root/build/p01-hpc-results"
plant_results="$root/build/p01-plant-hpc-results"
plant_out="build/p01-plant-evidence"
plant_arg="$root/$plant_out"
robot_cwd="$root"
scenario=none
oracle_args=()
if [[ $# -ne 0 ]]; then
  [[ ( $# -eq 2 || $# -eq 4 ) && "$1" == --output && "$2" == /* && ! -e "$2" ]] || {
    echo 'Expected --output with a new absolute directory' >&2; exit 2; }
  # Studio supplies a dedicated, already isolated Linux runner.
  mkdir -m 700 -- "$2"
  e="$2/hpc-evidence"
  network_results="$2/hpc-results"
  plant_results="$2/plant-results"
  plant_out="$2/plant-evidence"
  plant_arg="$plant_out"
  robot_cwd="$2"
  if [[ $# -eq 4 ]]; then
    [[ "$3" == --scenario && "$4" == /* && -f "$4" ]] || exit 2
    scenario="$4"
    oracle_args=("$scenario")
  fi
fi
mkdir -p "$e"
sha256sum -c build/p01-network-evidence/images.sha256
sha256sum -c "$inputs/images.sha256"
test "$(cat build/p01-network-evidence/source-commit.txt)" = "$(git rev-parse HEAD)"
test "$(cat "$inputs/source-commit.txt")" = "$(git rev-parse HEAD)"
bridge="zpbr$$"; ren="zpren$$"; qtap="zpq$$"
created=(); qpid=""
cleanup() {
  if [[ -n "$qpid" ]]; then kill "$qpid" 2>/dev/null || true; wait "$qpid" 2>/dev/null || true; fi
  for ((i=${#created[@]}-1;i>=0;i--)); do sudo -n ip link delete "${created[$i]}" || true; done
}
trap cleanup EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
sudo -n ip link add "$bridge" type bridge
created+=("$bridge")
for tap in "$ren" "$qtap"; do
  sudo -n ip tuntap add dev "$tap" mode tap user "$(id -u)"
  created+=("$tap")
  sudo -n ip link set "$tap" master "$bridge"
  sudo -n ip link set "$tap" up
done
sudo -n ip link set "$bridge" up
sudo -n ip addr add 192.0.2.9/24 dev "$bridge"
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
(
  cd "$robot_cwd"
  rm -f robot_output.xml
  renode-test --results-dir "$network_results" --include hpc --variable "TAP:$ren" "$root/simulation/renode/p01-network.robot" 2>&1 | tee "$e/renode-console.log"
  mkdir -p "$network_results"
  test -s robot_output.xml
  mv robot_output.xml "$network_results/robot_output.xml"
)
kill -0 "$qpid"
kill "$qpid"
wait "$qpid" || true
qpid=""
python3 simulation/renode/verify_p01_hpc.py "$e/hpc-uart.log"
sha256sum -c build/p01-network-evidence/images.sha256
sha256sum -c "$inputs/images.sha256"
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
(
  cd "$robot_cwd"
  rm -f robot_output.xml
  renode-test --results-dir "$plant_results" --include plant-hpc --variable "TAP:$ren" --variable "PLANT_OUT:$plant_arg" --variable "P01_SCENARIO:$scenario" "$root/simulation/renode/p01-network.robot" 2>&1 | tee "$e/plant-console.log"
  mkdir -p "$plant_results"
  test -s robot_output.xml
  mv robot_output.xml "$plant_results/robot_output.xml"
)
kill -0 "$qpid"
kill "$qpid"
wait "$qpid" || true
qpid=""
python3 simulation/renode/verify_p01_plant.py "$plant_out/hpc/grants.jsonl" "$e/plant-hpc-uart.log" "${oracle_args[@]}"
sha256sum -c build/p01-network-evidence/images.sha256
sha256sum -c "$inputs/images.sha256"
sha256sum "$e/plant-hpc-uart.log" "$e/plant-console.log" "$plant_out/hpc/grants.jsonl" > "$e/plant-capture.sha256"
printf 'PASS: selected five-node virtual telemetry integration; physical acceptance NOT RUN\n' > "$e/scope.txt"
