"""Human-readable engineering report and machine-readable execution record."""

from __future__ import annotations

import platform
import sys
from pathlib import Path

from .serialization import sha256_file, write_json, write_text

_LIMITATIONS = [
    "Synthetic fixture only; it is not a real supplier export or recipient handoff.",
    "The toolchain run is host-based (SYNTHETIC_HOST); no physical, SIL or HIL evidence exists.",
    "No independent reviewer or recipient decision is recorded.",
    "The active requirements acceptance state remains NOT RUN.",
    "Architecture approval is outstanding; this prototype is feasibility preparation.",
]


def build_execution_record(
    results: dict,
    package_manifest: dict,
    package_verification: dict,
    out_dir: Path,
    executed_utc: str,
) -> dict:
    manifest_path = out_dir / "package" / "manifest.json"
    return {
        "schema": "zarc.h0-execution-record/1.0.0",
        "executed_utc": executed_utc,
        "host": platform.platform(),
        "python": sys.version.split()[0],
        # Both fields are always present on the inspection record. A defaulted
        # fallback here would report an unmonitored run as offline with zero
        # attempts, which is the claim the record exists to avoid.
        "offline": results["h0_01"]["offline"],
        "network_attempts": results.get("network_attempts", results["h0_01"]["network_attempts"]),
        "evidence_class": "SYNTHETIC_HOST",
        "acceptance_state": "NOT RUN",
        "verdict": results["verdict"],
        "cases": {
            "H0-01": results["h0_01"],
            "H0-02": results["h0_02"],
            "H0-03": results["h0_03"],
            "H0-04": results["h0_04"],
        },
        "traceability": {
            "closure": results["traceability"].get("closure"),
            "counts": results["traceability"].get("counts"),
            "acceptance_state": results["traceability"].get("acceptance_state"),
        },
        "package": {
            "package_id": package_manifest.get("package_id"),
            "manifest_sha256": sha256_file(manifest_path),
            "verification": package_verification,
        },
        "limitations": list(_LIMITATIONS),
    }


def write_engineering_report(path: Path, record: dict) -> None:
    h0_01 = record["cases"]["H0-01"]
    h0_02 = record["cases"]["H0-02"]
    h0_03 = record["cases"]["H0-03"]
    h0_04 = record["cases"]["H0-04"]
    package = record["package"]
    verification = package["verification"]
    lines = [
        "# ZARC H0 engineering prototype - execution report",
        "",
        f"Overall prototype result: **{record['verdict']}**",
        "",
        "> This is a synthetic local input check. It is not system acceptance, an independent",
        "> handoff, or physical evidence. The active requirements acceptance state remains NOT RUN.",
        "",
        "## Environment",
        "",
        f"- Executed (UTC): `{record['executed_utc']}`",
        f"- Host: `{record['host']}`",
        f"- Python: `{record['python']}`",
        f"- Network: blocked; observed attempts: {record['network_attempts']}",
        "- Evidence class: `SYNTHETIC_HOST`",
        "",
        "## H0-01 - read-only offline inspection",
        "",
        "| Check | Result |",
        "| --- | --- |",
        f"| Verdict | {h0_01.get('verdict')} |",
        f"| Independent oracle match | {h0_01.get('oracle_match')} |",
        f"| Source bytes unchanged | {h0_01.get('source_unchanged')} |",
        f"| Files inspected | {h0_01.get('file_count')} |",
        f"| Network attempts | {h0_01.get('network_attempts')} |",
        f"| Workspace filesystem read-only | {h0_01.get('workspace_read_only')} |",
        "",
        "## H0-02 - refusal and reporting behaviour",
        "",
        "| Stimulus | Expected | Actual | Matched |",
        "| --- | --- | --- | --- |",
    ]
    for item in h0_02.get("results", []):
        actual = ", ".join(item.get("error_codes", []) + item.get("warning_codes", [])) or "-"
        lines.append(
            f"| {item['stimulus_id']} | {item['expected']['verdict']} | {actual} | {item['matched']} |"
        )
    lines.extend(
        [
            "",
            "## H0-03 - controlled change impact",
            "",
            f"- Change: `{h0_03.get('change_id')}` ({h0_03.get('from_revision')} -> {h0_03.get('to_revision')})",
            f"- Declaration matches observed change: {h0_03.get('declaration_matches')}",
            f"- Oracle match: {h0_03.get('oracle_match')}",
            f"- Affected requirements: {', '.join(h0_03.get('affected_requirements', [])) or '-'}",
            f"- Unaffected requirements: {', '.join(h0_03.get('unaffected_requirements', [])) or '-'}",
            f"- Unresolved requirements: {', '.join(h0_03.get('unresolved_requirements', [])) or '-'}",
            f"- Invalidated evidence: {', '.join(h0_03.get('invalidated_evidence', [])) or '-'}",
            f"- Preserved evidence identity: {', '.join(h0_03.get('preserved_evidence', [])) or '-'}",
            f"- Held evidence: {', '.join(h0_03.get('held_evidence', [])) or '-'}",
            f"- Acceptance gate: {h0_03.get('acceptance_gate')}",
            "",
            "Source verdicts are unchanged. The prototype records no recipient acceptance decision.",
            "",
            "## H0-04 - disclosure control",
            "",
            "| Check | Result |",
            "| --- | --- |",
        ]
    )
    for check in h0_04.get("checks", []):
        lines.append(f"| {check['check']} | {check['status']} |")
    lines.extend(
        [
            "",
            "## Traceability and closure",
            "",
            f"- Closure state: **{record['traceability'].get('closure')}**",
            f"- Acceptance state: **{record['traceability'].get('acceptance_state')}**",
            f"- Requirements: {record['traceability'].get('counts', {}).get('requirements')}",
            f"- Traceable: {record['traceability'].get('counts', {}).get('traceable')}",
            f"- Unresolved: {record['traceability'].get('counts', {}).get('unresolved')}",
            "",
            "## Exchange package",
            "",
            f"- Package: `{package.get('package_id')}`",
            f"- Manifest SHA-256: `{package.get('manifest_sha256')}`",
            f"- Verification verdict: **{verification.get('verdict')}**",
            f"- Integrity: {verification.get('integrity')}",
            f"- Claims: {verification.get('claims')}",
            f"- Conformance level: {verification.get('conformance_level')} (no product verdict)",
            f"- Artifacts verified: {verification.get('artifact_count')}",
            "",
            "## Limitations",
            "",
        ]
    )
    for limitation in record["limitations"]:
        lines.append(f"- {limitation}")
    lines.append("")
    write_text(path, "\n".join(lines))


def write_records(out_dir: Path, record: dict) -> None:
    write_json(out_dir / "execution-record.json", record)
    write_engineering_report(out_dir / "report.md", record)
