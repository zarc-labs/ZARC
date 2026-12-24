"""Produce an ECU-by-capability inventory from the selected fixture, never inherited board coverage."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
from pathlib import Path
import re
import subprocess

from engineering.local_exchange.serialization import load_json, sha256_object, write_json
from ._utilities import require
from .provider import ROLES, VARIANTS
from .vehicle_presentation import presentation

# Every external process this gate starts is bounded [PRD-333]. The shared wrapper lives in
# engineering.tooling and cannot be imported here: docs/architecture/package-layering.json
# admits no `simulation -> tooling` edge while `tooling -> simulation` exists, so the import
# would create a new mutual pair the model has not acknowledged. The bound is applied at the
# call site instead, with the same refusal of an unbounded wait.
GIT_TIMEOUT_SECONDS = 60


def git_output(arguments, root):
    """Bounded `git` read returning stripped stdout; a stall raises subprocess.TimeoutExpired."""
    return subprocess.run(arguments, cwd=root, text=True, capture_output=True,
                          check=True, timeout=GIT_TIMEOUT_SECONDS).stdout.strip()

CATALOG = "simulation/vehicle/coverage-matrix.json"
SCENARIO = "simulation/vehicle/scenario.json"


def digest(value):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def matrix(catalog, scenario, source_commit, evidence=None):
    """Build every fixture role/variant/capability row, optionally from verified presentation.

    Callers must obtain the presentation from the existing envelope verifier.
    The public CLI enforces that boundary. No separate board result is inherited.
    """
    require(catalog["schema"] == "zarc.fixture-ecu-coverage/1"
            and catalog["scenario"] == scenario["id"] == "DEMO-LIGHT-001"
            and tuple(scenario["roles"]) == ROLES and set(scenario["variants"]) == set(VARIANTS),
            "fixture identity or inventory changed")
    require(isinstance(source_commit, str) and re.fullmatch(r"[a-f0-9]{40}", source_commit),
            "invalid source commit")
    caps = catalog["capabilities"]
    require(isinstance(caps, list) and len(caps) == len({row["capability"] for row in caps})
            and len(caps) >= 24, "incomplete capability inventory")
    for cap in caps:
        require(set(cap["roles"]) <= set(ROLES) and len(set(cap["roles"])) == len(cap["roles"]),
                "unallocated role in coverage catalog")
    if evidence is not None:
        require(evidence["schema"] == "zarc.vehicle-presentation/1"
                and evidence["source_commit"] == source_commit
                and evidence["scenario"] == scenario["id"] and evidence["integrity"] == "PASS"
                and evidence["environment"] == "SIL" and evidence["acceptance"] == "NOT RUN"
                and set(evidence["variants"]) == set(VARIANTS)
                and digest(evidence["manifest_sha256"]), "evidence revision or scope mismatch")
    rows = []
    for variant in VARIANTS:
        for role in ROLES:
            for cap in caps:
                selected = role in cap["roles"]
                row = {"variant": variant, "ecu_role": role, "capability": cap["capability"],
                       "target": catalog["target"], "provider": catalog["provider"],
                       "firmware": catalog["firmware"], "model": catalog["model"],
                       "fixture_allocation": "SELECTED_FIXTURE" if selected else "PROFILE_ALLOCATION_PENDING",
                       "model_boundary": cap["model_boundary"] if selected else "NO_INSTANCE_EVIDENCE",
                       "board_reference_cases": cap["board_cases"],
                       "test": "simulation/vehicle/vehicle.robot" if selected else None,
                       "development_observation": "NOT RUN" if selected else "NOT ASSESSED FOR INSTANCE",
                       "source_commit": source_commit, "elf_sha256": None, "capture_sha256": [],
                       "manifest_sha256": None, "remaining": cap["remaining"],
                       "acceptance": "NOT RUN"}
                if evidence is not None and selected:
                    record = evidence["variants"][variant]
                    require(set(record["elfs"]) == set(ROLES)
                            and set(record["runs"]) == {"first", "second"}, "incomplete native inventory")
                    elf = record["elfs"][role]
                    captures = [record["runs"][run][role]["sha256"] for run in ("first", "second")]
                    require(digest(elf) and all(digest(pin) for pin in captures),
                            "missing native artifact identities")
                    row.update({"development_observation": "OBSERVED_IN_VERIFIED_FIXTURE",
                                "elf_sha256": elf, "capture_sha256": captures,
                                "manifest_sha256": evidence["manifest_sha256"]})
                rows.append(row)
    expected = len(ROLES)*len(VARIANTS)*len(caps)
    require(len(rows) == expected, "incomplete ECU coverage matrix")
    return {"schema": "zarc.fixture-ecu-coverage-report/1", "source_commit": source_commit,
            "catalog_sha256": sha256_object(catalog), "scenario_sha256": sha256_object(scenario),
            "scope": catalog["scope"], "ecu_roles": list(ROLES), "variants": list(VARIANTS),
            "row_count": len(rows), "selected_fixture_rows": sum(r["fixture_allocation"] == "SELECTED_FIXTURE" for r in rows),
            "observed_fixture_rows": sum(r["development_observation"] == "OBSERVED_IN_VERIFIED_FIXTURE" for r in rows),
            "unallocated_rows": sum(r["fixture_allocation"] == "PROFILE_ALLOCATION_PENDING" for r in rows),
            "rows": rows, "product_ecu_catalog": "NOT APPROVED",
            "source_authentication": "NOT VERIFIED", "acceptance": "NOT RUN", "conformance": "C0",
            "limitations": ["Board-level tests never confer instance coverage.",
                            "Selected fixture observations are scoped sub-behavior, not full peripheral coverage.",
                            "Nonselected capabilities require a product configuration and applicability decision."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--expected-digest")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    try:
        require(bool(args.bundle) == bool(args.expected_digest), "bundle and digest must be supplied together")
        require(not git_output(["git", "status", "--porcelain", "--untracked-files=no"], root),
                "tracked checkout is not clean")
        commit = git_output(["git", "rev-parse", "HEAD"], root)
        require(args.output.resolve().is_relative_to(root / "build") and not args.output.exists(),
                "output must be a new build record")
        if args.bundle:
            require(not args.output.resolve().is_relative_to(args.bundle.resolve()), "output within evidence source")
        data = presentation(args.bundle, args.expected_digest) if args.bundle else None
        report = matrix(load_json(root / CATALOG), load_json(root / SCENARIO), commit, data)
        require(not git_output(["git", "status", "--porcelain", "--untracked-files=no"], root)
                and git_output(["git", "rev-parse", "HEAD"], root) == commit,
                "checkout changed")
        write_json(args.output, {"record": report, "record_sha256": sha256_object(report)})
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"ECU matrix refused: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
