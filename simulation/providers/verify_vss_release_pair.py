# SPDX-License-Identifier: Apache-2.0
"""Capture selected VSS release-pair compatibility from official release assets.

The release metadata and bytes are retrieved by the CI workflow over HTTPS.
Computed hashes establish the captured bytes, not independent trust anchors.
No profile approval, physical interoperability or product acceptance is inferred.
"""
import argparse
import hashlib
import json
from pathlib import Path

from engineering.simulation.vss_release_pair import assess_release_pair


REPOSITORY = "https://github.com/COVESA/vehicle_signal_specification"
RELEASES = {
    "4.2": ("vss_rel_4.2.json", "6024c4b29065b37c074649a1a65396b9d4de9b55"),
    "5.0": ("vss.json", "f23ba53be78a8bf2b8df2496bbfccb2860913892"),
}
MAX_BYTES = 32 * 1024 * 1024


def _read(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if not 1 <= len(raw) <= MAX_BYTES:
        raise ValueError("invalid release input size")
    return raw


def capture(version, raw, metadata, tag_commit):
    """Match the exact selected asset to the retrieved release metadata."""
    if version not in RELEASES:
        raise ValueError("unsupported release")
    asset_name, expected_commit = RELEASES[version]
    tag = "v" + version
    release_url = REPOSITORY + "/releases/tag/" + tag
    download = REPOSITORY + "/releases/download/" + tag + "/" + asset_name
    if (tag_commit != expected_commit or not isinstance(metadata, dict)
            or metadata.get("tag_name") != tag or metadata.get("html_url") != release_url
            or metadata.get("draft") is not False or metadata.get("prerelease") is not False
            or not isinstance(metadata.get("assets"), list)):
        raise ValueError("release identity mismatch")
    matches = [item for item in metadata["assets"]
               if isinstance(item, dict) and item.get("name") == asset_name]
    if len(matches) != 1:
        raise ValueError("missing or ambiguous release asset")
    asset = matches[0]
    if (asset.get("browser_download_url") != download or asset.get("state") != "uploaded"
            or type(asset.get("id")) is not int or asset["id"] <= 0
            or type(asset.get("size")) is not int or type(raw) is not bytes
            or not 1 <= len(raw) <= MAX_BYTES or asset["size"] != len(raw)):
        raise ValueError("release asset metadata or size mismatch")
    digest = hashlib.sha256(raw).hexdigest()
    published = asset.get("digest")
    if published is not None and published != "sha256:" + digest:
        raise ValueError("published release asset digest mismatch")
    return {"version": version, "tag_commit": tag_commit, "release_url": release_url,
            "asset_url": download, "asset_id": asset["id"], "size": len(raw),
            "sha256": digest, "published_digest": published,
            "digest_basis": "RELEASE_METADATA_MATCH" if published else "CAPTURED_BYTES_ONLY"}


def evaluate(previous, candidate, previous_metadata, candidate_metadata,
             previous_commit, candidate_commit):
    old = capture("4.2", previous, previous_metadata, previous_commit)
    new = capture("5.0", candidate, candidate_metadata, candidate_commit)
    report = assess_release_pair(previous, candidate, versions=("4.2", "5.0"),
                                 previous_sha256=old["sha256"],
                                 candidate_sha256=new["sha256"])
    return {**report, "schema": "zarc.vss-release-pair-capture/1",
            "release_assets": [old, new],
            "upstream_identity": "MATCHED_RETRIEVED_RELEASE_METADATA",
            "independent_provenance": "NOT RUN", "acceptance": "NOT RUN"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("previous", "candidate", "previous-metadata", "candidate-metadata",
                 "previous-commit", "candidate-commit"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    result = evaluate(_read(args.previous), _read(args.candidate),
                      json.loads(_read(args.previous_metadata)),
                      json.loads(_read(args.candidate_metadata)),
                      args.previous_commit, args.candidate_commit)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
