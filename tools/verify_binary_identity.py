"""Binary identity verification across build, virtual, and physical deployments."""
# SPDX-License-Identifier: MIT
import argparse
import hashlib
import json
import re
from pathlib import Path


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_identity(build_hash, virtual_hash, physical_hash):
    if build_hash != virtual_hash:
        return False, "Build and virtual deployment hashes differ"
    if build_hash != physical_hash:
        return False, "Build and physical deployment hashes differ"
    return True, "All three deployment paths use identical artifacts"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True,
                        help="Binary manifest JSON with artifact records")
    parser.add_argument("--out", type=Path, required=True,
                        help="Output verification report JSON")
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    results = []
    all_pass = bool(manifest.get("artifacts"))

    seen = set()
    if not re.fullmatch(r"[0-9a-f]{40}", str(manifest.get("source_commit", ""))):
        all_pass = False
    for artifact in manifest.get("artifacts", []):
        artifact_id = artifact["id"]
        if not isinstance(artifact_id, str) or not artifact_id.strip() or artifact_id in seen:
            all_pass = False
        seen.add(artifact_id)
        build_path = Path(artifact["build_path"]) if artifact.get("build_path") else None
        virtual_path = Path(artifact["virtual_path"]) if artifact.get("virtual_path") else None
        physical_path = Path(artifact["physical_path"]) if artifact.get("physical_path") else None

        record = {"id": artifact_id, "status": "PENDING", "message": ""}

        if not build_path or not build_path.is_file():
            record["status"] = "MISSING"
            record["message"] = "Build artifact not found"
            all_pass = False
        elif not virtual_path or not virtual_path.is_file():
            record["status"] = "MISSING"
            record["message"] = "Virtual deployment artifact not found"
            all_pass = False
        elif not physical_path or not physical_path.is_file():
            record["status"] = "MISSING"
            record["message"] = "Physical deployment artifact not found"
            all_pass = False
        else:
            build_hash = sha256_file(build_path)
            virtual_hash = sha256_file(virtual_path)
            physical_hash = sha256_file(physical_path)

            record["build_sha256"] = build_hash
            record["virtual_sha256"] = virtual_hash
            record["physical_sha256"] = physical_hash

            passed, message = verify_identity(build_hash, virtual_hash, physical_hash)
            if artifact.get('sha256') != build_hash or artifact.get('size_bytes') != build_path.stat().st_size or not build_path.stat().st_size:
                passed, message = False, 'Build bytes do not match recorded nonempty identity'
            record["status"] = "PASS" if passed else "FAIL"
            record["message"] = message
            if not passed:
                all_pass = False

        results.append(record)

    report = {
        "schema": "zarc.vhl-binary-identity-verification/1",
        "manifest": str(args.manifest),
        "artifacts_checked": len(results),
        "all_pass": all_pass,
        "results": results,
        "acceptance": "NOT RUN"
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Binary identity verification: {len(results)} artifacts, all_pass={all_pass}")
    return 0 if all_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
