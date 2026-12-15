"""Export installed Python distributions as a partial CycloneDX 1.5 SBOM.

Run inside the selected clean environment. This covers installed Python
distributions only; native, OS, SDK, assets and dependency graph are not
resolved. Reconcile with pip install reports and build evidence before release.
"""
# SPDX-License-Identifier: Apache-2.0
import argparse
import importlib.metadata as md
import json
from pathlib import Path
import re
from urllib.parse import quote

def export():
    components = []
    seen = set()
    for dist in md.distributions():
        name = dist.metadata.get("Name")
        if not name or not dist.version:
            raise ValueError("unidentified installed distribution")
        key = re.sub(r"[-_.]+", "-", name).lower()
        if key in seen:
            raise ValueError("duplicate installed distribution: " + key)
        seen.add(key)
        purl = "pkg:pypi/" + quote(key, safe="-") + "@" + quote(dist.version, safe="")
        properties = [{"name": "zarc:requires-dist", "value": requirement}
                      for requirement in sorted(dist.requires or [])]
        license_expression = dist.metadata.get("License-Expression")
        if license_expression:
            properties.append({"name": "zarc:declared-license-expression", "value": license_expression})
        components.append({"type": "library", "name": name, "version": dist.version,
                           "purl": purl, "bom-ref": purl, "properties": properties})
    return {"bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
            "metadata": {"properties": [{"name": "zarc:scope", "value": "installed Python only"},
                                        {"name": "zarc:closure", "value": "partial; dependency edges unresolved"}]},
            "components": sorted(components, key=lambda x: x["purl"])}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(export(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

if __name__ == "__main__":
    main()
