#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Assert that the pinned ZARC-Studio revision is still reachable from Studio main and
# report how far it has drifted. One gate for every cross-repo Studio pin so that the
# reachability rule and the lag tolerance cannot diverge between workflows.
#
# Usage: verify-studio-pin.sh STUDIO_DIR REMOTE_URL SEVERITY
#   STUDIO_DIR  a git working tree containing the pinned Studio revision
#   REMOTE_URL  where to fetch Studio main from
#   SEVERITY    "error" for a live pin that must be refreshed, "warn" for a
#               frozen historical baseline recorded under frozen_baselines
#
# Environment: STUDIO_COMMIT and STUDIO_MAX_BEHIND, both read from
# .github/zarc-studio-pin.json by the calling workflow.
set -euo pipefail
dir="${1:?Studio checkout path required}"
remote="${2:?Studio remote URL required}"
severity="${3:?error or warn required}"
commit="${STUDIO_COMMIT:?STUDIO_COMMIT required}"
max_behind="${STUDIO_MAX_BEHIND:?STUDIO_MAX_BEHIND required}"
if [[ ! "$commit" =~ ^[0-9a-f]{40}$ ]]; then
  echo "Expected a 40-character pinned commit, observed: $commit" >&2
  exit 1
fi
if [[ "$severity" != error && "$severity" != warn ]]; then
  echo "Severity must be error or warn, observed: $severity" >&2
  exit 1
fi
# The pin check is a network gate, so a stalled transport must not decide the verdict: this fetch
# sits in every job that audits the Studio baseline, including verify-repository-inventory, whose
# 15-minute budget also carries three inventory runs. Same class as #1512 and #1513. The unshallow
# fetch below is deliberately left bare: a refusal to deepen is a real answer that the warning
# branch already handles, and retrying it would only spend budget re-asking.
GIT_FETCH_ATTEMPTS=2 GIT_FETCH_ATTEMPT_TIMEOUT=180 GIT_FETCH_RETRY_DELAY=10 \
  bash "$(cd "$(dirname "$0")" && pwd)/git-fetch.sh" -C "$dir" fetch --no-tags "$remote" main
# A grafted checkout makes rev-list count the shallow window instead of the drift, because the
# pinned commit's own ancestry is truncated at the graft. Measured 2026-12-18: against an
# actions/checkout default (fetch-depth 1) Studio tree this script reported the pin "2968 commits
# behind main" when git rev-list --count in a complete clone of the same two revisions gives 12.
# Deepen before measuring so the number in the message means what it says; the reachability rule
# below is a merge-base test and is unaffected either way.
if [ "$(git -C "$dir" rev-parse --is-shallow-repository)" = "true" ]; then
  if ! git -C "$dir" fetch --unshallow --no-tags "$remote" main; then
    printf '::warning::The Studio tree at %s is shallow and could not be unshallowed; the lag reported below is a lower bound, not a measurement\n' "$dir"
  fi
fi
head_sha="$(git -C "$dir" rev-parse FETCH_HEAD)"
# A pin that no longer reaches main certifies a revision nobody can build on, which
# is a defect whatever the drift tolerance says.
if ! git -C "$dir" merge-base --is-ancestor "$commit" FETCH_HEAD; then
  printf '::error::Pinned Studio revision %s is not reachable from Studio main %s; refresh .github/zarc-studio-pin.json in this repository\n' "$commit" "$head_sha"
  exit 1
fi
lag="$(git -C "$dir" rev-list --count "$commit"..FETCH_HEAD)"
printf 'Pinned Studio revision %s is merged into main, which is %s commits ahead (%s).\n' "$commit" "$lag" "$head_sha"
if (( lag > max_behind )); then
  if [[ "$severity" == error ]]; then
    printf '::error::Studio pin %s is %s commits behind main %s; refresh studio_commit in .github/zarc-studio-pin.json in this repository\n' "$commit" "$lag" "$head_sha"
    exit 1
  fi
  printf '::warning::Frozen Studio baseline %s is %s commits behind main %s; this is intentional for a pinned historical baseline - see frozen_baselines in .github/zarc-studio-pin.json\n' "$commit" "$lag" "$head_sha"
fi
