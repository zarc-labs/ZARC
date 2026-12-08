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
    if not isinstance(allocation, dict) or not 0 <= len(allocation) <= 128:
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


def generate_kconfig_fragment(document, *, allocation):
    """Emit a deterministic Kconfig input fragment for explicitly allocated keys.

    Native Kconfig still resolves the final configuration; this generator
    neither runs a build nor treats emitted values as observed target values.
    """
    from .variant_resolution import resolve_variant
    resolved = resolve_variant(document)
    selected = document["layers"]["kconfig"]["fields"]
    if (type(allocation) is not dict or set(allocation) != set(selected)
            or any(type(symbol) is not str or not KCONFIG.fullmatch(symbol)
                   for symbol in allocation.values())
            or len(set(allocation.values())) != len(allocation)):
        raise ValueError("invalid or incomplete Kconfig generation allocation")
    lines = []
    for key, symbol in sorted(allocation.items(), key=lambda item: item[1]):
        value = selected[key]
        if type(value) is bool:
            line = symbol + "=y" if value else "# " + symbol + " is not set"
        elif type(value) is int:
            line = symbol + "=" + str(value)
        elif type(value) is str:
            line = symbol + "=" + json.dumps(value, ensure_ascii=True)
        else:
            raise ValueError("kconfig." + key + ": unsupported generated scalar")
        lines.append(line)
    fragment = ("\n".join(lines) + "\n").encode("ascii") if lines else b""
    # Check that the selected local extraction convention agrees with generation.
    if selected and _extract(fragment, allocation, kconfig=True) != selected:
        raise ValueError("generated Kconfig fragment round-trip mismatch")
    return {"fragment": fragment,
            "manifest": {"schema": "zarc.kconfig-fragment/1",
                         "variant": resolved["variant"],
                         "input_sha256": resolved["input_sha256"],
                         "resolved_sha256": resolved["resolved_sha256"],
                         "fragment_sha256": hashlib.sha256(fragment).hexdigest(),
                         "allocation": dict(sorted(allocation.items())),
                         "generation": "PASS", "native_build": "NOT RUN",
                         "acceptance": "NOT RUN"}}


def generate_devicetree_overlay(document, *, allocation):
    """Emit selected scalar properties for explicitly allocated node labels.

    This is an offline input generator, not a binding validator or a native
    build. The caller must supply the approved node/property allocation.
    Only uint32 cells and printable strings are admitted by this profile.
    """
    from .variant_resolution import resolve_variant
    resolved = resolve_variant(document)
    selected = document["layers"]["devicetree"]["fields"]
    if type(allocation) is not dict or set(allocation) != set(selected):
        raise ValueError("invalid or incomplete devicetree generation allocation")
    nodes = {}
    targets = set()
    for key, target in sorted(allocation.items()):
        if (type(target) is not dict or set(target) != {"node", "property"}
                or type(target["node"]) is not str
                or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}", target["node"])
                or type(target["property"]) is not str
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_,.\-]{0,127}", target["property"])):
            raise ValueError("devicetree." + key + ": invalid target allocation")
        node, prop = target["node"], target["property"]
        if (node, prop) in targets:
            raise ValueError("devicetree." + key + ": duplicate target allocation")
        targets.add((node, prop))
        value = selected[key]
        if type(value) is int and 0 <= value <= 0xffffffff:
            literal = "<" + str(value) + ">"
        elif type(value) is str:
            literal = json.dumps(value, ensure_ascii=True)
        else:
            raise ValueError("devicetree." + key + ": unsupported generated scalar")
        nodes.setdefault(node, {})[prop] = literal
    lines = []
    for node, properties in sorted(nodes.items()):
        lines.append("&" + node + " {")
        lines.extend("    " + prop + " = " + literal + ";"
                     for prop, literal in sorted(properties.items()))
        lines.append("};")
    overlay = ("\n".join(lines) + "\n").encode("ascii") if lines else b""
    return {"overlay": overlay,
            "manifest": {"schema": "zarc.devicetree-overlay/1",
                         "variant": resolved["variant"],
                         "input_sha256": resolved["input_sha256"],
                         "resolved_sha256": resolved["resolved_sha256"],
                         "overlay_sha256": hashlib.sha256(overlay).hexdigest(),
                         "allocation": {key: dict(target) for key, target in sorted(allocation.items())},
                         "generation": "PASS", "native_build": "NOT RUN",
                         "acceptance": "NOT RUN"}}
