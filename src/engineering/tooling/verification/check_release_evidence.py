"""Check release-candidate evidence bytes; never authorize a release."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
import re
from pathlib import Path, PurePosixPath

from engineering.tooling.verification.source_quality import strict_object

ROLES = (
    "scope", "requirements_approval", "architecture_approval", "risk_dispositions",
    "build_provenance", "native_configuration", "artifact_inventory", "dependency_inventory",
    "notice", "support_policy", "verification", "acceptance", "deployment_recovery",
    "safety_security", "profile_declaration", "release_decision",
)
MAX_BYTES = 128 * 1024 * 1024
# A digest match proves the bytes. It cannot prove that the artifact is the right
# evidence for the role it is declared under, so that judgement is a named, open review.
SEMANTIC_REVIEW = {
    "state": "NOT PERFORMED",
    "required": True,
    "owner": "release owner with an independent reviewer",
    "questions": [
        "Does the artifact address the evidence role it is declared under?",
        "Is it complete for the revision, profile and candidate it claims?",
        "Was it produced by the accountable activity, rather than restated or reconstructed?",
    ],
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def artifact_digest(root, name):
    require(isinstance(name, str) and name and len(name) <= 512, "invalid path")
    path = PurePosixPath(name)
    require(not path.is_absolute() and path.as_posix() == name and
            not any(part in ("..", ".") for part in path.parts) and
            not any(c in name for c in ("\\", ":", "\x00")), "invalid path")
    target = root
    for part in path.parts:
        target = target / part
        require(not target.is_symlink(), "symbolic link refused")
    require(target.is_file(), "artifact absent or not a regular file")
    require(target.stat().st_size <= MAX_BYTES, "artifact exceeds size limit")
    digest = hashlib.sha256()
    count = 0
    with target.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            count += len(chunk)
            require(count <= MAX_BYTES, "artifact exceeds size limit")
            digest.update(chunk)
    return digest.hexdigest(), count


def inspect_evidence(root, manifest, revision):
    require(isinstance(revision, str) and re.fullmatch(r"[0-9a-f]{40}", revision),
            "expected full Git revision")
    require(isinstance(manifest, dict) and set(manifest) == {"schema", "revision", "artifacts"}
            and type(manifest["schema"]) is int and manifest["schema"] == 1,
            "invalid manifest schema")
    require(manifest["revision"] == revision, "revision mismatch")
    entries = manifest["artifacts"]
    require(isinstance(entries, dict) and set(entries) <= set(ROLES), "unknown evidence role")
    root = Path(root).resolve(strict=True)
    require(root.is_dir(), "evidence root must be a directory")
    rows = []
    for role in ROLES:
        if role not in entries:
            rows.append(dict(role=role, state="MISSING", role_suitability="NOT ASSESSED"))
            continue
        entry = entries[role]
        require(isinstance(entry, dict) and set(entry) == {"path", "sha256"}, "invalid entry")
        require(isinstance(entry["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]),
                "invalid artifact digest")
        try:
            digest, size = artifact_digest(root, entry["path"])
            if digest != entry["sha256"]:
                state = "MISMATCH"
            elif not size:
                # A zero-byte artifact hashes to a recorded digest legitimately, and `and size`
                # was reporting that as a byte difference. It is still not evidence: "EMPTY" sits
                # outside the all-MATCH test below, so the inventory holds.
                state = "EMPTY"
            else:
                state = "MATCH"
            rows.append(dict(role=role, path=entry["path"], state=state, actual_sha256=digest,
                             bytes=size, role_suitability="NOT ASSESSED"))
        except (OSError, ValueError) as error:
            rows.append(dict(role=role, path=entry["path"], state="UNAVAILABLE", reason=str(error),
                             role_suitability="NOT ASSESSED"))
    inventory = "MATCH" if all(row["state"] == "MATCH" for row in rows) else "HOLD"
    return dict(revision=revision, inventory=inventory,
                release="HOLD", authority_verified=False, acceptance_verified=False,
                semantic_release_evidence_review=SEMANTIC_REVIEW,
                hold_reasons=(["INVENTORY_INCOMPLETE"] if inventory != "MATCH" else []) + [
                    "EVIDENCE_ROLE_SUITABILITY_NOT_ASSESSED", "RELEASE_AUTHORITY_NOT_VERIFIED",
                    "ACCEPTANCE_NOT_VERIFIED"],
                limitations=["Manifest revision is caller-supplied; provenance is not authenticated.",
                             ("A MATCH row establishes artifact-byte correspondence only: whether the "
                              "artifact is suitable evidence for its declared role is not established here."),
                             ("Artifact contents, completeness, approvals and independent acceptance "
                              "require the separate semantic release-evidence review and human decision.")],
                artifacts=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"), object_pairs_hook=strict_object)
    result = inspect_evidence(args.root, manifest, args.revision)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["inventory"] == "MATCH" else 1


if __name__ == "__main__":
    raise SystemExit(main())
