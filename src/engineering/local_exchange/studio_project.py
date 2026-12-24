"""Revision-bound local Engineering Studio project and native lab orchestration."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import hashlib
from html import escape
import json
from pathlib import Path
import re
import subprocess
import sys

# The native lab module lives under `simulation/`, which the wheel does not ship
# (pyproject.toml packages only `engineering*` and `website*`). It is therefore
# imported inside the functions that need it, exactly as `simulation.native_ecu`,
# `simulation.native_ecu_renode` and `simulation.qemu_provider` already do, so
# that importing this module from an installed distribution cannot raise
# ModuleNotFoundError. Running a command that reaches the lab still needs the
# checkout that README.md names.

from .serialization import canonical_bytes

SCHEMA = "zarc.local-studio-project/1"
ROOT = Path(__file__).resolve().parents[3]
SHA = re.compile(r"[0-9a-f]{40}")
HASH = re.compile(r"[0-9a-f]{64}")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def seal(value):
    return {"record": value, "record_sha256": hashlib.sha256(canonical_bytes(value)).hexdigest()}


def read(path):
    path = Path(path)
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 2_000_000,
            "Missing or oversized local JSON")
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, "Duplicate JSON key")
            result[key] = value
        return result
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def project(value):
    from simulation.renode.lab import CASES
    require(type(value) is dict and set(value) == {"schema", "name", "source_commit", "cases", "timeout"},
            "Invalid project fields")
    require(value["schema"] == SCHEMA, "Unsupported project schema")
    require(type(value["name"]) is str and 0 < len(value["name"]) <= 80 and value["name"].isprintable(),
            "Invalid project name")
    require(type(value["source_commit"]) is str and SHA.fullmatch(value["source_commit"]),
            "Expected full commit identity")
    cases = value["cases"]
    require(type(cases) is list and 0 < len(cases) <= len(CASES), "Invalid case selection")
    require(all(type(case) is str and case in CASES for case in cases), "Unsupported native case")
    require(len(set(cases)) == len(cases), "Duplicate native case")
    require(type(value["timeout"]) is int and 1 <= value["timeout"] <= 3600, "Invalid command timeout")
    return json.loads(canonical_bytes(value))


def git_head(root):
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()


def plan(value):
    from simulation.renode.lab import case_plan
    p = project(value)
    rows = []
    for case in p["cases"]:
        _, suite, _, images, _ = case_plan(case)
        rows.append({"case": case, "suite": suite, "images": images})
    return seal({"project": p, "cases": rows, "native_execution": "NOT RUN",
                 "acceptance": "NOT RUN", "conformance": "C0"})


def verify_native(value, output, source_root):
    """Check declared native reports and retained test XML against the pinned source.
    This checks local consistency, not authenticity or independent conformance.
    """
    from simulation.renode.lab import case_plan, digest, robot_case_names, robot_result
    p = project(value)
    output, source_root = Path(output), Path(source_root)
    require(git_head(source_root) == p["source_commit"], "Source revision mismatch")
    summary = read(output / "summary.json")
    require(type(summary) is dict and summary.get("source_commit") == p["source_commit"]
            and summary.get("scope") == "SIL development only"
            and summary.get("acceptance") == "NOT RUN"
            and summary.get("selected_cases") == p["cases"], "Native summary identity mismatch")
    results = summary.get("results")
    require(type(results) is list and len(results) == len(p["cases"]), "Incomplete native results")
    rows = []
    for case, item in zip(p["cases"], results):
        require(type(item) is dict and item.get("case") == case
                and item.get("source_commit") == p["source_commit"]
                and item.get("acceptance") == "NOT RUN", "Native case identity mismatch")
        folder = output / case
        require(not folder.is_symlink(), "Invalid evidence directory")
        case_record = read(folder / "result.json")
        require(case_record == item, "Native case record mismatch")
        status = item.get("status")
        require(status in ("PASS", "FAIL"), "Unsupported native result")
        row = {"case": case, "status": status, "result_sha256": digest(folder / "result.json")}
        if status == "PASS":
            _, suite, _, images, _ = case_plan(case)
            checkout = folder / "checkout"
            require(not checkout.is_symlink() and git_head(checkout) == p["source_commit"],
                    "Native checkout revision mismatch")
            require(item.get("suite_sha256") == digest(source_root / suite)
                    == digest(checkout / suite), "Suite digest mismatch")
            xml = checkout / "robot_output.xml"
            names = robot_case_names(source_root / suite)
            count = robot_result(xml, names)
            require(item.get("declared_tests") == names and type(item.get("tests")) is int
                    and item["tests"] == count and item.get("robot_sha256") == digest(xml),
                    "Native test inventory or digest mismatch")
            elf = item.get("elf_sha256")
            require(type(elf) is dict and set(elf) == set(images), "Native image inventory mismatch")
            require(all(elf[name] == digest(checkout / name) for name in images),
                    "Native image digest mismatch")
            row.update(tests=count, robot_sha256=item["robot_sha256"])
        rows.append(row)
    status = "PASS" if all(row["status"] == "PASS" for row in rows) else "FAIL"
    require(summary.get("status") == status, "Native aggregate mismatch")
    return seal({"project": p, "cases": rows, "native_execution": status,
                 "summary_sha256": digest(output / "summary.json"),
                 "source_authentication": "NOT VERIFIED", "acceptance": "NOT RUN",
                 "conformance": "C0"})


def write_view(folder, evidence):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    record = evidence["record"]
    require(evidence == seal(record), "Evidence digest mismatch")
    def cell(value):
        return "<td>" + escape(str(value)) + "</td>"
    rows = "".join("<tr>" + "".join(cell(row.get(key, "—")) for key in ("case", "status", "tests"))
                   + "</tr>" for row in record["cases"])
    page = ("<!doctype html><html lang='en'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>ZARC Engineering Studio</title>"
            "<style>body{font:16px system-ui;max-width:70rem;margin:2rem auto;padding:1rem}"
            "td,th{padding:.6rem;border-bottom:1px solid #ccc;text-align:left}"
            "code{overflow-wrap:anywhere}</style><h1>Engineering Studio</h1><h2>"
            + escape(record["project"]["name"]) + "</h2><p>Native execution: "
            + escape(record["native_execution"]) + " · Acceptance NOT RUN · C0</p>"
            "<p>Local evidence consistency only; no source authentication or independent approval.</p>"
            "<p>Source: <code>" + escape(record["project"]["source_commit"]) + "</code></p>"
            "<table><thead><tr><th>Case</th><th>Status</th><th>Tests</th></tr></thead><tbody>"
            + rows + "</tbody></table><p>Evidence SHA-256: <code>"
            + escape(evidence["record_sha256"]) + "</code></p><p><a href='evidence.json'>"
            "Machine-readable evidence</a></p></html>")
    (folder / "evidence.json").write_bytes(canonical_bytes(evidence) + b"\n")
    (folder / "index.html").write_text(page, encoding="utf-8")


def execute(value, root, output, workspace, renode, sdk):
    p = project(value)
    root, output = Path(root).resolve(), Path(output).resolve()
    require(git_head(root) == p["source_commit"], "Project does not match checkout")
    require(not output.exists() and output != root and root not in output.parents,
            "Use a new output directory outside checkout")
    # Fixed local runner and validated case list; no shell or arbitrary command strings.
    command = [sys.executable, "-m", "simulation.renode.lab",
               "--zephyr-workspace", str(Path(workspace).resolve()),
               "--renode", str(Path(renode).resolve()), "--sdk", str(Path(sdk).resolve()),
               "--output", str(output), "--timeout", str(p["timeout"])]
    for case in p["cases"]:
        command += ["--case", case]
    completed = subprocess.run(command, cwd=root, check=False)
    evidence = verify_native(p, output, root)
    require(completed.returncode == int(evidence["record"]["native_execution"] != "PASS"),
            "Runner exit disagrees with evidence")
    write_view(output / "studio", evidence)
    return evidence


def main():
    from simulation.renode.lab import CASES
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    init = sub.add_parser("init")
    init.add_argument("file", type=Path)
    init.add_argument("--name", required=True)
    init.add_argument("--case", action="append", required=True, choices=CASES)
    init.add_argument("--timeout", type=int, default=1800)
    for action in ("plan", "run", "inspect"):
        cmd = sub.add_parser(action)
        cmd.add_argument("file", type=Path)
        if action != "plan":
            cmd.add_argument("--output", type=Path, required=True)
        if action == "run":
            for arg in ("workspace", "renode", "sdk"):
                cmd.add_argument("--" + arg, type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.action == "init":
            p = project({"schema": SCHEMA, "name": args.name, "source_commit": git_head(ROOT),
                         "cases": args.case, "timeout": args.timeout})
            with args.file.open("xb") as stream:
                stream.write(canonical_bytes(p) + b"\n")
            return 0
        p = project(read(args.file))
        if args.action == "plan":
            result = plan(p)
        elif args.action == "run":
            result = execute(p, ROOT, args.output, args.workspace, args.renode, args.sdk)
        else:
            result = verify_native(p, args.output, ROOT)
        print(canonical_bytes(result).decode("utf-8"))
        return int(result["record"]["native_execution"] == "FAIL")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(2, f"Studio refused: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
