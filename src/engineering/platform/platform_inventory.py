"""Bounded package inventory extraction, not full SBOM schema validation."""
import hashlib
from .oci_layout import MAX_BYTES, json_object

MAX_PACKAGES = 4096


def inspect_inventory(raw):
    if not isinstance(raw, bytes) or len(raw) > MAX_BYTES:
        raise ValueError("invalid inventory input size")
    data = json_object(raw)
    if data.get("spdxVersion") == "SPDX-2.3" and "bomFormat" not in data:
        format_name, items, key, version_key = "SPDX 2.3", data.get("packages"), "SPDXID", "versionInfo"
    elif data.get("bomFormat") == "CycloneDX" and data.get("specVersion") == "1.6" and "spdxVersion" not in data:
        format_name, items, key, version_key = "CycloneDX 1.6", data.get("components"), "bom-ref", "version"
    else:
        raise ValueError("unsupported inventory format")
    if not isinstance(items, list) or len(items) > MAX_PACKAGES:
        raise ValueError("invalid package collection")
    packages, identities = [], set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("invalid package")
        identity, name, version = item.get(key), item.get("name"), item.get(version_key)
        if not all(isinstance(value, str) and 0 < len(value) <= 512 for value in (identity, name)):
            raise ValueError("package identity and name required by selected subset")
        if identity in identities:
            raise ValueError("duplicate package identity")
        if version is not None and (not isinstance(version, str) or not 0 < len(version) <= 512):
            raise ValueError("invalid package version")
        identities.add(identity)
        packages.append({"id": identity, "name": name, "version": version})
    return {"format": format_name, "source_sha256": hashlib.sha256(raw).hexdigest(),
            "packages": sorted(packages, key=lambda item: item["id"]),
            "unversioned_count": sum(item["version"] is None for item in packages),
            "scope": "top-level package identity, name and version only; other content not assessed",
            "schema_conformance": "NOT RUN", "license_review": "NOT RUN",
            "authenticity": "NOT RUN", "acceptance": "NOT RUN"}
