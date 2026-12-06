"""Selected installed Python distribution metadata evidence, not a complete SBOM."""
import hashlib
import importlib.metadata as metadata
import re

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")


def _normalize(name):
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise ValueError("invalid distribution name")
    return re.sub(r"[-_.]+", "-", name).lower()


def inspect_installed(expected, *, search_paths=None):
    """Inventory exact caller-selected version pins via standard metadata discovery."""
    if not isinstance(expected, dict) or not 1 <= len(expected) <= 128:
        raise ValueError("invalid expected distribution count")
    pins = {}
    for name, version in expected.items():
        key = _normalize(name)
        if key in pins or not isinstance(version, str) or not 1 <= len(version) <= 128 or not version.isascii() or not version.isprintable():
            raise ValueError("invalid or duplicate version pin")
        pins[key] = version
    found = {name: [] for name in pins}
    kwargs = {} if search_paths is None else {"path": search_paths}
    for dist in metadata.distributions(**kwargs):
        name = dist.metadata.get("Name")
        if not isinstance(name, str) or not NAME.fullmatch(name):
            continue
        key = _normalize(name)
        if key in found:
            found[key].append(dist)
    rows = []
    for name, version in sorted(pins.items()):
        matches = found[name]
        row = {"name": name, "expected_version": version, "match_count": len(matches)}
        if len(matches) != 1:
            row["status"] = "MISSING" if not matches else "AMBIGUOUS"
        else:
            dist = matches[0]
            raw = dist.read_text("METADATA")
            requires = dist.requires or []
            actual = dist.version
            if (not isinstance(raw, str) or len(raw.encode("utf-8")) > 1024 * 1024 or
                    not isinstance(actual, str) or len(actual) > 128 or len(requires) > 256 or
                    any(not isinstance(item, str) or len(item) > 2048 for item in requires)):
                row["status"] = "INVALID_METADATA"
            else:
                row.update({"actual_version": actual, "metadata_text_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
                            "requires_dist": sorted(requires), "status": "MATCH" if actual == version else "VERSION_MISMATCH"})
        rows.append(row)
    return {"schema": "zarc.python-distribution-inventory.v1", "distributions": rows,
            "selected_pin_check": "PASS" if all(row["status"] == "MATCH" for row in rows) else "HOLD",
            "scope": "selected local distribution metadata text only", "artifact_integrity": "NOT RUN",
            "transitive_resolution": "NOT RUN", "license_review": "NOT RUN", "acceptance": "NOT RUN"}
