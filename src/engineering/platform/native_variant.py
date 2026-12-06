"""Selected scalar extraction from resolved Zephyr build configuration artifacts."""
import hashlib
import json
import re

LIMIT = 4 * 1024 * 1024
KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
KCONFIG = re.compile(r"CONFIG_[A-Za-z0-9_]{1,240}")
DEVICETREE = re.compile(r"DT_[A-Za-z0-9_]{1,240}")


def _scalar(value, name, *, kconfig):
    value = value.strip()
    if kconfig and value in ("y", "n"):
        return value == "y"
    if re.fullmatch(r"-?(?:0|[1-9][0-9]{0,18})|0[xX][0-9a-fA-F]{1,16}", value):
        number = int(value, 16 if value.lower().startswith("0x") else 10)
        if -(2**63) <= number < 2**63:
            return number
    if value.startswith('"'):
        try:
            string = json.loads(value)
        except ValueError:
            pass
        else:
            if isinstance(string, str) and len(string) <= 256 and all(32 <= ord(ch) <= 126 for ch in string):
                return string
    raise ValueError(f"{name}: unsupported native scalar")


def _extract(raw, allocation, *, kconfig):
    pattern = KCONFIG if kconfig else DEVICETREE
    if not isinstance(raw, bytes) or not 1 <= len(raw) <= LIMIT:
        raise ValueError("invalid native artifact size")
    if not isinstance(allocation, dict) or not 1 <= len(allocation) <= 128:
        raise ValueError("invalid native allocation count")
    if any(not isinstance(key, str) or not KEY.fullmatch(key) or not isinstance(symbol, str) or not pattern.fullmatch(symbol)
           for key, symbol in allocation.items()) or len(set(allocation.values())) != len(allocation):
        raise ValueError("invalid or duplicate native allocation")
    try:
        lines = raw.decode("utf-8").splitlines()
    except UnicodeError as error:
        raise ValueError("invalid native artifact encoding") from error
    by_symbol = {symbol: key for key, symbol in allocation.items()}
    result = {}
    for line in lines:
        if kconfig:
            disabled = re.fullmatch(r"# (CONFIG_[A-Za-z0-9_]+) is not set", line)
            if disabled:
                symbol, value = disabled[1], "n"
            elif "=" in line:
                symbol, value = line.split("=", 1)
            else:
                continue
        else:
            match = re.fullmatch(r"\s*#define\s+(DT_[A-Za-z0-9_]+)\s+(.+)", line)
            if not match:
                continue
            symbol, value = match.groups()
        if symbol not in by_symbol:
            continue
        key = by_symbol[symbol]
        if key in result:
            raise ValueError(f"{symbol}: duplicate native definition")
        result[key] = _scalar(value, symbol, kconfig=kconfig)
    missing = set(allocation) - set(result)
    if missing:
        raise ValueError("missing native selections: " + ", ".join(sorted(missing)))
    return dict(sorted(result.items()))


def resolve_native(document, *, dot_config, devicetree_header, kconfig_allocation, devicetree_allocation):
    """Resolve existing normalized input after replacing its declared native observations."""
    from .variant_resolution import resolve_variant
    # Validate the original normalized document before replacing native layers.
    resolve_variant(document)
    native = {"kconfig": _extract(dot_config, kconfig_allocation, kconfig=True),
              "devicetree": _extract(devicetree_header, devicetree_allocation, kconfig=False)}
    layers = dict(document["layers"])
    for name, fields in native.items():
        declared = layers[name]["fields"]
        if set(fields) != set(declared):
            raise ValueError(f"{name}: selected native allocation differs from declared fields")
        layers[name] = {"revision": layers[name]["revision"], "fields": fields}
    resolved = resolve_variant({**document, "layers": layers})
    return {"schema": "zarc.native-variant-review.v1", "resolved": resolved,
            "native_artifact_sha256": {"kconfig": hashlib.sha256(dot_config).hexdigest(),
                                       "devicetree": hashlib.sha256(devicetree_header).hexdigest()},
            "allocations": {"kconfig": dict(kconfig_allocation), "devicetree": dict(devicetree_allocation)},
            "selected_native_match": "PASS", "build_provenance": "NOT RUN", "acceptance": "NOT RUN"}
