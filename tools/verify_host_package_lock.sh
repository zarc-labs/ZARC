#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Verify a host package inventory against a pinned SHA-256 and an observed snapshot.
set -euo pipefail
expected="${1:?expected inventory required}"
digest="${2:?expected SHA-256 required}"
observed="${3:?observed inventory required}"
if [[ ! "$digest" =~ ^[0-9a-f]{64}$ ]]; then
  echo "Expected a 64-character SHA-256 digest" >&2
  exit 1
fi
actual=$(sha256sum "$expected" | cut -d ' ' -f 1)
if [[ "$actual" != "$digest" ]]; then
  printf 'Inventory digest mismatch: expected %s, observed %s\n' "$digest" "$actual" >&2
  exit 1
fi
if ! diff -q "$expected" "$observed" >/dev/null 2>&1; then
  echo "Inventory drift detected" >&2
  exit 1
fi
