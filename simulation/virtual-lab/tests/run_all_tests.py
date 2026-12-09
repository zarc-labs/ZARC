#!/usr/bin/env python3
"""Run every VHL model suite in this directory and report each one's own result.

The suites are script-style assertions rather than unittest cases, so unittest
discovery finds nothing here; each file is executed exactly as an operator would
run it, and the exit status is the aggregate of those runs.
"""
# SPDX-License-Identifier: MIT
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def main():
    suites = sorted(HERE.glob("test_*.py"))
    if not suites:
        print("REJECTED: no VHL model suite in this directory")
        return 2
    failed = []
    for suite in suites:
        try:
            result = subprocess.run([sys.executable, str(suite)], cwd=str(ROOT),
                                    capture_output=True, text=True, timeout=300)
        except subprocess.TimeoutExpired:
            print(f"[TIMEOUT] {suite.name}: exceeded 300s")
            failed.append(suite.name)
            continue
        lines = [line for line in ((result.stdout or "") + (result.stderr or "")).splitlines()
                 if line.strip()]
        status = "PASS" if result.returncode == 0 else "FAIL"
        print(f"[{status}] {suite.name}: {lines[-1] if lines else '(no output)'}")
        if result.returncode != 0:
            failed.append(suite.name)
    print(f"VHL model suites: {len(suites) - len(failed)}/{len(suites)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
