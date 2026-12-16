#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Shared native vehicle execution for local lab and CI; SIL only.
set -euo pipefail
VARIANT=${1:?vehicle variant required}
renode_dir=${2:?Renode distribution directory required}
python_cmd=${3:-python3}
case "$VARIANT" in baseline) duty=50;; revised) duty=25;; *) exit 2;; esac
mkdir -p build/vehicle-evidence build/vehicle-results
"${python_cmd}" -m engineering.simulation.telemetry build/vehicle-evidence/a/body.uart --live --variant "$VARIANT" > build/vehicle-evidence/telemetry.log 2>&1 &
server_pid=$!
stream_pid=""
multi_pid=""
multi_stream_pid=""
cleanup() {
  if [[ -n "$stream_pid" ]]; then kill "$stream_pid" 2>/dev/null || true; fi
  if [[ -n "$multi_stream_pid" ]]; then kill "$multi_stream_pid" 2>/dev/null || true; fi
  if [[ -n "$multi_pid" ]]; then kill "$multi_pid" 2>/dev/null || true; fi
  kill "$server_pid" 2>/dev/null || true
}
trap cleanup EXIT
curl --fail --retry 10 --retry-connrefused --retry-delay 1 --max-time 10 http://127.0.0.1:8766/ -o build/vehicle-evidence/twin.html
: > build/vehicle-evidence/live.headers
curl --fail --max-time 180 --no-buffer --dump-header build/vehicle-evidence/live.headers http://127.0.0.1:8766/events > build/vehicle-evidence/live.sse &
stream_pid=$!
"${python_cmd}" -m engineering.simulation.multi_telemetry build/vehicle-evidence/a "$VARIANT" --live > build/vehicle-evidence/multi-telemetry.log 2>&1 &
multi_pid=$!
curl --fail --retry 10 --retry-connrefused --retry-delay 1 --max-time 10 http://127.0.0.1:8767/ -o build/vehicle-evidence/multi-twin.html
: > build/vehicle-evidence/multi-live.headers
curl --fail --max-time 180 --no-buffer --dump-header build/vehicle-evidence/multi-live.headers http://127.0.0.1:8767/events > build/vehicle-evidence/multi-live.sse &
multi_stream_pid=$!
# Both subscriptions must snapshot their capture baselines before the native run.
for _ in {1..100}; do
  if grep -q '^HTTP/1\.[01] 200' build/vehicle-evidence/live.headers &&
     grep -q '^HTTP/1\.[01] 200' build/vehicle-evidence/multi-live.headers; then
    break
  fi
  kill -0 "$stream_pid" "$multi_stream_pid"
  sleep 0.1
done
grep -q '^HTTP/1\.[01] 200' build/vehicle-evidence/live.headers
grep -q '^HTTP/1\.[01] 200' build/vehicle-evidence/multi-live.headers
test ! -e robot_output.xml
renode-test --results-dir build/vehicle-results --variable "VARIANT:$VARIANT" --variable "DUTY:$duty" simulation/vehicle/vehicle.robot 2>&1 | tee build/vehicle-evidence/console.log
wait "$stream_pid"
wait "$multi_stream_pid"
"${python_cmd}" -m simulation.vehicle.verify_multi_stream "$VARIANT" build/vehicle-evidence
"${python_cmd}" -m simulation.vehicle.provenance "$VARIANT" "$(git rev-parse HEAD)" "$renode_dir"
"${python_cmd}" -m simulation.vehicle.verify_stream "$VARIANT" build/vehicle-evidence
"${python_cmd}" -m simulation.vehicle.interface_observations "$VARIANT" "$(git rev-parse HEAD)" build/vehicle-evidence
