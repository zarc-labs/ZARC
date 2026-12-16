#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
variant="${1:?variant required}"
case "$variant" in baseline) duty=50;; revised) duty=25;; *) exit 2;; esac
roles=(sensor gateway body observer)
mkdir -p "$GITHUB_WORKSPACE/build/vehicle-evidence"
for i in "${!roles[@]}"; do
  role="${roles[$i]}"
  out="$GITHUB_WORKSPACE/build/vehicle/$role"
  # Only the body firmware depends on the demonstration requirement.
  role_duty=50
  if [[ "$role" == body ]]; then role_duty="$duty"; fi
  west build -p always -b nucleo_h743zi "$GITHUB_WORKSPACE/simulation/vehicle/firmware" -d "$out" -- -DZARC_ROLE="$i" -DZARC_DUTY="$role_duty"
done
