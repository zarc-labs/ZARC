"""Fail-closed verdict for the single ZARC CI/CD entry point."""
# SPDX-License-Identifier: MIT
import argparse
import json
import os
from pathlib import Path

CHECKS = {
    "terminology": "Check repository terminology",
    "register": "Prepare implementation register",
    "independent-review": "Prepare independent architecture review inputs",
    "core-verification": "Verify 5.0.0 requirements",
    "architecture": "Verify architecture package",
    "clause-review": "Verify architecture clause review inventory",
    "requirement-review": "Verify requirement semantic review",
    "engineering-services": "Verify engineering services",
    "local-engineering": "Verify local engineering workflow",
    "native-binding": "Verify native alpha CAN FD binding",
    "native-core": "Verify candidate native core",
    "zephyr-runtime": "Verify virtual Zephyr runtime",
    "renode-host": "Verify Renode host evidence tooling",
    "renode-peripherals": "Verify parallel Renode peripherals",
    "renode-smoke": "Verify Renode virtual prototype",
    "signed-records": "Verify signed records and update validation",
    "simulator-readiness": "Verify portable simulator checks",
    "synchronized-simulation": "Verify isolated Renode SIL Kit clock bridge",
    "vehicle-demonstrator": "Verify integrated virtual vehicle demonstrator",
    "priority-regressions": "Verify priority host and virtual regressions",
    "canopen": "Verify isolated native CANopen",
    "canxl": "Verify isolated native CAN XL",
    "flexray": "Verify isolated native FlexRay SIL Kit event path",
    "isobus": "Verify isolated native ISOBUS gateway",
    "isotp": "Verify isolated native ISO-TP",
    "j1939": "Verify isolated native J1939",
    "taprio": "Verify isolated native TAPRIO",
    "virtual-campaign": "Virtual lab campaign",
}
QUICK = frozenset(["core-verification","clause-review","requirement-review","engineering-services","signed-records","register"])
VIRTUAL = frozenset(("renode-host", "virtual-campaign"))
FULL = frozenset(CHECKS) - {"virtual-campaign"}
MODES = {"quick": QUICK, "full": FULL, "virtual": VIRTUAL, "release": FULL}


def verdict(mode, needs, revision):
    """Selected checks must succeed; unselected checks must be skipped."""
    selected = MODES.get(mode, frozenset())
    expected = set(CHECKS) | {"plan"}
    valid = (mode in MODES and isinstance(needs, dict)
             and set(needs) == expected)
    if not isinstance(needs, dict):
        needs = {}
    rows = []
    for job in ("plan", *CHECKS):
        entry = needs.get(job)
        result = entry.get("result") if isinstance(entry, dict) else None
        required = job == "plan" or job in selected
        state = ("PASS" if result == "success" else "FAIL" if result == "failure"
                 else "INCOMPLETE") if required else (
                    "NOT SELECTED" if result == "skipped" else "INCOMPLETE")
        rows.append({"job": job, "name": CHECKS.get(job, "Plan"),
                     "selected": required, "result": result, "state": state})
    states = {row["state"] for row in rows}
    result = ("FAIL" if "FAIL" in states else
              "INCOMPLETE" if not valid or "INCOMPLETE" in states else
              "PASS" if mode in ("full", "release") else "SCOPED PASS")
    return {"schema": "zarc.master-ci-verdict/1", "commit": revision,
            "mode": mode, "verdict": result, "workflows": rows,
            "acceptance": "NOT RUN", "publication_authority": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        needs = json.loads(os.environ["ZARC_CI_RESULTS"])
    except (ValueError, KeyError):
        needs = None
    report = verdict(os.environ.get("ZARC_CI_MODE", ""), needs,
                     os.environ["GITHUB_SHA"])
    report.update(event=os.environ.get("GITHUB_EVENT_NAME"),
                  ref=os.environ.get("GITHUB_REF"),
                  run_id=os.environ.get("GITHUB_RUN_ID"),
                  run_attempt=os.environ.get("GITHUB_RUN_ATTEMPT"))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(report["verdict"], report["mode"], report["commit"])
    for row in report["workflows"]:
        if row["state"] in ("FAIL", "INCOMPLETE"):
            print(row["job"], row["state"], row["result"])
    return 0 if report["verdict"] in ("PASS", "SCOPED PASS") else 1


if __name__ == "__main__":
    raise SystemExit(main())
