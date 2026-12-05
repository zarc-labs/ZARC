#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
set -euo pipefail

lock_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
snapshot=https://snapshot.ubuntu.com/ubuntu/20261205T180000Z/pool/main
downloads=$(mktemp -d)
trap 'rm -rf -- "$downloads"' EXIT
cd "$downloads"

while read -r checksum package; do
    name=${package##*/}
    curl --fail --silent --show-error --location --proto '=https' \
        --retry 3 --max-time 60 --output "$name" "$snapshot/$package"
    printf '%s  %s\n' "$checksum" "$name" | sha256sum --check --strict
done < "$lock_dir/verification-poppler-lock.txt"

# The hosted image supplies the system libraries. Missing dependencies fail the
# step rather than being downloaded from a mutable APT index.
sudo dpkg --install ./libpoppler134_*.deb ./poppler-data_*.deb ./poppler-utils_*.deb
pdftotext -v
