#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
out="${1:?output directory required}"
mkdir -p "$out"
west manifest --resolve > "$out/west-manifest-resolved.yml"
west list -f '{name}|{abspath}|{revision}' > "$out/west-projects.txt"
while IFS='|' read -r name path revision; do
  if [[ -d "$path/.git" || -f "$path/.git" ]]; then
    printf '%s\t%s\t%s\n' "$name" "$revision" "$(git -C "$path" rev-parse HEAD)"
  else
    printf '%s\t%s\tUNCLONED\n' "$name" "$revision"
  fi
done < "$out/west-projects.txt" > "$out/west-checkouts.tsv"
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
bash "$script_dir/../../.github/scripts/verify-dependency-source.sh" zephyr 413b789deb391d3a37d06b463288a5fe765ee57e
repo_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
PYTHONPATH="$repo_root/src:$repo_root" python -m engineering.tooling.dependencies.export_native_workspace_sbom --checkouts "$out/west-checkouts.tsv" --out "$out/native-workspace-sbom.cdx.json"
PYTHONPATH="$repo_root/src:$repo_root" python -m engineering.tooling.dependencies.export_python_sbom --out "$out/python-environment-sbom.cdx.json"
python -m pip inspect > "$out/pip-inspect.json"
