"""Read-only reconciliation of retained selected P01 campaign artifacts."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path
import sys
import subprocess
from xml.etree.ElementTree import ParseError

from .lockstep_native_campaign import canonical, check_source, digest, hash_file, require
from .p01_demo import ROLES, SCHEMA, verify_output
from .p01_project import model, read as read_project
from .synchronized_campaign import identity, read, unique

MAX_REPORT = 16 * 1024 * 1024
MAX_SCENARIO = 256 * 1024
MAX_PROJECT = MAX_SCENARIO + 32768
ROBOT_PATHS = {"network": "hpc-results/robot_output.xml", "plant": "plant-results/robot_output.xml"}
CAPTURES = ("hpc-evidence/hpc-uart.log", "hpc-evidence/plant-hpc-uart.log",
            "hpc-evidence/renode-console.log", "hpc-evidence/plant-console.log",
            "plant-evidence/hpc/grants.jsonl", "plant-evidence/hpc/grant-host-timing.json",
            *(f"plant-evidence/hpc/{role}.uart" for role in ROLES))


def retained_path(root, relative):
    """Fixed paths under a trusted offline directory; reject linked components."""
    path = root
    for part in Path(relative).parts:
        path = path / part
        require(not path.is_symlink(), "linked retained evidence component")
    return path


def absent(path):
    return not path.exists() and not path.is_symlink()


def retained_json(path, limit, expected):
    require(identity(expected, 64), "invalid retained input digest")
    raw = read(path, limit)
    require(digest(raw) == expected, "retained input digest mismatch: " + path.name)
    value = json.loads(raw, object_pairs_hook=unique)
    require(canonical(value) + b"\n" == raw, "noncanonical retained input: " + path.name)
    return value


def retained_inputs(root, source, commit, report):
    plan = selected = None
    scenario_path = retained_path(root, "scenario.json")
    project_path = retained_path(root, "project.json")
    if report.get("scenario") == "P01_NETWORK_AND_CONFIGURED_DEMAND":
        raw_plan = retained_json(scenario_path, MAX_SCENARIO, report.get("scenario_sha256"))
        plan = model(source)["validate_scenario"](raw_plan)
        require(canonical(plan) == canonical(raw_plan), "retained scenario changed during admission")
        require(plan["schema"] != "zarc.p01-demand/1" or scenario_path.stat().st_size <= 8192,
                "short scenario exceeds bound")
    else:
        require(report.get("scenario") == "P01_NETWORK_AND_THERMAL_FIXED" and
                "scenario_sha256" not in report and absent(scenario_path), "unexpected retained scenario")
    if "project_sha256" in report:
        raw_project = retained_json(project_path, MAX_PROJECT, report["project_sha256"])
        selected = read_project(project_path, source, commit)
        require(canonical(selected) == canonical(raw_project) and
                canonical(selected["scenario"]) == canonical(plan) and
                selected["name"] == report.get("project_name"), "retained project/scenario binding mismatch")
    else:
        require("project_name" not in report and absent(project_path), "unexpected retained project")
    return len(plan["demands"]) if plan is not None else 7


def check_artifacts(native, observations):
    require(type(observations) is dict, "missing recorded observations")
    captures = observations.get("captures")
    robot = observations.get("robot")
    require(type(captures) is dict and set(captures) == set(CAPTURES) and
            all(identity(v, 64) for v in captures.values()), "invalid retained capture inventory")
    require(type(robot) is dict and set(robot) == set(ROBOT_PATHS) and
            all(identity(v, 64) for v in robot.values()), "invalid retained Robot inventory")
    for relative, expected in captures.items():
        require(hash_file(retained_path(native, relative)) == expected, "retained capture digest mismatch")
    for case, relative in ROBOT_PATHS.items():
        require(digest(read(retained_path(native, relative), MAX_REPORT)) == robot[case],
                "retained Robot digest mismatch")


def verify_retained(root, source, expected_commit, expected_digest):
    """Re-derive the selected projection from retained raw evidence.

    No native execution, original external oracle execution, source
    authentication, tool/image revalidation or physical qualification.
    The selected checkout and offline directory must be trusted, not
    concurrently modified; the repeated digest checks are not a filesystem
    transaction.
    """
    require(identity(expected_commit, 40) and identity(expected_digest, 64),
            "independent campaign and source identity required")
    root, source = Path(root), Path(source)
    require(root.is_dir() and not root.is_symlink(), "invalid retained campaign directory")
    root, source = root.resolve(), source.resolve()
    check_source(source, expected_commit)
    campaign_path = retained_path(root, "campaign.json")
    report = retained_json(campaign_path, MAX_REPORT, expected_digest)
    require(type(report) is dict and report.get("schema") == SCHEMA and
            report.get("source_commit") == expected_commit and identity(report.get("run_id"), 32) and
            report.get("state") == "COMPLETED" and report.get("native_execution") == "PASS_SCOPED" and
            report.get("network_cleanup") == "LOOPBACK_ONLY" and report.get("acceptance") == "NOT RUN" and
            report.get("physical_timing") == "NOT ASSERTED" and report.get("source_authentication") == "NOT VERIFIED",
            "invalid retained campaign identity or terminal state")
    expected_steps = retained_inputs(root, source, expected_commit, report)
    observations = report.get("observations")
    require(type(observations) is dict and type(observations.get("frame_count")) is int and
            observations["frame_count"] == expected_steps, "retained grant count mismatch")
    native = retained_path(root, "native")
    require(native.is_dir(), "missing retained native evidence")
    check_artifacts(native, observations)
    actual = verify_output(native, expected_steps)
    require(canonical(actual) == canonical(observations), "retained native projection mismatch")
    check_artifacts(native, observations)
    require(retained_inputs(root, source, expected_commit, report) == expected_steps,
            "retained campaign inputs changed")
    require(digest(read(campaign_path, MAX_REPORT)) == expected_digest, "retained campaign changed")
    check_source(source, expected_commit)
    return {"schema": "zarc.p01-retained-campaign-review/1", "source_commit": expected_commit,
            "campaign_sha256": expected_digest, "run_id": report["run_id"],
            "observed_grants": expected_steps, "reported_native_execution": "PASS_SCOPED",
            "retained_projection": "MATCH_SCOPED", "raw_capture_inventory": "MATCH_SCOPED",
            "original_oracle_execution": "NOT RUN", "tool_image_revalidation": "NOT RUN",
            "source_authentication": "NOT VERIFIED", "physical_timing": "NOT ASSERTED",
            "acceptance": "NOT RUN"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", required=True, type=Path)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args(argv)
    try:
        result = verify_retained(args.campaign, args.source, args.commit, args.sha256)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    except (OSError, ValueError, TypeError, KeyError, RecursionError, RuntimeError,
            subprocess.SubprocessError, ParseError) as error:
        print("Retained P01 review refused: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
