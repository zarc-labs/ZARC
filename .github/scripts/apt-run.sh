#!/usr/bin/env bash
# Bound the apt transport so a stalled mirror cannot silently eat a job's whole timeout.
#
# Measured at run 52682245390 (Consolidated main verification at main 04df5a66efc7),
# job "verify-renode-peripherals / peripheral (io, gpio integrated watchdog)": the step
# "Install build tools" began at 04:58:58Z, printed
#
#   Ign:2 http://azure.archive.ubuntu.com/ubuntu noble InRelease
#   ... (Ign for every index on the mirrored host) ...
#   Get:5 https://archive.ubuntu.com/ubuntu noble-security InRelease [126 kB]
#
# between 04:59:14Z and 04:59:16Z, then produced nothing for 19m49s until
# "##[error]The operation was canceled." at 05:19:05Z - the leg's declared
# 20-minute job bound. The same step in the eleven other legs that ran it took
# 17-33 s (median 23 s), and the three sibling peripheral legs of the same matrix
# passed the identical script. One runner's mirror list was stalling; the verdict
# of the whole consolidated tree was lost with it.
#
# This is the transport class #1512 absorbed for `west update` (west-update.sh) and
# the class git-fetch.sh absorbed for external git fetches; apt was the remaining
# unguarded network call in CI provisioning. terminology-check.yml already carried
# `-o Acquire::Retries=3`, which is the recipe applied here plus two things apt's own
# retry flag cannot do: a per-attempt wall (Acquire::Retries does not interrupt a
# socket that connects and then stalls) and a cumulative deadline (retries must not
# outlive the leg that pays for them).
#
# Only the transport is bounded. Every caller keeps its own assertions, and no
# verification claim is made softer: a leg that still cannot install its packages
# fails, with the last attempt's output and the reason printed rather than swallowed.
# A definitive answer is never retried - apt's "Unable to locate package" is a real
# result about the request, exactly as `git ls-remote` exit 2 is for a missing ref.
set -euo pipefail

attempts="${APT_RUN_ATTEMPTS:-3}"
delay="${APT_RUN_RETRY_DELAY:-10}"
attempt_timeout="${APT_RUN_ATTEMPT_TIMEOUT:-240}"
deadline="${APT_RUN_DEADLINE:-420}"
http_timeout="${APT_RUN_HTTP_TIMEOUT:-20}"
http_retries="${APT_RUN_HTTP_RETRIES:-3}"
# "-" not ":-": an explicitly empty value means "run apt-get without a prefix", which is
# what a caller that is already root needs. ":-" would silently restore sudo for it.
runner="${APT_RUN_TRANSPORT-sudo}"

if [ "$#" -eq 0 ]; then
  echo "usage: apt-run.sh <apt-get subcommand> [args...]" >&2
  exit 2
fi

start=$(date +%s)
# On an Ubuntu runner the caller is not root, so the transport is prefixed with sudo.
# A caller that already is root (a container build) sets APT_RUN_TRANSPORT="" and the
# wrapper runs apt-get directly; an empty quoted word would otherwise become argv[0].
prefix=()
if [ -n "$runner" ]; then
  prefix=("$runner")
fi
attempt=1
while [ "$attempt" -le "$attempts" ]; do
  elapsed=$(( $(date +%s) - start ))
  left=$(( deadline - elapsed ))
  if [ "$left" -le 0 ]; then
    echo "apt-get $* stopped after $((attempt - 1)) attempt(s): the ${deadline}s cumulative" \
      "wall for this step was reached, so the leg keeps its remaining budget" >&2
    exit 1
  fi
  ceiling=$attempt_timeout
  if [ "$left" -lt "$ceiling" ]; then
    ceiling=$left
  fi
  log=$(mktemp)
  rc=0
  set +e
  timeout --preserve-status --kill-after=10 "$ceiling" \
    ${prefix[@]+"${prefix[@]}"} apt-get \
    -o "Acquire::http::Timeout=${http_timeout}" \
    -o "Acquire::https::Timeout=${http_timeout}" \
    -o "Acquire::Retries=${http_retries}" \
    "$@" 2>&1 | tee "$log"
  rc=${PIPESTATUS[0]}
  set -e
  if [ "$rc" -eq 0 ]; then
    rm -f "$log"
    if [ "$attempt" -gt 1 ]; then
      echo "apt-get $* succeeded on attempt $attempt of $attempts" >&2
    fi
    exit 0
  fi
  if grep -q "Unable to locate package" "$log"; then
    rm -f "$log"
    echo "apt-get $* reports an unresolvable package name (exit $rc); that is an answer" \
      "about the request, not a transport failure, so it is not retried" >&2
    exit "$rc"
  fi
  echo "apt-get $* attempt $attempt of $attempts failed (exit $rc) within a ${ceiling}s ceiling" >&2
  rm -f "$log"
  if [ "$attempt" -lt "$attempts" ]; then
    sleep "$delay"
  fi
  attempt=$((attempt + 1))
done

echo "apt-get $* failed after $attempts attempts bounded by a ${attempt_timeout}s per-attempt" \
  "ceiling and a ${deadline}s cumulative wall; the archive is unreachable from this runner" >&2
exit 1
