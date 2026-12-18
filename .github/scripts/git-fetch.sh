#!/usr/bin/env bash
# Retry a read-only git network fetch against an upstream repository.
#
# Measured at run 50399050395, job "verify-simulator-readiness / vss": the step
# "Check official VSS 4.2 and 5.0 release asset compatibility" died at 22:18:25Z with
#
#   fatal: unable to access 'https://github.com/COVESA/vehicle_signal_specification.git/':
#   SSL connection timeout
#
# and exited 128 five minutes after it started. The curl calls in the same step carry
# --retry 3; the git calls in it carried nothing. This is the same fetch class that
# took out six Zephyr projects across runs 50390581454 and 50394881456, which #1512
# absorbed for `west update` in .github/scripts/west-update.sh.
#
# Only the transport is retried, and only within a per-attempt ceiling so that a
# stalled socket cannot silently consume the job's whole timeout budget. Every caller
# keeps its own assertions: the ref-count check, the pinned commit check and the
# digest comparisons all stay at the call site. A definitive answer is never retried:
# `git ls-remote --exit-code` returns 2 when the ref does not exist, which is a real
# result about the upstream and is passed straight through.
set -euo pipefail

attempts="${GIT_FETCH_ATTEMPTS:-3}"
delay="${GIT_FETCH_RETRY_DELAY:-15}"
attempt_timeout="${GIT_FETCH_ATTEMPT_TIMEOUT:-300}"
attempt=1

while [ "$attempt" -le "$attempts" ]; do
  output=""
  rc=0
  output=$(timeout --preserve-status --kill-after=10 "$attempt_timeout" git "$@" 2>&1) || rc=$?
  if [ "$rc" -eq 0 ]; then
    if [ -n "$output" ]; then
      printf '%s\n' "$output"
    fi
    if [ "$attempt" -gt 1 ]; then
      echo "git $1 succeeded on attempt $attempt of $attempts" >&2
    fi
    exit 0
  fi
  if [ "$rc" -eq 2 ] && [ "$1" = "ls-remote" ]; then
    printf '%s\n' "$output" >&2
    echo "git $* reports the ref is absent; that is an answer, not a transport failure" >&2
    exit 2
  fi
  echo "git $* attempt $attempt of $attempts failed (exit $rc):" >&2
  printf '%s\n' "$output" >&2
  if [ "$attempt" -lt "$attempts" ]; then
    sleep "$delay"
  fi
  attempt=$((attempt + 1))
done

echo "git $* failed after $attempts attempts within a ${attempt_timeout}s per-attempt ceiling;" \
  "the upstream is unreachable from this runner" >&2
exit 1
