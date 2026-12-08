"""Query OSV for the exact installed Python inventory (development evidence only)."""
# SPDX-License-Identifier: MIT
import argparse
from datetime import datetime, timezone
import importlib.metadata as md
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen

API = "https://api.osv.dev/v1/querybatch"

def inventory():
    rows = {}
    for dist in md.distributions():
        name = dist.metadata.get("Name")
        if not name or not dist.version:
            raise ValueError("unidentified distribution")
        key = re.sub(r"[-_.]+", "-", name).lower()
        if key in rows:
            raise ValueError("duplicate distribution")
        rows[key] = dist.version
    if not rows:
        raise ValueError("empty installed inventory")
    return sorted(rows.items())

def query(rows):
    results = []
    for start in range(0, len(rows), 100):
        batch = rows[start:start + 100]
        body = {"queries": [{"package": {"name": name, "ecosystem": "PyPI"}, "version": version}
                            for name, version in batch]}
        req = Request(API, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with urlopen(req, timeout=30) as response:
            data = json.load(response)["results"]
        if len(data) != len(batch):
            raise ValueError("OSV response count mismatch")
        for (name, version), item in zip(batch, data):
            if item.get("next_page_token"):
                raise ValueError("OSV response pagination incomplete")
            ids = sorted({entry["id"] for entry in item.get("vulns", [])})
            results.append({"name": name, "version": version, "advisory_ids": ids,
                            "advisories": "open" if ids else "none-reported",
                            "support": "unknown"})
    return results

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--strict", action="store_true", help="hold if any advisory or unknown support status")
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    report = {"scope": "installed Python versions only; no applicability or EOL approval",
              "source": API, "checked": datetime.now(timezone.utc).isoformat(),
              "status": "HOLD", "components": []}
    try:
        report["components"] = query(inventory())
        report["status"] = "REVIEW_REQUIRED"
    except (OSError, ValueError, KeyError) as error:
        report["error"] = str(error)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 1 if args.strict or report["status"] == "HOLD" else 0

if __name__ == "__main__":
    raise SystemExit(main())
