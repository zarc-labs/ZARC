#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Capture the actual Debian package closure; this is evidence, not a lock.
set -euo pipefail
out="${1:?output directory required}"
mkdir -p "$out"
export LC_ALL=C
dpkg-query -W -f='${binary:Package}\t${Version}\t${Architecture}\t${db:Status-Status}\n' | sort > "$out/dpkg-inventory.tsv"
apt-cache policy > "$out/apt-policy.txt"
cp /etc/os-release "$out/os-release"
(
  cd "$out"
  sha256sum dpkg-inventory.tsv apt-policy.txt os-release > host-packages.sha256
)
# Admission requires an independently approved snapshot and a package/artifact lock.
