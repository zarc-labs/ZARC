# SPDX-License-Identifier: Apache-2.0
"""Require execution of registered CTest scope; never grant product acceptance."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from xml.etree import ElementTree

from engineering.tooling.evidence.native_evidence import inventory, results


def check(registered, observed, required):
    """Both the mandatory suite names and every registered test must pass."""
    if not required or not registered:
        raise ValueError("nonempty required and registered test scope needed")
    missing_registration = sorted(set(required) - set(registered))
    missing_execution = sorted(set(registered) - set(observed))
    unexpected_execution = sorted(set(observed) - set(registered))
    not_passed = {name: state for name, state in sorted(observed.items())
                  if state != "PASS"}
    errors = missing_registration or missing_execution or unexpected_execution or not_passed
    return {"scope_verdict": "FAIL" if errors else "PASS",
            "required": sorted(set(required)), "registered": len(registered),
            "observed": len(observed), "missing_registration": missing_registration,
            "missing_execution": missing_execution,
            "unexpected_execution": unexpected_execution, "not_passed": not_passed,
            "acceptance": "NOT RUN"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--junit", type=Path, required=True)
    parser.add_argument("--require", action="append", required=True)
    args = parser.parse_args(argv)
    # A repeated XML identity is ambiguous even if both entries say PASS.
    names = [case.get("name") for case in ElementTree.parse(args.junit).getroot().iter("testcase")]
    if len(set(names)) != len(names):
        raise ValueError("duplicate JUnit test identity")
    report = check(inventory(args.inventory), results(args.junit), args.require)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["scope_verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
