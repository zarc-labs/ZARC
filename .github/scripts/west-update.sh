#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Run `west update` with a bounded retry.
#
# Measured on 2026-12-18: consolidated run 50394881456 lost four jobs to
# "ERROR: update failed for project <name>" within four minutes, on four different
# projects (cmsis_6, percepio, edtt, cmsis-dsp), and run 50390581454 lost two more
# (acpica, hal_ethos_u) plus the lab image build (cmsis_6 again). Every one of those
# upstreams answers `git ls-remote --heads https://github.com/zephyrproject-rtos/<repo>
# main` from the maintainer machine within a second, and the projects differ between
# runs, so the failures are shared-fetch throttling under a ninety-job fan-out rather
# than a broken manifest. `west update` is resumable per project, so another pass
# completes the checkouts a transient fetch dropped.
#
# This does not let a real manifest error through: the passes are capped, the failing
# output of the last attempt is always printed, and the callers keep their own
# identity assertions on both sides of the update
# (verify-dependency-source.sh, `git diff --quiet HEAD --`, `west forall -c 'git diff
# --quiet HEAD --'`, `west manifest --freeze`). A wrapper that hid a deterministic
# failure would still leave those to fail.
set -euo pipefail

attempts="${WEST_UPDATE_ATTEMPTS:-3}"
delay="${WEST_UPDATE_RETRY_DELAY:-20}"

if [[ ! "$attempts" =~ ^[0-9]+$ ]] || [ "$attempts" -lt 1 ]; then
  printf 'WEST_UPDATE_ATTEMPTS must be a positive integer, got %s\n' "$attempts" >&2
  exit 1
fi

attempt=1
while :; do
  if output=$(west update "$@" 2>&1); then
    printf '%s\n' "$output"
    if [ "$attempt" -gt 1 ]; then
      printf 'west update completed on attempt %s of %s\n' "$attempt" "$attempts"
    fi
    exit 0
  fi
  printf 'west update attempt %s of %s failed:\n%s\n' "$attempt" "$attempts" "$output" >&2
  if [ "$attempt" -ge "$attempts" ]; then
    printf 'west update failed after %s attempts; the manifest or the network is broken\n' \
      "$attempts" >&2
    exit 1
  fi
  sleep "$delay"
  attempt=$((attempt + 1))
done
