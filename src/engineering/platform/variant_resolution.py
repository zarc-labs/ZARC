"""Deterministic host-side composition of declared, normalized build inputs."""
import hashlib
import json
import math
import re

SCHEMA = "zarc.variant-input.v1"
LAYERS = ("features", "calibration", "product_policy", "board_wiring", "kconfig", "devicetree")
PRIMARY = LAYERS[:4]
IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")


def _digest(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    return hashlib.sha256(encoded.encode("ascii")).hexdigest()


def _identity(value, field):
    if not isinstance(value, str) or not IDENTITY.fullmatch(value):
        raise ValueError(f"{field}: invalid identity")


def _scalar(value, field):
    if type(value) is bool:
        return
    if type(value) is int and -(2**63) <= value < 2**63:
        return
    if type(value) is float and math.isfinite(value):
        return
    if type(value) is str and len(value) <= 256 and all(32 <= ord(ch) <= 126 for ch in value):
        return
    raise ValueError(f"{field}: invalid scalar")


def resolve_variant(document):
    """Resolve one normalized input; native extraction and builds remain external."""
    if not isinstance(document, dict) or set(document) != {"schema", "variant", "layers"}:
        raise ValueError("input: unsupported document fields")
    if document["schema"] != SCHEMA:
        raise ValueError("schema: unsupported version")
    _identity(document["variant"], "variant")
    layers = document["layers"]
    if not isinstance(layers, dict) or set(layers) != set(LAYERS):
        raise ValueError("layers: missing or unsupported layer")
    selections, owners, fingerprints = {}, {}, {}
    for layer in LAYERS:
        record = layers[layer]
        if not isinstance(record, dict) or set(record) != {"revision", "fields"}:
            raise ValueError(f"{layer}: invalid record")
        _identity(record["revision"], f"{layer}.revision")
        fields = record["fields"]
        if not isinstance(fields, dict) or len(fields) > 128:
            raise ValueError(f"{layer}.fields: invalid field count")
        for key, value in fields.items():
            _identity(key, f"{layer}.field")
            field = f"{layer}.{key}"
            _scalar(value, field)
            if layer in PRIMARY:
                if key in owners:
                    raise ValueError(f"{field}: ownership conflict with {owners[key]}")
                owners[key] = layer
                selections[key] = value
            elif key not in selections:
                raise ValueError(f"{field}: no declared allocation")
            elif type(selections[key]) is not type(value) or _digest(selections[key]) != _digest(value):
                raise ValueError(f"{field}: conflicts with {owners[key]}")
        fingerprints[layer] = _digest(record)
    return {
        "schema": "zarc.variant-resolved.v1",
        "variant": document["variant"],
        "input_sha256": _digest(document),
        "layer_sha256": fingerprints,
        "resolved_sha256": _digest(selections),
        "selections": dict(sorted(selections.items())),
        "owners": dict(sorted(owners.items())),
        "scope": "normalized host inputs only",
        "native_build": "NOT RUN",
        "acceptance": "NOT RUN",
    }
