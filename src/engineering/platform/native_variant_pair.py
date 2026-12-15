# SPDX-License-Identifier: Apache-2.0
"""Reconcile two selected configuration variants and their supplied native artifacts."""
from hashlib import sha256
import json

from .native_variant import generate_devicetree_overlay, generate_kconfig_fragment, resolve_native
from .variant_resolution import resolve_variant


def review_variant_pair(first, second, *, expected_changed_keys, kconfig_allocation,
                        overlay_allocation, header_allocation, artifacts):
    """Require exact selected deltas and matching generated and observed bytes.

    This is an offline consistency check. Supplied output artifacts are not
    authenticated build results and no native build or deployment is performed.
    """
    resolved = [resolve_variant(document) for document in (first, second)]
    before, after = resolved
    variants = [before["variant"], after["variant"]]
    if variants[0] == variants[1] or before["owners"] != after["owners"]:
        raise ValueError("variant identity or selection ownership differs")
    keys = set(before["selections"])
    if (type(expected_changed_keys) is not list or not expected_changed_keys
            or any(type(key) is not str or key not in keys for key in expected_changed_keys)
            or len(set(expected_changed_keys)) != len(expected_changed_keys)):
        raise ValueError("invalid expected selection delta")
    changes = sorted(key for key in keys if json.dumps(before["selections"][key], allow_nan=False)
                     != json.dumps(after["selections"][key], allow_nan=False))
    if changes != sorted(expected_changed_keys):
        raise ValueError("actual selection delta differs from allocation")
    if type(artifacts) is not dict or set(artifacts) != set(variants):
        raise ValueError("incomplete variant artifact inventory")
    records = {}
    fields = {"kconfig_fragment", "devicetree_overlay", "dot_config", "devicetree_header"}
    for document, intended in zip((first, second), resolved):
        identity = intended["variant"]
        supplied = artifacts[identity]
        if (type(supplied) is not dict or set(supplied) != fields
                or any(type(value) is not bytes for value in supplied.values())):
            raise ValueError(identity + ": invalid artifact inventory")
        kconfig = generate_kconfig_fragment(document, allocation=kconfig_allocation)
        overlay = generate_devicetree_overlay(document, allocation=overlay_allocation)
        if (supplied["kconfig_fragment"] != kconfig["fragment"]
                or supplied["devicetree_overlay"] != overlay["overlay"]):
            raise ValueError(identity + ": generated input bytes differ")
        native = resolve_native(document, dot_config=supplied["dot_config"],
                                devicetree_header=supplied["devicetree_header"],
                                kconfig_allocation=kconfig_allocation,
                                devicetree_allocation=header_allocation)
        records[identity] = {"input_sha256": intended["input_sha256"],
                             "resolved_sha256": intended["resolved_sha256"],
                             "artifacts_sha256": {name: sha256(value).hexdigest()
                                                  for name, value in sorted(supplied.items())},
                             "selected_native_match": native["selected_native_match"]}
    return {"schema": "zarc.native-variant-pair-review/1", "variants": records,
            "changed_keys": changes, "selection_owners": dict(before["owners"]),
            "selected_artifact_consistency": "MATCH", "build_provenance": "NOT RUN",
            "generic_source_equivalence": "NOT RUN", "acceptance": "NOT RUN"}
