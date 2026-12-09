#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Local source checks only. Native emulation, CUDA and hardware are separate.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
cd "$root"
test "$#" -eq 1
: "${ZARC_EXPECTED_COMMIT:?exact source revision required}"
test "$(git rev-parse HEAD)" = "$ZARC_EXPECTED_COMMIT"
test -z "$(git status --porcelain --untracked-files=no)"
mkdir -- "$1"
out=$(realpath "$1")
export PYTHONPATH="$root/src:$root"
core="$root/src/runtime/core"
flags=(-std=c11 -Wall -Wextra -Wpedantic -Werror -Wconversion -Wsign-conversion -fanalyzer)
gcc --version > "$out/gcc-version.txt"
gcc "${flags[@]}" -I "$core/include" "$core/src/redundant_observation.c" "$core/src/replica_observation.c" "$core/tests/test_redundant_replica.c" -o "$out/replica"
"$out/replica"
gcc "${flags[@]}" -I "$core/include" "$core/src/redundant_observation.c" "$core/tests/test_redundant_loopback.c" -o "$out/loopback"
timeout 10s "$out/loopback"
gcc -std=c11 -Wall -Wextra -Wpedantic -Werror -I "$core/include" "$core/applications/p01-hpc/test_diagnostic_readonly.c" -o "$out/diagnostic"
"$out/diagnostic"
cmake -S simulation/providers/runtime-qemu -B "$out/qemu-host" -DCMAKE_BUILD_TYPE=Release
cmake --build "$out/qemu-host" --parallel 2
ctest --test-dir "$out/qemu-host" --output-on-failure --no-tests=error --output-junit "$out/guest-host.xml"
python3 -m unittest discover -s tests/platform -p test_inference_provider.py -v
python3 simulation/os-profiles/linux-virt/test_run.py
python3 simulation/virtual-lab/verification/test_work_package_trace.py
python3 simulation/virtual-lab/verification/work_package_trace.py --root "$root" --manifest simulation/virtual-lab/verification/wp12-wp20-trace.json --out "$out/trace.json"
test "$(git rev-parse HEAD)" = "$ZARC_EXPECTED_COMMIT"
test -z "$(git status --porcelain --untracked-files=no)"
printf '%s\n' 'Selected source checks completed; native, physical and independent acceptance NOT RUN' > "$out/scope.txt"
