"""Shared file hashing helper for revision-bound evidence tools.

Byte-for-byte identical to the per-tool helpers it replaces: stream the file and
return the lowercase SHA-256 hex digest. Hashing a file records an identity; it
never verifies provenance or acceptance.
"""
# SPDX-License-Identifier: MIT
import hashlib


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()
