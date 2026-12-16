"""Structural correspondence checks for the H0 evidence manifest."""
# SPDX-License-Identifier: Apache-2.0


def check_correspondence(manifest, schema_records, declaration):
    """Check schema identities and evidence references; not source authenticity."""
    findings = []

    def fail(code, message):
        findings.append({"code": code, "message": message, "severity": "FAIL"})

    registered = {}
    for entry in manifest["schema_registry"]:
        sid = entry["schema_id"]
        if sid in registered:
            fail("SCHEMA_ID_DUPLICATE", "duplicate registry schema identity")
        registered[sid] = entry["sha256"]
    observed = {}
    for sid, digest in schema_records:
        if type(sid) is not str or not sid:
            fail("SCHEMA_ID_INVALID", "schema artifact has no declared identity")
            continue
        if sid in observed:
            fail("SCHEMA_ARTIFACT_DUPLICATE", "duplicate schema artifact identity")
        observed[sid] = digest
    if registered != observed:
        fail("SCHEMA_CORRESPONDENCE", "schema identities and exact byte digests differ from registry")

    artifacts = {row["artifact_id"] for row in manifest["artifacts"]}
    evidence_ids = set()
    for row in manifest["evidence"]:
        eid = row["evidence_id"]
        if eid in evidence_ids:
            fail("EVIDENCE_ID_DUPLICATE", "duplicate evidence identity")
        evidence_ids.add(eid)
        if row["artifact_id"] not in artifacts:
            fail("EVIDENCE_SOURCE_UNRESOLVED", "evidence has no declared source")

    conformance = manifest["conformance"]
    path = conformance["declaration_artifact"]
    matches = [row for row in manifest["artifacts"]
               if row["path"] == path and row["role"] == "conformance"]
    if len(matches) != 1:
        fail("DECLARATION_ARTIFACT_UNRESOLVED", "conformance artifact is not uniquely declared")
    if type(declaration) is not dict:
        fail("DECLARATION_UNAVAILABLE", "conformance document unavailable or invalid")
    else:
        if (declaration.get("configuration_id") != manifest["configuration_id"]
                or declaration.get("requirement_set") != manifest["requirement_set"]
                or any(declaration.get(field) != conformance.get(field)
                       for field in ("declaration_id", "level"))
                or any(declaration.get(field, []) != conformance.get(field, [])
                       for field in ("evidence_ids", "verdicts"))):
            fail("DECLARATION_CORRESPONDENCE", "conformance document differs from manifest scope")
    return findings
