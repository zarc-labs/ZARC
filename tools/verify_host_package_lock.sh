#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Compare the actual installed host closure to a separately admitted inventory.
set -euo pipefail
expected="${1:?approved inventory file required}"
digest="${2:?approved inventory SHA-256 required}"
observed="${3:?observed inventory file required}"
[[ "$digest" =~ ^[0-9a-f]{64}$ ]] || { echo "Invalid approved digest" >&2; exit 1; }
actual=$(sha256sum -- "$expected")
actual=${actual%% *}
[[ "$actual" == "$digest" ]] || { echo "Approved inventory digest mismatch" >&2; exit 1; }
# Both files must have been produced for the same selected runner profile.
diff -u -- "$expected" "$observed"
