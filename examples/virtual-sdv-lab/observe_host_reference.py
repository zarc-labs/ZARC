# SPDX-License-Identifier: Apache-2.0
"""Emit the actual local portable reference application observation."""
import json
from engineering.local_exchange.virtual_engineering_host_reference import observe_local_reference

if __name__ == "__main__":
    report = observe_local_reference()
    print(json.dumps(report, sort_keys=True))
    raise SystemExit(0 if report["result"] == "PASS" else 1)
