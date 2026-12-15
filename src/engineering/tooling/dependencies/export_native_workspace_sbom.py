"""Export selected Zephyr workspace and installed host packages as partial CycloneDX evidence."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import quote

def components(checkouts, packages):
    result = []
    seen = set()
    for line in checkouts.splitlines():
        name, revision, commit = line.split("\t")
        if commit == "UNCLONED":
            continue
        if not re.fullmatch(r"[0-9a-f]{40}", commit) or not name:
            raise ValueError("invalid checkout identity")
        ref = "git:" + name + "@" + commit
        if ref in seen:
            raise ValueError("duplicate checkout")
        seen.add(ref)
        result.append({"type": "library", "name": name, "version": commit, "bom-ref": ref,
                       "properties": [{"name": "zarc:west-revision", "value": revision},
                                      {"name": "zarc:scope", "value": "workspace source checkout"}]})
    for line in packages.splitlines():
        name, version, architecture, status = line.split("\t")
        if status != "installed":
            continue
        ref = "pkg:deb/ubuntu/" + quote(name.split(":")[0], safe="") + "@" + quote(version, safe="") + "?arch=" + quote(architecture, safe="")
        if ref in seen:
            raise ValueError("duplicate installed Debian package")
        seen.add(ref)
        result.append({"type": "library", "name": name, "version": version, "purl": ref, "bom-ref": ref,
                       "properties": [{"name": "zarc:scope", "value": "installed host package; not necessarily linked"}]})
    if not result:
        raise ValueError("empty native inventory")
    return sorted(result, key=lambda item: item["bom-ref"])

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkouts", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    packages = subprocess.check_output(["dpkg-query", "-W", "-f",
        "${binary:Package}\\t${Version}\\t${Architecture}\\t${db:Status-Status}\\n"], text=True)
    result = {"bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
              "metadata": {"properties": [{"name": "zarc:scope", "value": "Zephyr checkouts and installed Debian packages"},
                                           {"name": "zarc:closure", "value": "partial; native linkage, SDK bundles, firmware and distribution unresolved"}]},
              "components": components(args.checkouts.read_text(encoding="utf-8"), packages)}
    args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

if __name__ == "__main__":
    main()
