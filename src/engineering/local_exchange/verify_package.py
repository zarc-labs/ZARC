"""Offline verification of a generated H0 exchange package."""

from __future__ import annotations

from pathlib import Path

from .serialization import load_json, sha256_file
from .json_schema import validate
from .registry import SchemaRegistry
from .package_integrity import check_correspondence


def _safe(package: Path, relative: str) -> Path | None:
    candidate = (package / relative).resolve()
    try:
        candidate.relative_to(package)
    except ValueError:
        return None
    return candidate


def verify_package(package_dir: Path) -> dict:
    package = Path(package_dir).resolve()
    findings: list[dict] = []
    missing: list[str] = []

    def fail(code: str, message: str) -> None:
        findings.append({"code": code, "message": message, "severity": "FAIL"})

    manifest_path = package / "manifest.json"
    if not manifest_path.is_file():
        return {
            "verdict": "MISSING",
            "integrity": "MISSING",
            "claims": "MISSING",
            "findings": [{"code": "MANIFEST_MISSING", "message": "manifest.json is absent", "severity": "MISSING"}],
            "artifacts": [],
        }
    try:
        manifest = load_json(manifest_path)
    except (OSError, ValueError) as exc:
        return {
            "verdict": "FAIL",
            "integrity": "FAIL",
            "claims": "FAIL",
            "findings": [{"code": "MANIFEST_INVALID", "message": str(exc), "severity": "FAIL"}],
            "artifacts": [],
        }

    schema_path = package / "schemas" / "exchange-package.schema.json"
    if not schema_path.is_file():
        return {
            "verdict": "MISSING",
            "integrity": "MISSING",
            "claims": "MISSING",
            "findings": [
                {
                    "code": "PACKAGE_SCHEMA_MISSING",
                    "message": "schemas/exchange-package.schema.json is absent",
                    "severity": "MISSING",
                }
            ],
            "artifacts": [],
        }
    try:
        trusted_schema = SchemaRegistry().resolve("zarc.exchange-package/1.0.0")
        if sha256_file(schema_path) != trusted_schema.sha256:
            fail("PACKAGE_SCHEMA_MISMATCH", "package manifest schema differs from local supported schema")
        for message in validate(manifest, trusted_schema.schema):
            fail("MANIFEST_SCHEMA_INVALID", message)
    except (OSError, ValueError, TypeError):
        fail("MANIFEST_SCHEMA_INVALID", "manifest or supported local schema could not be validated")
    if findings:
        return {"verdict": "FAIL", "integrity": "FAIL", "claims": "FAIL",
                "findings": findings, "artifacts": []}

    artifact_checks = []
    declared_paths: set[str] = set()
    artifact_ids: set[str] = set()
    for artifact in manifest.get("artifacts", []):
        relative = artifact.get("path", "")
        artifact_id = artifact.get("artifact_id", "")
        if artifact_id in artifact_ids:
            fail("ARTIFACT_ID_DUPLICATE", f"duplicate artifact id {artifact_id}")
        artifact_ids.add(artifact_id)
        if relative in declared_paths:
            fail("ARTIFACT_PATH_DUPLICATE", f"duplicate artifact path {relative}")
        declared_paths.add(relative)
        path = _safe(package, relative)
        if path is None:
            fail("ARTIFACT_PATH_ESCAPE", f"artifact path escapes package: {relative}")
            continue
        if not path.is_file():
            missing.append(relative)
            artifact_checks.append({"path": relative, "status": "MISSING"})
            continue
        digest = sha256_file(path)
        if digest != artifact.get("sha256"):
            fail("ARTIFACT_DIGEST_MISMATCH", f"{relative} digest does not match the manifest")
            artifact_checks.append({"path": relative, "status": "FAIL"})
        elif path.stat().st_size != artifact.get("bytes"):
            fail("ARTIFACT_SIZE_MISMATCH", f"{relative} size does not match the manifest")
            artifact_checks.append({"path": relative, "status": "FAIL"})
        else:
            artifact_checks.append({"path": relative, "status": "PASS"})

    for path in sorted(package.rglob("*")):
        if not path.is_file():
            continue
        relative = str(path.relative_to(package)).replace("\\", "/")
        if relative in {"manifest.json", "verification-report.json"}:
            continue
        if relative not in declared_paths:
            fail("UNDECLARED_ARTIFACT", f"file is not declared in the manifest: {relative}")

    schema_records = []
    for artifact in manifest["artifacts"]:
        if artifact["role"] != "schema":
            continue
        path = _safe(package, artifact["path"])
        if path is not None and path.is_file():
            try:
                schema_data = load_json(path)
                sid = schema_data.get("$id") if isinstance(schema_data, dict) else None
                schema_records.append((sid, sha256_file(path)))
            except (OSError, ValueError):
                fail("SCHEMA_ARTIFACT_INVALID", "declared schema could not be read")

    declaration = None
    declaration_path = _safe(package, manifest["conformance"]["declaration_artifact"])
    if declaration_path is not None and declaration_path.is_file():
        try:
            declaration = load_json(declaration_path)
        except (OSError, ValueError):
            fail("DECLARATION_INVALID", "conformance document could not be read")
    findings.extend(check_correspondence(manifest, schema_records, declaration))

    conformance = manifest.get("conformance", {})
    level = conformance.get("level")
    conformance_evidence = conformance.get("evidence_ids", [])
    if level == "C0":
        if conformance_evidence:
            fail("CONFORMANCE_C0_EVIDENCE", "C0 declaration cites evidence identifiers")
        if conformance.get("verdicts"):
            fail("CONFORMANCE_C0_VERDICT", "C0 declaration asserts a verdict")
    elif level in {"C1", "C2", "C3"}:
        evidence_ids = {item.get("evidence_id") for item in manifest.get("evidence", [])}
        unresolved = [item for item in conformance_evidence if item not in evidence_ids]
        if unresolved:
            fail("CONFORMANCE_EVIDENCE_UNRESOLVED", f"declaration cites unknown evidence {unresolved}")
        if level in {"C2", "C3"}:
            for item in manifest.get("evidence", []):
                if item.get("evidence_id") in conformance_evidence and item.get("evidence_class") not in {
                    "INDEPENDENT",
                    "PHYSICAL",
                }:
                    fail(
                        "EVIDENCE_CLASS_UNSUPPORTED",
                        f"{level} cannot be supported by {item.get('evidence_class')} evidence",
                    )
    else:
        fail("CONFORMANCE_LEVEL_INVALID", f"unknown conformance level {level!r}")

    decisions = manifest.get("decisions", [])
    for decision in decisions:
        if decision.get("state") == "ACCEPTED" and level == "C0":
            fail("ACCEPTANCE_WITHOUT_EVIDENCE", "C0 package records an acceptance decision")

    claimed = [item for item in manifest.get("evidence", []) if item.get("claimed")]
    claim_issues = []
    for item in claimed:
        if item.get("result_state") != "PASS":
            claim_issues.append(item.get("evidence_id"))
        if item.get("artifact_id") not in artifact_ids:
            fail("CLAIM_ARTIFACT_UNRESOLVED", f"{item.get('evidence_id')} claims an unknown artifact")
    if claim_issues:
        findings.append(
            {
                "code": "CLAIM_INCONCLUSIVE",
                "message": f"claimed evidence is not PASS: {sorted(claim_issues)}",
                "severity": "INCONCLUSIVE",
            }
        )

    if manifest.get("exit", {}).get("source_modified"):
        fail("SOURCE_MODIFIED", "the package claims the source was modified")

    if missing:
        verdict = "MISSING"
        integrity = "MISSING"
    elif any(item["severity"] == "FAIL" for item in findings):
        verdict = "FAIL"
        integrity = "FAIL"
    elif claim_issues:
        verdict = "INCONCLUSIVE"
        integrity = "PASS"
    else:
        verdict = "PASS"
        integrity = "PASS"
    claims = verdict if verdict in ("FAIL", "MISSING") else ("INCONCLUSIVE" if claim_issues else "PASS")
    return {
        "verdict": verdict,
        "integrity": integrity,
        "claims": claims,
        "package_id": manifest.get("package_id"),
        "configuration_id": manifest.get("configuration_id"),
        "conformance_level": level,
        "artifact_count": len(manifest.get("artifacts", [])),
        "missing_artifacts": missing,
        "findings": findings,
        "artifacts": artifact_checks,
    }
