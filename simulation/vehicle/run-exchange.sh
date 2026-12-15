#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Shared cross-variant engineering exchange for CI and the local SIL lab.
set -euo pipefail
mode=${1:?Specify local or isolated}
python_cmd=${2:-python3}
case "$mode" in local|isolated) ;; *) exit 2;; esac

# Execute H0 and bind actual SIL observations in a distinct envelope
"${python_cmd}" -m engineering.local_exchange demo --created 2026-01-01T00:00:00Z
"${python_cmd}" -m engineering.simulation.verification_package build --h0 build/h0/package --evidence build/captures --scenario simulation/vehicle/scenario.json --output build/vehicle-exchange > build/vehicle-exchange.sha256
"${python_cmd}" -m engineering.simulation.verification_package build --h0 build/h0/package --evidence build/captures --scenario simulation/vehicle/scenario.json --output build/vehicle-exchange-repeat > build/vehicle-exchange-repeat.sha256
diff -qr build/vehicle-exchange build/vehicle-exchange-repeat
cmp build/vehicle-exchange.sha256 build/vehicle-exchange-repeat.sha256

# Verify recipient envelope in isolated network namespace
if [[ "$mode" == isolated ]]; then
  sudo unshare --net runuser -u "$(id -un)" -- env PYTHONPATH="$PWD/src:$PWD" "$(command -v "$python_cmd")" -B -m engineering.simulation.verification_package verify --bundle build/vehicle-exchange --expected-digest "$(cat build/vehicle-exchange.sha256)" | tee build/vehicle-verify.json
else
  "${python_cmd}" -B -m engineering.simulation.verification_package verify --bundle build/vehicle-exchange --expected-digest "$(cat build/vehicle-exchange.sha256)" | tee build/vehicle-verify.json
fi

# Generate deterministic offline presentation from verified evidence
"${python_cmd}" -B -m engineering.simulation.vehicle_presentation --bundle build/vehicle-exchange --expected-digest "$(cat build/vehicle-exchange.sha256)" --output build/vehicle-presentation.html
"${python_cmd}" -B -m engineering.simulation.vehicle_presentation --bundle build/vehicle-exchange --expected-digest "$(cat build/vehicle-exchange.sha256)" --output build/vehicle-presentation-repeat.html
cmp build/vehicle-presentation.html build/vehicle-presentation-repeat.html

# Assess recipient contracts against verified native evidence
for output in build/native-recipient-review.json build/native-recipient-review-repeat.json; do
  "${python_cmd}" -B -m engineering.local_exchange.native_recipient_review --bundle build/vehicle-exchange --expected-digest "$(cat build/vehicle-exchange.sha256)" --expected-source-commit "$(git rev-parse HEAD)" --profiles tests/fixtures/local-engineering/native-recipient-profiles.json --output "$output"
done
cmp build/native-recipient-review.json build/native-recipient-review-repeat.json
"${python_cmd}" -B -m engineering.local_exchange.one_to_many_campaign --repeats 3

# Generate per-ECU fixture coverage inventory from verified native evidence
"${python_cmd}" -B -m engineering.simulation.ecu_coverage --bundle build/vehicle-exchange --expected-digest "$(cat build/vehicle-exchange.sha256)" --output build/ecu-coverage.json

# Measure static load ranges of every verified ECU image
"${python_cmd}" -B -m engineering.simulation.ecu_resources --bundle build/vehicle-exchange --expected-digest "$(cat build/vehicle-exchange.sha256)" --output build/ecu-resources.json

# Export evidence-bound portable vehicle scenes
for variant in baseline revised; do
  for run in first second; do
    output="build/vehicle-$variant-$run.gltf"
    "${python_cmd}" -B -m engineering.simulation.vehicle_scene --bundle build/vehicle-exchange --expected-digest "$(cat build/vehicle-exchange.sha256)" --variant "$variant" --run "$run" --output "$output"
    "${python_cmd}" -B -m engineering.simulation.vehicle_scene --bundle build/vehicle-exchange --expected-digest "$(cat build/vehicle-exchange.sha256)" --variant "$variant" --run "$run" --output "$output.repeat"
    cmp "$output" "$output.repeat"
  done
done
