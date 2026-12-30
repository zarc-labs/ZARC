#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Shared Ubuntu candidate provisioning. apt has no hash authority on a moving
# runner image, so this script records the runner image revision, the pre-install
# apt candidate versions and the post-install dpkg versions as the authority
# (audit finding M-22); see the comment at the install step.
set -euo pipefail
case "${1:-renode}" in
  renode) packages=(pkg-config libusb-1.0-0-dev libudev-dev cmake ninja-build gperf ccache device-tree-compiler python3-venv xz-utils file make gcc g++ libsdl2-2.0-0 libglib2.0-0t64 libgtk-3-0t64) ;;
  synchronized) packages=(pkg-config libusb-1.0-0-dev libudev-dev cmake ninja-build gperf ccache device-tree-compiler python3-venv xz-utils file make gcc g++ clang lld libsdl2-2.0-0 libglib2.0-0t64 libgtk-3-0t64) ;;
  virtual-runtime) packages=(pkg-config libusb-1.0-0-dev libudev-dev cmake ninja-build gperf device-tree-compiler python3-venv gcc g++ gcc-multilib g++-multilib make file) ;;
  *) echo "Unknown native host profile" >&2; exit 2 ;;
esac
# Bounded transport: the 2026-12-30 cancellation of "verify-renode-peripherals /
# peripheral (io, gpio integrated watchdog)" at run 52682245390 was an unguarded
# `apt-get update` stalling for 19m49s on one runner's mirror list, which consumed
# that leg's whole job bound. See apt-run.sh for the recipe and its limits.
bash "$(dirname "$0")/apt-run.sh" update
# Audit finding M-22, apt layer. The authority for these packages is the runner
# image revision the run executes on, not a hash: `ubuntu-24.04` is a moving tag,
# so hard-coding apt versions here would go red on the next image refresh instead
# of pinning anything. The run therefore records the evidence that makes the
# installed set reproducible: the image identity, the candidate version and
# originating archive apt resolved for each package before install, and (below)
# the exact installed version of every package afterwards.
authority="${RUNNER_TEMP:?runner temporary directory required}/native-host-apt-authority.tsv"
{
  printf 'image\t%s\t%s\n' "${ImageOS:-unknown}" "${ImageVersion:-unknown}"
  apt-cache policy "${packages[@]}"
} > "${authority}"
bash "$(dirname "$0")/apt-run.sh" install -y "${packages[@]}"
dpkg-query -W -f='${binary:Package}\t${Version}\t${Architecture}\n' | sort > "${RUNNER_TEMP:?runner temporary directory required}/native-host-packages.tsv"
# Make the record durable inside the run instead of leaving it in a temporary
# directory: the step summary carries the selected profile, the image revision and
# the installed host package versions.
if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
  {
    printf '### Native host toolchain (%s)\n\n' "${1:-renode}"
    printf -- '- runner image: `%s-%s`\n' "${ImageOS:-unknown}" "${ImageVersion:-unknown}"
    printf -- '- apt authority: `%s`\n\n' "${authority}"
    printf '```text\n'
    dpkg-query -W -f='${binary:Package} ${Version}\n' "${packages[@]}" 2>/dev/null || true
    printf '```\n'
  } >> "${GITHUB_STEP_SUMMARY}"
fi
