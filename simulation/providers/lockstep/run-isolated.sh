#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
# All dependencies were provisioned before entering the network namespace.
# No host routes and exactly one interface (loopback) are permitted.
test -z "$(ip -o route show)"
test -z "$(ip -o -6 route show)"
test "$(ip -o link show | wc -l)" -eq 1
"$REGISTRY" --listen-uri silkit://127.0.0.1:8501 > build/lockstep-evidence/registry.log 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
sleep 2
kill -0 "$pid"
renode-test --results-dir build/lockstep-results simulation/providers/lockstep/lockstep.robot | tee build/lockstep-evidence/console.log

renode-test --results-dir build/lockstep-data-results simulation/providers/lockstep/data-exchange.robot | tee build/lockstep-evidence/data-console.log
