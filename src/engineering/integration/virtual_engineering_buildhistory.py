# SPDX-License-Identifier: Apache-2.0
"""Bounded offline Yocto 5.1 buildhistory interchange; values are inert text."""
from __future__ import annotations

import re
from .virtual_engineering_project import MAX_BYTES, _fields, _require, _size
from .virtual_engineering_image_manifest import _source_family, _token
from ..local_exchange.serialization import sha256_object

FORMAT = "zarc.yocto-buildhistory/1"
KINDS = ("image-info.txt", "sdk-info.txt", "installed-package-names.txt")
KEY = re.compile(r"[A-Z][A-Z0-9_]{0,127}")
MAX_ROWS = 100_000


def import_buildhistory(data, kind, source_family):
    _source_family(source_family)
    _require(kind in KINDS, "unsupported buildhistory artifact")
    _require(type(data) is bytes and len(data) <= MAX_BYTES, "buildhistory bytes")
    try:
        lines = data.decode("ascii").split("\n")
    except UnicodeError as exc:
        from .virtual_engineering_project import ProjectError
        raise ProjectError("buildhistory encoding") from exc
    entries = {}
    for raw in lines:
        line = raw.removesuffix("\r")
        if not line.strip(" \t"):
            continue
        _require(len(entries) < MAX_ROWS, "buildhistory row count")
        if kind == "installed-package-names.txt":
            name = _token(line.strip(" \t"))
            _require(not name.startswith("#"), "unsupported package comment")
            value = None
        else:
            name, sep, value = line.partition(" = ")
            # Empty values may be written with no trailing space.
            if not sep and line.endswith(" ="):
                name, sep, value = line[:-2], " =", ""
            _require(bool(sep) and KEY.fullmatch(name) is not None, "buildhistory key")
            _require(len(value) <= 16384 and all(" " <= c <= "~" or c == "\t" for c in value),
                     "buildhistory value")
            # No multiline continuations or variable interpolation is performed.
            _require(not value.endswith("\\"), "unsupported multiline value")
            if name in ("IMAGESIZE", "SDKSIZE"):
                _require(re.fullmatch(r"[0-9]{1,20}", value) is not None, "buildhistory size")
        _require(name not in entries, "duplicate buildhistory key")
        entries[name] = value
    document = {"format": FORMAT, "sourceFamily": source_family, "artifact": kind,
                "entries": [{"name": k, "value": entries[k]} for k in sorted(entries)],
                "platformQualification": "NOT ASSESSED"}
    _size(document)
    return document


def export_buildhistory(document):
    _fields(document, "format sourceFamily artifact entries platformQualification", "buildhistory")
    _require(document["format"] == FORMAT and document["platformQualification"] == "NOT ASSESSED",
             "buildhistory version or qualification")
    kind = document["artifact"]
    _require(kind in KINDS and type(document["entries"]) is list, "buildhistory artifact/entries")
    lines = []
    for row in document["entries"]:
        _fields(row, "name value", "buildhistory entry")
        name, value = row["name"], row["value"]
        _require(type(name) is str, "buildhistory entry name")
        if kind == "installed-package-names.txt":
            _require(value is None, "package entry value")
            lines.append(name)
        else:
            _require(type(value) is str, "buildhistory entry value")
            lines.append(name + " = " + value)
    try:
        data = ("\n".join(lines) + ("\n" if lines else "")).encode("ascii")
    except UnicodeError as exc:
        from .virtual_engineering_project import ProjectError
        raise ProjectError("buildhistory encoding") from exc
    _require(import_buildhistory(data, kind, document["sourceFamily"]) == document,
             "noncanonical buildhistory document")
    return data


def compare_buildhistory(before, after):
    a = import_buildhistory(export_buildhistory(before), before["artifact"], before["sourceFamily"])
    b = import_buildhistory(export_buildhistory(after), after["artifact"], after["sourceFamily"])
    _require(a["artifact"] == b["artifact"], "incompatible buildhistory artifacts")
    old = {r["name"]: r["value"] for r in a["entries"]}
    new = {r["name"]: r["value"] for r in b["entries"]}
    return {"format": "zarc.yocto-buildhistory-comparison/1", "artifact": a["artifact"],
            "beforeDigest": sha256_object(a), "afterDigest": sha256_object(b),
            "added": [{"name": k, "value": new[k]} for k in sorted(new.keys() - old.keys())],
            "removed": [{"name": k, "value": old[k]} for k in sorted(old.keys() - new.keys())],
            "changed": [{"name": k, "before": old[k], "after": new[k]}
                        for k in sorted(old.keys() & new.keys()) if old[k] != new[k]],
            "platformQualification": "NOT ASSESSED"}


def compare_buildhistory_with_provenance(before, after):
    """Report source-family differences without changing the existing v1 report."""
    report = compare_buildhistory(before, after)
    return {**report, "format": "zarc.yocto-buildhistory-comparison/2",
            "beforeSourceFamily": before["sourceFamily"], "afterSourceFamily": after["sourceFamily"],
            "sourceFamilyChanged": before["sourceFamily"] != after["sourceFamily"]}
