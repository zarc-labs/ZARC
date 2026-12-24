"""Build and independently verify a portable development-only evidence envelope."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import json
import re
import shutil
from xml.etree import ElementTree as ET
from pathlib import Path
from engineering.local_exchange.serialization import load_json, sha256_file, write_json
from engineering.local_exchange.verify_package import verify_package
# `simulation.vehicle.verify_stream` is checkout fixture code that the wheel does
# not ship (pyproject.toml packages only `engineering*` and `website*`), so the
# import is deferred to `evaluate`, the one function that calls it. Importing this
# module from an installed distribution must not raise ModuleNotFoundError; the
# other modules here that reach the same tree already defer it the same way
# (`native_ecu.py`, `native_ecu_renode.py`, `qemu_provider.py`).
from .provider import ROLES, VARIANTS, RenodeArtifactProvider, compare_replays, change_impact

HEX = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")
MAX_FILE = 16 * 1024 * 1024
MAX_FILES = 256


def inventory(root: Path) -> dict:
    if root.is_symlink() or not root.is_dir():
        raise ValueError("invalid bundle root")
    records = {}
    for p in sorted(root.rglob("*")):
        if p.is_symlink():
            raise ValueError("symlinks are not admitted")
        if p.is_dir():
            continue
        if not p.is_file() or p.stat().st_size > MAX_FILE:
            raise ValueError("invalid or oversized artifact")
        name = p.relative_to(root).as_posix()
        if name != "manifest.json":
            records[name] = sha256_file(p)
        if len(records) > MAX_FILES:
            raise ValueError("artifact count exceeded")
    return records


def provenance(path: Path, variant: str) -> dict:
    record = load_json(path)
    if (set(record) != {"source_commit", "variant", "renode_version", "zephyr_version",
                        "sdk_version", "models", "elfs", "scenario_sha256", "workspace_sha256", "robot_sha256"}
        or record["variant"] != variant or not COMMIT.fullmatch(record["source_commit"])
        or record["renode_version"] != "1.17.1" or record["zephyr_version"] != "4.2.0"
        or record["sdk_version"] != "0.17.2" or set(record["elfs"]) != set(ROLES)
        or set(record["models"]) != {"board", "soc", "common"}):
        raise ValueError("invalid provenance")
    for value in [*record["elfs"].values(), *record["models"].values(),
                  record["scenario_sha256"], record["workspace_sha256"], record["robot_sha256"]]:
        if not isinstance(value, str) or not HEX.fullmatch(value):
            raise ValueError("invalid provenance digest")
    return record


def evaluate(root: Path) -> dict:
    inventory(root)
    scenario = load_json(root / "scenario.json")
    if (scenario.get("schema") != "zarc.fixture.vehicle-light/1" or
        scenario.get("id") != "DEMO-LIGHT-001" or scenario.get("stimuli") != [0,1,0] or
        scenario.get("roles") != list(ROLES) or scenario.get("acceptance") != "NOT RUN" or
        {k:v.get("duty") for k,v in scenario.get("variants",{}).items()} != VARIANTS):
        raise ValueError("unexpected logical scenario contract")
    h0 = verify_package(root / "h0")
    if h0["verdict"] != "PASS" or load_json(root / "h0/manifest.json")["conformance"]["level"] != "C0":
        raise ValueError("H0 package failed verification or is outside C0")
    provider = RenodeArtifactProvider()
    observations = {}
    provenance_records = {}
    for variant in VARIANTS:
        folder = root / variant
        record = provenance(folder / "provenance.json", variant)
        if record["scenario_sha256"] != sha256_file(root / "scenario.json"):
            raise ValueError("scenario digest mismatch")
        if record["robot_sha256"] != sha256_file(folder / "robot.xml"):
            raise ValueError("Robot result digest mismatch")
        if record["workspace_sha256"] != sha256_file(folder / "west-checkouts.tsv"):
            raise ValueError("workspace digest mismatch")
        if any(record["elfs"][r] != sha256_file(folder / "elfs" / f"{r}.elf") for r in ROLES):
            raise ValueError("ELF digest mismatch")
        if any(record["models"][r] != sha256_file(folder / "models" / f"{r}.repl")
               for r in ("board","soc","common")):
            raise ValueError("model digest mismatch")
        tests = ET.parse(folder / "robot.xml").getroot().findall(".//test")
        if (len(tests) != 2 or {t.get("name") for t in tests} !=
            {"Run A Native Four Node Scenario", "Run B Native Four Node Scenario"} or
            any(t.find("status") is None or t.find("status").get("status") != "PASS" for t in tests)):
            raise ValueError("native Robot tests did not both pass")
        provenance_records[variant] = record
        from simulation.vehicle.verify_stream import verify_stream
        verify_stream(folder, variant)
        a, b = [provider.observe(folder / run, variant) for run in ("a", "b")]
        observations[variant] = {"first": a, "second": b, "replay": compare_replays(a,b)}
    first, second = (provenance_records[v] for v in VARIANTS)
    for k in ("source_commit","renode_version","zephyr_version","sdk_version","models",
              "scenario_sha256","workspace_sha256"):
        if first[k] != second[k]:
            raise ValueError(f"configuration drift: {k}")
    # Rebuilds can differ by paths or generated metadata. Require the body image
    # to differ, and report actual other image equality rather than assume it.
    if first["elfs"]["body"] == second["elfs"]["body"]:
        raise ValueError("changed body image has identical hash")
    impact = change_impact()
    impact["unchanged_image_hashes"] = [r for r in ROLES if first["elfs"][r] == second["elfs"][r]]
    # Measurable-difference and unavailable-coverage reporting: the envelope
    # records the differences it actually detects and declares the scoped
    # coverage an independent tool cannot obtain from this development fixture.
    fidelity = {
        "measurable_differences": {
            "replay_comparison": {variant: observations[variant]["replay"]
                                  for variant in VARIANTS},
            "body_image_differs_between_variants": True,
            "unchanged_image_hashes": impact["unchanged_image_hashes"],
        },
        "unavailable_coverage": {
            "independent_tool_reproduction": "NOT RUN",
            "physical_correlation": "NOT RUN",
            "producer_authentication": "NOT ASSERTED",
            "oracle_authentication": "NOT RUN",
        },
        "preserved_identity": {
            "scenario_sha256": sha256_file(root / "scenario.json"),
            "oracle_robot_sha256": {variant: provenance_records[variant]["robot_sha256"]
                                    for variant in VARIANTS},
            "provider_version": {"renode": first["renode_version"],
                                 "zephyr": first["zephyr_version"],
                                 "sdk": first["sdk_version"]},
        },
    }
    return {"schema": "zarc.development-envelope/1", "environment": "SIL",
            "acceptance": "NOT RUN", "conformance": "C0", "h0_package_id": h0["package_id"],
            "h0_evidence_class": "SYNTHETIC_HOST", "provider_observations": observations,
            "provenance": provenance_records, "impact": impact, "fidelity": fidelity,
            "limitations": ["developer-generated fixture and oracle",
                            "no independent acceptance or physical correlation",
                            "provenance statements need trusted external digest and producer review",
                            "Robot result bytes bound, not independently authenticated"]}


def build(h0: Path, evidence: Path, scenario: Path, output: Path) -> str:
    # Never overwrite an existing destination or copy links.
    for source in [h0, evidence]:
        inventory(source)
    if output.exists() or output.is_symlink():
        raise ValueError("output must not exist")
    if scenario.is_symlink() or not scenario.is_file():
        raise ValueError("invalid scenario file")
    output.mkdir(parents=True)
    shutil.copytree(h0, output / "h0")
    shutil.copyfile(scenario, output / "scenario.json")
    for variant in VARIANTS:
        source = evidence / variant
        target = output / variant
        target.mkdir()
        for name in ("provenance.json", "robot.xml", "west-checkouts.tsv", "live.sse"):
            shutil.copyfile(source / name, target / name)
        for run in ("a", "b", "elfs", "models"):
            shutil.copytree(source / run, target / run)
    data = evaluate(output)
    data["artifacts"] = inventory(output)
    write_json(output / "manifest.json", data)
    return sha256_file(output / "manifest.json")


def verify(root: Path, expected_digest: str) -> dict:
    inventory(root)
    if not HEX.fullmatch(expected_digest) or sha256_file(root / "manifest.json") != expected_digest:
        raise ValueError("trusted manifest digest mismatch")
    declared = load_json(root / "manifest.json")
    evaluated = evaluate(root)
    evaluated["artifacts"] = inventory(root)
    if declared != evaluated:
        raise ValueError("manifest or evidence differs from recomputed results")
    return {"verdict": "PASS", "integrity": "PASS", "acceptance": "NOT RUN",
            "manifest_sha256": expected_digest}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    for arg in ("h0","evidence","scenario","output"):
        b.add_argument("--"+arg, required=True, type=Path)
    v = sub.add_parser("verify")
    v.add_argument("--bundle", type=Path, required=True)
    v.add_argument("--expected-digest", required=True)
    args = parser.parse_args()
    if args.command == "build":
        print(build(args.h0,args.evidence,args.scenario,args.output))
    else:
        print(json.dumps(verify(args.bundle,args.expected_digest), sort_keys=True))


if __name__ == "__main__":
    main()
