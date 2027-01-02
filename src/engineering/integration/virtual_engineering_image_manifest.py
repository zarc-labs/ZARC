# SPDX-License-Identifier: Apache-2.0
"""Offline Yocto-compatible image package inventory interchange.

This consumes only the documented three-column IMAGE_MANIFEST artifact. Source
family is a caller declaration, not observation of an image or its platform.
It neither creates images nor reads package databases or running systems.
"""
from __future__ import annotations

import re

from ..local_exchange.serialization import sha256_object
from .virtual_engineering_project import MAX_BYTES, ProjectError, _fields, _require, _size

FORMAT = "zarc.yocto-image-manifest/1"
REFERENCE = "Yocto Project 5.1 IMAGE_MANIFEST"
SOURCE_FAMILIES = ("Yocto Project", "Automotive Grade Linux")
ASSESSMENT = "NOT ASSESSED"
MAX_PACKAGES = 100_000
TOKEN = re.compile(r"[!-~]{1,256}")


def _token(value):
    _require(type(value) is str and TOKEN.fullmatch(value) is not None, "manifest token")
    return value


def _source_family(value):
    _require(type(value) is str and value in SOURCE_FAMILIES, "manifest source family")
    return value


def _normalize(rows):
    _require(type(rows) is list and len(rows) <= MAX_PACKAGES, "manifest package count")
    packages = []
    seen = set()
    for row in rows:
        _fields(row, "name architecture version", "manifest package")
        identity = tuple(_token(row[key]) for key in ("name", "architecture", "version"))
        _require(not identity[0].startswith("#"), "unsupported manifest comment")
        _require(identity not in seen, "duplicate manifest package row")
        seen.add(identity)
        packages.append(dict(zip(("name", "architecture", "version"), identity)))
    return sorted(packages, key=lambda row: (row["name"], row["architecture"], row["version"]))


def import_image_manifest(data, source_family):
    """Normalize declared package inventory rows; do not infer platform state."""
    source_family = _source_family(source_family)
    _require(type(data) is bytes and len(data) <= MAX_BYTES, "manifest bytes")
    try:
        decoded = data.decode("ascii")
    except UnicodeError as exc:
        raise ProjectError("unsupported manifest encoding") from exc
    rows = []
    for line in decoded.split("\n"):
        # Accept LF or CRLF and ordinary space/tab field separators only.
        line = line.removesuffix("\r")
        line = line.strip(" \t")
        if not line:
            continue
        tokens = re.split(r"[ \t]+", line)
        _require(len(tokens) == 3, "manifest row column count")
        _require(len(rows) < MAX_PACKAGES, "manifest package count")
        rows.append(dict(zip(("name", "architecture", "version"), tokens)))
    document = {"format": FORMAT, "sourceReference": REFERENCE, "sourceFamily": source_family,
                "packages": _normalize(rows), "platformQualification": ASSESSMENT}
    _size(document)
    return document


def export_image_manifest(document):
    """Export canonical artifact text; require normalized and admitted input."""
    _fields(document, "format sourceReference sourceFamily packages platformQualification", "image manifest")
    _require(document["format"] == FORMAT and document["sourceReference"] == REFERENCE and
             document["platformQualification"] == ASSESSMENT, "manifest version or qualification")
    family = _source_family(document["sourceFamily"])
    rows = _normalize(document["packages"])
    _require(rows == document["packages"], "noncanonical manifest order")
    data = "".join(" ".join(row[key] for key in ("name", "architecture", "version")) + "\n"
                   for row in rows).encode("ascii")
    _require(import_image_manifest(data, family) == document, "manifest round-trip mismatch")
    return data


def _by_package(document):
    result = {}
    for row in document["packages"]:
        key = (row["name"], row["architecture"])
        result.setdefault(key, []).append(row["version"])
    return result


def compare_image_manifests(before, after):
    """Describe declared inventory differences, keeping version strings opaque."""
    old = import_image_manifest(export_image_manifest(before), before["sourceFamily"])
    new = import_image_manifest(export_image_manifest(after), after["sourceFamily"])
    a, b = _by_package(old), _by_package(new)
    return {"format": "zarc.yocto-image-manifest-comparison/1",
            "beforeDigest": sha256_object(old), "afterDigest": sha256_object(new),
            "beforeSourceFamily": old["sourceFamily"], "afterSourceFamily": new["sourceFamily"],
            "added": [{"name": name, "architecture": arch, "versions": b[(name, arch)]}
                      for name, arch in sorted(b.keys() - a.keys())],
            "removed": [{"name": name, "architecture": arch, "versions": a[(name, arch)]}
                        for name, arch in sorted(a.keys() - b.keys())],
            "changed": [{"name": name, "architecture": arch, "beforeVersions": a[(name, arch)],
                         "afterVersions": b[(name, arch)]}
                        for name, arch in sorted(a.keys() & b.keys()) if a[(name, arch)] != b[(name, arch)]],
            "platformQualification": ASSESSMENT}
