# SPDX-License-Identifier: MIT
"""Refuse a CTest result set that does not contain the required native tests.

A workflow that only checks the CTest exit status cannot distinguish "the
principal regression suite passed" from "the principal regression suite was
never built or registered". This tool reads CTest's JUnit output and requires
each named test to be present and to have passed; a skipped or disabled test is
reported as not executed, never as evidence.
"""
from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ElementTree
from pathlib import Path


def outcomes(junit):
    """Map every recorded test case to PASS, FAIL or SKIPPED."""
    root = ElementTree.parse(junit).getroot()
    result = {}
    for case in root.iter("testcase"):
        name = case.get("name") or ""
        status = "PASS"
        for child in case:
            if child.tag in {"failure", "error"}:
                status = "FAIL"
            elif child.tag == "skipped":
                status = "SKIPPED"
        if name in result:
            raise ValueError(f"test case recorded twice: {name}")
        result[name] = status
    return result


def check(observed, required):
    if not required:
        raise ValueError("at least one required test must be named")
    missing = sorted(name for name in required if name not in observed)
    not_passed = {name: observed[name] for name in required if name in observed and observed[name] != "PASS"}
    unexpected = {name: status for name, status in sorted(observed.items()) if status != "PASS"}
    passed = not missing and not not_passed
    return {"acceptance": "PASS" if passed else "FAIL", "required": list(required),
            "missing": missing, "required_not_passed": not_passed,
            "not_passed": unexpected, "observed": len(observed)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--junit", type=Path, required=True)
    parser.add_argument("--require", action="append", required=True, metavar="NAME")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    report = check(outcomes(args.junit), args.require)
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if report["acceptance"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
