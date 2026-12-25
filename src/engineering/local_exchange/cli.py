"""Command-line interface for the ZARC H0 prototype."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .serialization import write_json
from .cases import load_case, make_read_only_copy, run_negative_stimuli
from .change_impact import assess_impact
from .input_inspection import inspect_workspace
from .model import load_workspace
from .offline import network_blocked
from .package import generate_package
from .permissions import build_view, check_permission_case
from .report import build_execution_record, write_records
from .trace import build_trace
from .validate import validate_workspace
from .verify_package import verify_package
from engineering.output_policy import checkout_root

ROOT = checkout_root(__file__)
FIXTURES = ROOT / "tests" / "fixtures" / "local-engineering"
DEFAULT_WORKSPACE = FIXTURES / "supplier-workspace"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _emit(value: dict, path: str | None = None) -> None:
    if path:
        write_json(Path(path), value)
    print(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False))


def _case_workspace(case_path: Path, case: dict) -> Path:
    return (Path(case_path).resolve().parent / case["workspace"]).resolve()


def _prepare(workspace_root: Path, fixture_dir: Path) -> dict:
    case_dir = fixture_dir / "cases"
    case_02 = load_case(case_dir / "H0-02.json")
    case_03 = load_case(case_dir / "H0-03.json")
    case_04 = load_case(case_dir / "H0-04.json")
    expected = fixture_dir / "expected" / "inventory.json"

    h0_01 = inspect_workspace(workspace_root, expected_inventory=expected, offline=True)
    workspace = load_workspace(workspace_root)
    validation = validate_workspace(workspace)
    traceability = build_trace(workspace)
    h0_03 = assess_impact(workspace, case_03)
    views = {}
    audits = {}
    for role in ("internal-review", "supplier-export"):
        view, audit = build_view(workspace, role)
        views[role] = view
        audits[role] = audit
    return {
        "workspace": workspace,
        "validation": validation,
        "h0_01": h0_01,
        "h0_02_case": case_02,
        "h0_03": h0_03,
        "h0_04_case": case_04,
        "traceability": traceability,
        "views": views,
        "audits": audits,
    }


def cmd_validate(args) -> int:
    workspace = load_workspace(Path(args.workspace))
    result = validate_workspace(workspace)
    _emit(result.to_dict(), args.json_out)
    return 0 if result.verdict == "PASS" else 1


def cmd_inspect(args) -> int:
    expected = Path(args.expected) if args.expected else FIXTURES / "expected" / "inventory.json"
    result = inspect_workspace(Path(args.workspace), expected_inventory=expected, offline=not args.allow_network)
    _emit(result, args.json_out)
    return 0 if result["verdict"] == "PASS" else 1


def cmd_trace(args) -> int:
    workspace = load_workspace(Path(args.workspace))
    validation = validate_workspace(workspace)
    result = build_trace(workspace)
    result["validation"] = validation.to_dict()
    _emit(result, args.json_out)
    if validation.verdict != "PASS":
        return 1
    if args.strict and result["closure"] != "STRUCTURALLY_COMPLETE":
        return 1
    return 0


def cmd_impact(args) -> int:
    case_path = Path(args.case)
    case = load_case(case_path)
    workspace_root = Path(args.workspace) if args.workspace else _case_workspace(case_path, case)
    workspace = load_workspace(workspace_root)
    validation = validate_workspace(workspace)
    if validation.verdict != "PASS":
        result = {"verdict": "FAIL", "validation": validation.to_dict()}
    else:
        result = assess_impact(workspace, case)
        result["validation"] = validation.to_dict()
    _emit(result, args.json_out)
    return 0 if result["verdict"] == "PASS" else 1


def cmd_view(args) -> int:
    workspace = load_workspace(Path(args.workspace))
    roles = args.role or ["supplier-export"]
    out_dir = Path(args.out_dir)
    summary = {"workspace_id": workspace.workspace_id, "views": []}
    for role in roles:
        view, audit = build_view(workspace, role)
        write_json(out_dir / f"view-{role}.json", view)
        write_json(out_dir / f"audit-{role}.json", audit)
        summary["views"].append(
            {
                "role": role,
                "view_id": view["view_id"],
                "fact_count": len(view["facts"]),
                "denied_count": view["denied_count"],
                "audit": str((out_dir / f"audit-{role}.json").resolve()),
            }
        )
    _emit(summary, args.json_out)
    return 0


def cmd_mutate(args) -> int:
    case_path = Path(args.case)
    case = load_case(case_path)
    workspace_root = Path(args.workspace) if args.workspace else _case_workspace(case_path, case)
    result = run_negative_stimuli(workspace_root, case, Path(args.out_dir))
    _emit(result, args.json_out)
    return 0 if result["verdict"] == "PASS" else 1


def cmd_package(args) -> int:
    workspace_root = Path(args.workspace)
    prepared = _prepare(workspace_root, Path(args.fixtures))
    if prepared["validation"].verdict != "PASS":
        _emit({"verdict": "FAIL", "validation": prepared["validation"].to_dict()})
        return 1
    manifest = generate_package(
        prepared["workspace"],
        prepared["h0_01"],
        prepared["validation"].to_dict(),
        prepared["traceability"],
        prepared["h0_03"],
        prepared["views"],
        prepared["audits"],
        Path(args.out),
        args.created or _now(),
    )
    verification = verify_package(Path(args.out))
    _emit(
        {
            "verdict": verification["verdict"],
            "package_id": manifest["package_id"],
            "artifact_count": len(manifest["artifacts"]),
            "integrity": verification["integrity"],
            "claims": verification["claims"],
            "findings": verification["findings"],
            "output": str(Path(args.out).resolve()),
        },
        args.json_out,
    )
    return 0 if verification["verdict"] == "PASS" else 1



def cmd_verify_package(args) -> int:
    result = verify_package(Path(args.package))
    _emit(result, args.json_out)
    return 0 if result["verdict"] == "PASS" else 1


def cmd_archive_package(args) -> int:
    from .archive_retrieval import archive_package
    from .serialization import sha256_bytes

    raw = archive_package(Path(args.package),
                          expected_manifest_sha256=args.manifest_sha256)
    with Path(args.out).open("xb") as stream:
        stream.write(raw)
    _emit({"archive_sha256": sha256_bytes(raw), "manifest_sha256": args.manifest_sha256,
           "bytes": len(raw), "acceptance": "NOT RUN"})
    return 0


def cmd_verify_archive(args) -> int:
    from .archive_retrieval import MAX_ARCHIVE_BYTES, verify_archive

    with Path(args.archive).open("rb") as stream:
        raw = stream.read(MAX_ARCHIVE_BYTES + 1)
    result = verify_archive(raw, expected_archive_sha256=args.archive_sha256,
                            expected_manifest_sha256=args.manifest_sha256)
    _emit(result, args.json_out)
    return 0 if result["interpretation"] == "PASS" else 1


def cmd_demo(args) -> int:
    workspace_root = Path(args.workspace)
    fixture_dir = Path(args.fixtures)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    created = args.created or _now()

    with network_blocked() as network:
        readonly_root = make_read_only_copy(workspace_root, out_dir / "workspace-readonly")
        prepared = _prepare(readonly_root, fixture_dir)
        if prepared["validation"].verdict != "PASS" or prepared["h0_01"]["verdict"] != "PASS":
            _emit(
                {
                    "verdict": "FAIL",
                    "validation": prepared["validation"].to_dict(),
                    "inspection": prepared["h0_01"],
                }
            )
            return 1
        h0_02 = run_negative_stimuli(
            workspace_root,
            prepared["h0_02_case"],
            out_dir / "mutations",
        )
        h0_04 = check_permission_case(
            prepared["views"]["internal-review"],
            prepared["views"]["supplier-export"],
            prepared["audits"]["supplier-export"],
            prepared["h0_04_case"],
        )
        manifest = generate_package(
            prepared["workspace"],
            prepared["h0_01"],
            prepared["validation"].to_dict(),
            prepared["traceability"],
            prepared["h0_03"],
            prepared["views"],
            prepared["audits"],
            out_dir / "package",
            created,
        )
        verification = verify_package(out_dir / "package")
        # Direct key access: an inspection that counted nothing must not be
        # summed as a zero attempt, and _prepare inspects with the guard on.
        network_attempts = prepared["h0_01"]["network_attempts"] + network["network_attempts"]

    results = {
        "h0_01": prepared["h0_01"],
        "h0_02": h0_02,
        "h0_03": prepared["h0_03"],
        "h0_04": h0_04,
        "traceability": prepared["traceability"],
        "verdict": "PASS",
    }
    checks = [
        prepared["h0_01"]["verdict"] == "PASS",
        prepared["h0_01"]["source_unchanged"],
        prepared["h0_01"].get("oracle_match") is True,
        network_attempts == 0,
        h0_02["verdict"] == "PASS",
        prepared["h0_03"]["verdict"] == "PASS",
        h0_04["verdict"] == "PASS",
        verification["verdict"] == "PASS",
    ]
    if not all(checks):
        results["verdict"] = "FAIL"
    results["network_attempts"] = network_attempts

    record = build_execution_record(results, manifest, verification, out_dir, created)
    write_records(out_dir, record)
    print(f"H0-01 {prepared['h0_01']['verdict']} (oracle match: {prepared['h0_01'].get('oracle_match')})")
    print(f"H0-02 {h0_02['verdict']} ({h0_02['passed']}/{h0_02['total']} stimuli)")
    print(f"H0-03 {prepared['h0_03']['verdict']} (oracle match: {prepared['h0_03'].get('oracle_match')})")
    print(f"H0-04 {h0_04['verdict']}")
    print(f"Traceability closure: {prepared['traceability']['closure']} (acceptance NOT RUN)")
    print(f"Package {manifest['package_id']} verification: {verification['verdict']}")
    print(f"Overall: {results['verdict']}")
    print(f"Report: {(out_dir / 'report.md').resolve()}")
    return 0 if results["verdict"] == "PASS" else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m engineering.local_exchange", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    validate = sub.add_parser("validate", help="validate a workspace against pinned schemas and semantics")
    validate.add_argument("--workspace", default=str(DEFAULT_WORKSPACE))
    validate.add_argument("--json-out")
    validate.set_defaults(func=cmd_validate)

    inspect = sub.add_parser("inspect", help="read-only offline inspection against an oracle")
    inspect.add_argument("--workspace", default=str(DEFAULT_WORKSPACE))
    inspect.add_argument("--expected")
    inspect.add_argument("--allow-network", action="store_true")
    inspect.add_argument("--json-out")
    inspect.set_defaults(func=cmd_inspect)

    trace = sub.add_parser("trace", help="build requirement-to-evidence traceability")
    trace.add_argument("--workspace", default=str(DEFAULT_WORKSPACE))
    trace.add_argument("--strict", action="store_true")
    trace.add_argument("--json-out")
    trace.set_defaults(func=cmd_trace)

    impact = sub.add_parser("impact", help="assess a controlled change against the oracle")
    impact.add_argument("--case", required=True)
    impact.add_argument("--workspace")
    impact.add_argument("--json-out")
    impact.set_defaults(func=cmd_impact)

    view = sub.add_parser("view", help="produce filtered disclosure views and audits")
    view.add_argument("--workspace", default=str(DEFAULT_WORKSPACE))
    view.add_argument("--role", action="append")
    view.add_argument("--out-dir", default=str(ROOT / "build" / "h0" / "views"))
    view.add_argument("--json-out")
    view.set_defaults(func=cmd_view)

    mutate = sub.add_parser("mutate", help="run the H0-02 negative stimuli")
    mutate.add_argument("--case", default=str(FIXTURES / "cases" / "H0-02.json"))
    mutate.add_argument("--workspace")
    mutate.add_argument("--out-dir", default=str(ROOT / "build" / "h0" / "mutations"))
    mutate.add_argument("--json-out")
    mutate.set_defaults(func=cmd_mutate)

    package = sub.add_parser("package", help="generate a portable exchange package")
    package.add_argument("--workspace", default=str(DEFAULT_WORKSPACE))
    package.add_argument("--fixtures", default=str(FIXTURES))
    package.add_argument("--out", default=str(ROOT / "build" / "h0" / "package"))
    package.add_argument("--created")
    package.add_argument("--json-out")
    package.set_defaults(func=cmd_package)

    verify = sub.add_parser("verify-package", help="verify a package offline")
    verify.add_argument("--package", required=True)
    verify.add_argument("--json-out")
    verify.set_defaults(func=cmd_verify_package)

    archive = sub.add_parser("archive-package", help="archive a verified local synthetic H0 package")
    archive.add_argument("--package", required=True)
    archive.add_argument("--manifest-sha256", required=True)
    archive.add_argument("--out", required=True)
    archive.set_defaults(func=cmd_archive_package)

    retrieval = sub.add_parser("verify-archive", help="verify archived H0 bytes and interpretation offline")
    retrieval.add_argument("--archive", required=True)
    retrieval.add_argument("--archive-sha256", required=True)
    retrieval.add_argument("--manifest-sha256", required=True)
    retrieval.add_argument("--json-out")
    retrieval.set_defaults(func=cmd_verify_archive)

    demo = sub.add_parser("demo", help="execute H0-01..H0-04 end to end and write evidence")
    demo.add_argument("--workspace", default=str(DEFAULT_WORKSPACE))
    demo.add_argument("--fixtures", default=str(FIXTURES))
    demo.add_argument("--out", default=str(ROOT / "build" / "h0"))
    demo.add_argument("--created")
    demo.set_defaults(func=cmd_demo)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
