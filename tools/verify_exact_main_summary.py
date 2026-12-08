"""Validate exact-main aggregate evidence; never authorize a product release."""
# SPDX-License-Identifier: MIT
import argparse
import hashlib
import json
from pathlib import Path
import re
from tools.aggregate_verification import EXPECTED

def validate(data, commit):
    if not re.fullmatch(r"[0-9a-f]{40}", commit) or data.get("commit") != commit:
        raise ValueError("exact commit mismatch")
    if data.get("verdict") != "PASS" or data.get("terminal") is not True:
        raise ValueError("exact-main verification is incomplete")
    if data.get("acceptance") != "NOT RUN" or data.get("api_error"):
        raise ValueError("invalid scope or API failure")
    rows = data.get("workflows")
    if not isinstance(rows, list) or len(rows) != len(EXPECTED):
        raise ValueError("incomplete workflow inventory")
    if {row.get("name") for row in rows} != set(EXPECTED):
        raise ValueError("unexpected workflow inventory")
    for row in rows:
        if (row.get("state") != "PASS" or row.get("conclusion") != "success"
                or type(row.get("run_id")) is not int or row["run_id"] <= 0
                or type(row.get("attempt")) is not int or row["attempt"] <= 0):
            raise ValueError("invalid workflow success evidence")
    if len({row["run_id"] for row in rows}) != len(rows):
        raise ValueError("duplicate workflow run ID")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    raw = args.summary.read_bytes()
    validate(json.loads(raw), args.commit)
    print("Exact-main development verification evidence present:", hashlib.sha256(raw).hexdigest())
    print("Product acceptance NOT RUN")

if __name__ == "__main__":
    main()
