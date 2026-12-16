"""Build and verify isolated customer-specific packages from a shared core."""
# SPDX-License-Identifier: Apache-2.0
from io import BytesIO
from zipfile import ZipFile, ZipInfo, ZIP_STORED
from .serialization import canonical_bytes, sha256_bytes, sha256_object
from engineering.services.composition import validate_exact_fields, is_valid_identifier
from engineering.services.deployment import valid_digest

MAX_COMPONENT_BYTES = 16*1024*1024


def _validate(policy, pin):
    validate_exact_fields(policy, ("schema", "common", "customers"))
    if (policy["schema"] != "zarc.customer-build-policy/1" or not valid_digest(pin)
            or sha256_object(policy) != pin or not isinstance(policy["common"], dict)
            or not policy["common"] or not isinstance(policy["customers"], dict)
            or not 2 <= len(policy["customers"]) <= 64):
        raise ValueError("invalid customer policy")
    shared = set(policy["common"])
    if any(not is_valid_identifier(c) for c in policy["customers"]):
        raise ValueError("invalid customer identity")
    all_private = set()
    for customer, items in policy["customers"].items():
        if not isinstance(items, dict) or not items or shared & items.keys() or all_private & items.keys():
            raise ValueError("overlapping or absent private component identity")
        all_private.update(items)
    for inventory in [policy["common"], *policy["customers"].values()]:
        if not 1 <= len(inventory) <= 128:
            raise ValueError("invalid component inventory")
        for identity, item in inventory.items():
            validate_exact_fields(item, ("sha256", "ip_owner", "license", "rights_review_sha256"))
            if (not is_valid_identifier(identity) or not valid_digest(item["sha256"])
                    or not valid_digest(item["rights_review_sha256"])
                    or not is_valid_identifier(item["ip_owner"]) or not is_valid_identifier(item["license"])):
                raise ValueError("missing IP or license boundary")


def build_customer_package(policy, common, private, customer, *, expected_policy_sha256):
    _validate(policy, expected_policy_sha256)
    if customer not in policy["customers"] or not isinstance(common, dict) or not isinstance(private, dict):
        raise ValueError("unknown customer or component input")
    scopes = (("core", common, policy["common"]), ("private", private, policy["customers"][customer]))
    manifest = {"schema": "zarc.customer-build/1", "customer": customer,
                "policy_sha256": expected_policy_sha256, "components": []}
    stream = BytesIO()
    with ZipFile(stream, "w", compression=ZIP_STORED) as archive:
        for folder, blobs, allowed in scopes:
            if set(blobs) != set(allowed):
                raise ValueError("customer disclosure outside approved scope")
            for identity, data in sorted(blobs.items()):
                if (not isinstance(data, bytes) or not 1 <= len(data) <= MAX_COMPONENT_BYTES
                        or sha256_bytes(data) != allowed[identity]["sha256"]):
                    raise ValueError("component identity mismatch")
                path = folder + "/" + identity
                archive.writestr(ZipInfo(path), data)
                manifest["components"].append({"path": path, **allowed[identity]})
        archive.writestr(ZipInfo("manifest.json"), canonical_bytes(manifest))
    return stream.getvalue(), manifest


def verify_customer_builds(policy, common, variants, *, expected_policy_sha256):
    _validate(policy, expected_policy_sha256)
    if not isinstance(variants, dict) or len(variants) < 2:
        raise ValueError("two distinct controlled builds required")
    reports = []
    packages = {}
    for customer, private in sorted(variants.items()):
        package, manifest = build_customer_package(policy, common, private, customer,
                                                   expected_policy_sha256=expected_policy_sha256)
        # Reopen the generated package; exact path set and actual byte digests must match.
        with ZipFile(BytesIO(package)) as archive:
            expected = {c["path"]: c["sha256"] for c in manifest["components"]}
            if set(archive.namelist()) != set(expected) | {"manifest.json"} or any(
                    sha256_bytes(archive.read(path)) != pin for path, pin in expected.items()):
                raise ValueError("generated package differs from allocated build")
        packages[customer] = package
        reports.append({"customer": customer, "package_sha256": sha256_bytes(package),
                        "manifest_sha256": sha256_object(manifest)})
    return {"builds": reports, "common_core_sha256": sha256_object(policy["common"]),
            "policy_sha256": expected_policy_sha256, "packages": packages,
            "isolation_scope": "EXACT_PACKAGE_INVENTORY", "acceptance": "NOT RUN"}
