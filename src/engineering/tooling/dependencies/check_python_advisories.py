"""Query OSV for the exact installed Python inventory (development evidence only)."""
# SPDX-License-Identifier: Apache-2.0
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
                            # OSV querybatch carries no support or EOL signal for PyPI,
                            # so this tool states no support position at all.
                            "support": "NOT ESTABLISHED"})
    return results


def assess(components):
    """Derive the report status and the components a strict run must hold on."""
    flagged = sorted(row["name"] for row in components if row["advisory_ids"])
    return ("ADVISORIES_REPORTED" if flagged else "NO_ADVISORIES_REPORTED"), flagged


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--strict", action="store_true",
                        help="hold (exit 1) when any installed distribution reports a known "
                             "advisory or the query fails; support status is never assumed")
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    report = {"scope": "installed Python versions only; no applicability or EOL approval",
              "source": API, "checked": datetime.now(timezone.utc).isoformat(),
              "status": "HOLD", "components": [], "components_with_advisories": [],
              "support_status": "NOT ESTABLISHED", "acceptance": "NOT RUN"}
    try:
        report["components"] = query(inventory())
        report["status"], report["components_with_advisories"] = assess(report["components"])
    except (OSError, ValueError, KeyError) as error:
        report["error"] = str(error)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    unresolved = report["status"] == "HOLD"
    print(f"Python advisories: {report['status']}, "
          f"{len(report['components_with_advisories'])} components with advisories; "
          f"support NOT ESTABLISHED; acceptance NOT RUN")
    if unresolved:
        return 1
    return 1 if args.strict and report["components_with_advisories"] else 0

if __name__ == "__main__":
    raise SystemExit(main())
