"""Local retrieval of a bounded, synthetic H0 exchange package."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import hashlib
import io
import re
import sys
import tempfile
import zipfile
from pathlib import Path

from . import __version__
from .serialization import load_json

MAX_FILES = 256
MAX_BYTES = 64 * 1024 * 1024
MAX_ARCHIVE_BYTES = MAX_BYTES + 1024 * 1024
SCHEMA_ID = "zarc.exchange-package/1.0.0"


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _member_name(name):
    parts = name.split("/")
    return (len(name) <= 240 and 1 <= len(parts) <= 4
            and all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", part)
                    and not part.endswith(".")
                    and part.split(".")[0].upper() not in
                    {"CON", "PRN", "AUX", "NUL", *("COM" + str(i) for i in range(1, 10)),
                     *("LPT" + str(i) for i in range(1, 10))}
                    for part in parts))


def _check_names(names):
    _require(0 < len(names) <= MAX_FILES and "manifest.json" in names,
             "missing manifest or unsupported file count")
    _require(all(_member_name(name) for name in names), "unsupported member name")
    _require(len({name.casefold() for name in names}) == len(names),
             "duplicate or case-colliding member")
    folded = {name.casefold() for name in names}
    directories = {}
    for name in names:
        parts = name.split("/")
        for i in range(1, len(parts)):
            prefix = "/".join(parts[:i])
            key = prefix.casefold()
            _require(key not in folded, "file/directory conflict")
            _require(directories.setdefault(key, prefix) == prefix,
                     "case-colliding directory")


def _encode(files):
    _check_names(list(files))
    _require(all(type(raw) is bytes for raw in files.values())
             and sum(map(len, files.values())) <= MAX_BYTES, "archive byte budget exceeded")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, raw in sorted(files.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, raw)
    return buffer.getvalue()


def _decode(raw, expected_sha256):
    _require(type(raw) is bytes and len(raw) <= MAX_ARCHIVE_BYTES
             and _digest(raw) == expected_sha256, "archive digest or size mismatch")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            members = archive.infolist()
            _check_names([member.filename for member in members])
            _require(all(member.orig_filename == member.filename
                         and member.compress_type == zipfile.ZIP_STORED
                         and member.file_size == member.compress_size
                         and (member.external_attr >> 16) & 0o170000 == 0o100000
                         and not member.flag_bits & 1 for member in members),
                     "unsupported archive member type")
            _require(sum(member.file_size for member in members) <= MAX_BYTES,
                     "archive byte budget exceeded")
            return {member.filename: archive.read(member) for member in members}
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError) as error:
        raise ValueError(
            f"unreadable archive: the member list could not be read "
            f"({type(error).__name__}: {error}); expected a stored (uncompressed) ZIP archive "
            f"whose members total at most {MAX_BYTES} bytes") from error


def _report(files, expected_manifest_sha256):
    # Existing verification logic is authoritative; a retrieval report is not a new verdict.
    from .registry import SchemaRegistry
    from .verify_package import verify_package

    _require(_digest(files["manifest.json"]) == expected_manifest_sha256,
             "trusted manifest digest mismatch")
    with tempfile.TemporaryDirectory(prefix="zarc-h0-retrieval-") as directory:
        root = Path(directory)
        for name, raw in files.items():
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
        manifest = load_json(root / "manifest.json")
        _require(isinstance(manifest, dict) and manifest.get("schema") == SCHEMA_ID
                 and isinstance(manifest.get("scope"), dict)
                 and manifest["scope"].get("profile") == "H0"
                 and isinstance(manifest.get("conformance"), dict)
                 and manifest["conformance"].get("level") == "C0",
                 "only synthetic H0/C0 packages are supported")
        artifacts = manifest.get("artifacts")
        _require(isinstance(artifacts, list)
                 and all(isinstance(row, dict) and isinstance(row.get("path"), str)
                         for row in artifacts), "invalid artifact inventory")
        _require(set(files) == {"manifest.json", *(row["path"] for row in artifacts)},
                 "archive differs from declared package inventory")
        try:
            schema = SchemaRegistry().resolve(SCHEMA_ID)
        except (OSError, ValueError):
            return {"interpretation": "BLOCKED", "unavailable_dependencies": [SCHEMA_ID],
                    "verification": None, "semantic_loss": "NOT ASSESSED",
                    "acceptance": "NOT RUN", "independent_review": "NOT RUN"}
        verification = verify_package(root)
        return {"interpretation": verification["verdict"],
                "unavailable_dependencies": [], "verification": verification,
                "semantic_loss": "NOT ASSESSED beyond scoped package verification",
                "verifier": {"python": sys.version.split()[0], "version": __version__,
                             "schema_id": SCHEMA_ID, "schema_sha256": schema.sha256},
                "acceptance": "NOT RUN", "independent_review": "NOT RUN"}


def archive_package(package, *, expected_manifest_sha256):
    """Return deterministic bytes for an authorized, already verified local H0 package."""
    package = Path(package)
    _require(package.is_dir() and not package.is_symlink(), "invalid package directory")
    files = {}
    total = 0
    for target in sorted(package.rglob("*")):
        _require(not target.is_symlink(), "symbolic links are not supported")
        if target.is_dir():
            continue
        _require(target.is_file() and len(files) < MAX_FILES, "unsupported package file")
        name = target.relative_to(package).as_posix()
        with target.open("rb") as stream:
            raw = stream.read(MAX_BYTES - total + 1)
        total += len(raw)
        _require(total <= MAX_BYTES, "package byte budget exceeded")
        files[name] = raw
    raw = _encode(files)
    result = _report(files, expected_manifest_sha256)
    _require(result["interpretation"] == "PASS", "package verification did not pass")
    return raw


def verify_archive(raw, *, expected_archive_sha256, expected_manifest_sha256):
    """Restore to a fresh temporary directory, verify, then remove temporary bytes."""
    files = _decode(raw, expected_archive_sha256)
    result = _report(files, expected_manifest_sha256)
    return {"schema": "zarc.h0-archive-retrieval/1",
            "archive_sha256": expected_archive_sha256,
            "manifest_sha256": expected_manifest_sha256,
            "restored_file_count": len(files), "restored_bytes": sum(map(len, files.values())),
            **result}
