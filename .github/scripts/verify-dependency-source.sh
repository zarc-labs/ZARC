#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Verify a checked-out source against an independently approved immutable SHA.
set -euo pipefail
repo="${1:?checkout path required}"
expected="${2:?approved commit required}"
if [[ ! "$expected" =~ ^[0-9a-f]{40}$ ]]; then
  echo "Expected an independently approved 40-character commit" >&2
  exit 1
fi
actual=$(git -C "$repo" rev-parse --verify HEAD)
if [[ "$actual" != "$expected" ]]; then
  printf 'Source identity mismatch: expected %s, observed %s\n' "$expected" "$actual" >&2
  exit 1
fi
printf '%s\n' "$actual"
