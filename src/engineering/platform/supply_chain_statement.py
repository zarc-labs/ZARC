"""Read-only SLSA provenance v1 subject correspondence for local files."""
import hashlib
import re
from .oci_layout import json_object, MAX_BYTES


def inspect_statement(raw, subjects, *, expected_builder, expected_build_type):
    if not isinstance(raw, bytes) or len(raw) > MAX_BYTES:
        raise ValueError("invalid statement size")
    if not isinstance(subjects, dict) or not 1 <= len(subjects) <= 128:
        raise ValueError("invalid local subject collection")
    if any(not isinstance(name, str) or not 1 <= len(name) <= 512 or
           not isinstance(data, bytes) or len(data) > MAX_BYTES for name, data in subjects.items()):
        raise ValueError("invalid local subject")
    if sum(map(len, subjects.values())) > MAX_BYTES:
        raise ValueError("subject budget exceeded")
    statement = json_object(raw)
    if statement.get("_type") != "https://in-toto.io/Statement/v1" or statement.get("predicateType") != "https://slsa.dev/provenance/v1":
        raise ValueError("unsupported statement type")
    predicate = statement.get("predicate")
    if not isinstance(predicate, dict):
        raise ValueError("missing predicate")
    definition, run = predicate.get("buildDefinition"), predicate.get("runDetails")
    if not isinstance(definition, dict) or not isinstance(run, dict) or not isinstance(run.get("builder"), dict):
        raise ValueError("missing build identity")
    if not all(isinstance(value, str) and 1 <= len(value) <= 512 for value in (expected_builder, expected_build_type)):
        raise ValueError("invalid expected build identity")
    if definition.get("buildType") != expected_build_type or run["builder"].get("id") != expected_builder:
        raise ValueError("build identity mismatch")
    items = statement.get("subject")
    if not isinstance(items, list) or len(items) != len(subjects):
        raise ValueError("subject count mismatch")
    seen = set()
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not isinstance(item.get("digest"), dict):
            raise ValueError("invalid subject structure")
        name, digest = item["name"], item["digest"].get("sha256")
        if name in seen or name not in subjects or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("unknown or duplicate subject or digest")
        if hashlib.sha256(subjects[name]).hexdigest() != digest:
            raise ValueError("subject content mismatch")
        seen.add(name)
    return {"format": "SLSA provenance v1 subject subset", "statement_sha256": hashlib.sha256(raw).hexdigest(),
            "subjects": sorted(seen), "subject_correspondence": "PASS", "declared_builder": expected_builder,
            "declared_build_type": expected_build_type, "authenticity": "NOT RUN", "slsa_level": "NOT RUN",
            "dependency_completeness": "NOT RUN", "acceptance": "NOT RUN"}
