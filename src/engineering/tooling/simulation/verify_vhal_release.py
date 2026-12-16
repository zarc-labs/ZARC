# SPDX-License-Identifier: Apache-2.0
"""Check selected HOST-004 power mappings against pinned AOSP source.

This checks source declarations, not Binder transport, runtime availability or
product acceptance. No Android power commands are issued.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

from engineering.platform.vhal_observation import AOSP_TAG
from engineering.platform.vhal_power import POWER_REQUEST, POWER_REPORT, PROPERTIES

AOSP_COMMIT = "80069712ff96bc50b54ed1b70d947f9071d5d43b"
PROPERTY_BLOB = "d9c6de7ef925ab7bac19ca2daca5f4d07315400a"
AIDL_DIR = "automotive/vehicle/aidl_property/android/hardware/automotive/vehicle/"
FILES = ("VehicleProperty", "VehicleApPowerStateReq", "VehicleApPowerStateReport")
MAX_SOURCE = 2 * 1024 * 1024
NUMBER = r"(?:0[xX][0-9a-fA-F]+|[0-9]+)"
COMMENTS = re.compile(r"/\*[\s\S]*?\*/|//[^\n]*")


def _number(value):
    return int(value, 16 if value.lower().startswith("0x") else 10)


def _source(raw):
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_SOURCE:
        raise ValueError("invalid AIDL source size")
    return raw.decode("utf-8")


def _enum(raw, name):
    text = COMMENTS.sub("", _source(raw))
    pattern = r"\benum\s+" + re.escape(name) + r"\s*\{([^{}]*)\}"
    matches = re.findall(pattern, text)
    if len(matches) != 1:
        raise ValueError("missing or ambiguous AIDL enum")
    return matches[0]


def check_enum(raw, name, selected):
    body = _enum(raw, name)
    for value, member in selected.items():
        matches = re.findall(r"(?:^|,)\s*" + re.escape(member)
                             + r"\s*=\s*(" + NUMBER + r")\s*(?=,|$)", body)
        if len(matches) != 1 or _number(matches[0]) != value:
            raise ValueError("selected AIDL enum value mismatch: " + name + "." + member)


def check_properties(raw):
    text = _source(raw)
    body = _enum(raw, "VehicleProperty")
    rows = []
    for identifier, (name, access, _) in PROPERTIES.items():
        matches = re.findall(r"(?:^|,)\s*" + re.escape(name)
                             + r"\s*=\s*(" + NUMBER + r"(?:\s*\+\s*" + NUMBER
                             + r"){3})\s*(?=,|$)", body)
        if len(matches) != 1:
            raise ValueError("missing or ambiguous selected property")
        parts = [_number(term.strip()) for term in matches[0].split("+")]
        if (sum(parts) != identifier or parts[1:] !=
                [0x10000000, 0x01000000, 0x00410000]):
            raise ValueError("property identifier, group, area or type mismatch")
        # AIDL property access is expressed in the preceding documentation.
        declarations = list(re.finditer(r"\b" + re.escape(name) + r"\s*=", text))
        if len(declarations) != 1:
            raise ValueError("ambiguous property declaration")
        before = text[:declarations[0].start()].rstrip()
        if not before.endswith("*/"):
            raise ValueError("missing property documentation")
        doc = before[before.rfind("/*"):]
        access_values = re.findall(r"@access\s+VehiclePropertyAccess\.([A-Z_]+)", doc)
        changes = re.findall(r"@change_mode\s+VehiclePropertyChangeMode\.([A-Z_]+)", doc)
        if access_values != [access] or changes != ["ON_CHANGE"]:
            raise ValueError("property access or change-mode mismatch")
        rows.append({"property": name, "property_id": identifier,
                     "access": access, "change_mode": "ON_CHANGE", "type": "INT32_VEC"})
    return rows


def evaluate(sources):
    if not isinstance(sources, dict) or set(sources) != set(FILES):
        raise ValueError("incorrect AIDL source inventory")
    rows = check_properties(sources["VehicleProperty"])
    for identifier, name in ((POWER_REQUEST, "VehicleApPowerStateReq"),
                             (POWER_REPORT, "VehicleApPowerStateReport")):
        check_enum(sources[name], name, PROPERTIES[identifier][2])
    return {"schema": "zarc.aosp-vhal-power-source-check/1", "release": AOSP_TAG,
            "properties": rows,
            "source_sha256": {name: hashlib.sha256(raw).hexdigest()
                              for name, raw in sorted(sources.items())},
            "source_declarations": "MATCH", "native_interoperability": "NOT RUN",
            "acceptance": "NOT RUN"}


def _git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args],
                                   stdin=subprocess.DEVNULL, timeout=30)


def verify_checkout(root):
    if _git(root, "rev-parse", "HEAD").decode().strip() != AOSP_COMMIT:
        raise ValueError("unexpected AOSP checkout revision")
    sources = {}
    blobs = {}
    for name in FILES:
        path = AIDL_DIR + name + ".aidl"
        spec = AOSP_COMMIT + ":" + path
        blobs[name] = _git(root, "rev-parse", spec).decode().strip()
        size = int(_git(root, "cat-file", "-s", spec))
        if not 1 <= size <= MAX_SOURCE:
            raise ValueError("unexpected AIDL blob size")
        sources[name] = _git(root, "show", spec)
        if len(sources[name]) != size:
            raise ValueError("AIDL blob size mismatch")
    if blobs["VehicleProperty"] != PROPERTY_BLOB:
        raise ValueError("unexpected pinned property blob")
    return {**evaluate(sources), "aosp_commit": AOSP_COMMIT,
            "git_blobs": blobs, "source_scope": "PINNED_GIT_OBJECTS"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify_checkout(args.checkout), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
