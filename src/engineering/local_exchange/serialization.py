"""Canonical JSON encoding, digests and safe file helpers."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any


HEX_DIGEST_PATTERN = re.compile(r"[a-f0-9]{64}")


class CanonicalError(ValueError):
    """Raised when an object cannot be encoded canonically."""


def canonical_bytes(value: Any) -> bytes:
    """Encode JSON deterministically: sorted keys, compact separators, UTF-8."""
    try:
        text = json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        return text.encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise CanonicalError(f"value is not canonically encodable: {exc}") from exc


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_object(value: Any) -> str:
    return sha256_bytes(canonical_bytes(value))


def is_digest(value: Any) -> bool:
    """Tell whether `value` already is a lower-case hex SHA-256, without producing one.

    This is the predicate half of what the package used to call `digest`. Two modules in
    `engineering.local_exchange` published that name for this boolean test while a third
    published the same name as a file-hashing producer, so an import told the caller
    nothing about which contract it got. Producers keep the `sha256_*` names above; this
    predicate is `is_digest`, the `is_*` convention used elsewhere in `src/engineering`.
    The rule is the one both former byte-identical copies enforced: a str of exactly 64
    characters from `[a-f0-9]`, matched with `isinstance` so a str subclass still counts.
    """
    return isinstance(value, str) and HEX_DIGEST_PATTERN.fullmatch(value) is not None


def git_blob_sha1(data: bytes) -> str:
    """Git blob object identity for `data`, the one canonical implementation.

    MD-D2A-18: this index identity was independently re-implemented in at least
    eight modules (`f"blob {len(data)}\\0" + data` through SHA-1), several of them
    passing `usedforsecurity=False` and several not. The keyword cannot change the
    digest; it only tells a FIPS-aware backend that the value is an integrity
    label rather than a security control, which is exactly what a blob id is. The
    canonical helper therefore always passes it, and every migrated site keeps
    producing byte-identical digests.
    """
    header = b"blob " + str(len(data)).encode("ascii") + b"\0"
    return hashlib.sha1(header + data, usedforsecurity=False).hexdigest()


def git_blob_sha1_file(path: Path) -> str:
    return git_blob_sha1(Path(path).read_bytes())


def sha256_input_set(root: Path, paths) -> str:
    """Order-sensitive identity of a set of input files: path, NUL, contents.

    Shared by the gap analysis and master-RTM report digests, which carried
    byte-identical private copies of this accumulator (MD-D2A-18). Paths are
    normalised to forward slashes and encoded ASCII so the digest does not depend
    on the host path separator; the byte stream, and therefore every existing
    recorded digest, is unchanged.
    """
    accumulator = hashlib.sha256()
    for path in paths:
        accumulator.update(str(path).replace("\\", "/").encode("ascii") + b"\0")
        accumulator.update((Path(root) / path).read_bytes())
    return accumulator.hexdigest()


def require_or_raise(condition: bool, detail: str) -> None:
    """Default refusal used by :func:`duplicate_key_rejector`: raise ``ValueError``."""
    if not condition:
        raise ValueError(detail)


def duplicate_key_rejector(message, *, guard=require_or_raise):
    """Return an ``object_pairs_hook`` refusing a repeated key while accumulating a dict.

    This is the shared form of an idiom this repository wrote independently at two
    dozen modules: decode pair by pair and refuse the moment a key appears twice,
    because plain ``json`` silently keeps the last duplicate and a document can then
    shadow an earlier field. ``message`` is either the refusal text or a callable
    taking the offending key, for the wordings that name it. ``guard`` follows the
    repository-wide ``require(condition, detail)`` convention, so a call site that
    refuses with its own domain error type passes its own guard and keeps raising it.

    Passing the returned hook to ``json.load``/``json.loads`` as ``object_pairs_hook``
    is what makes the refusal happen; nothing here enforces that at the call site.
    """
    def reject(pairs):
        result = {}
        for key, value in pairs:
            guard(key not in result, message(key) if callable(message) else message)
            result[key] = value
        return result
    return reject


def load_json(path: Path) -> Any:
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, value: Any) -> None:
    """Flush canonical JSON to a temporary file before atomic replacement.

    Only used for outputs, never inputs. The parent directory is not synced,
    so successful replacement does not promise power-loss durability.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = canonical_bytes(value) + b"\n"
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def write_text(path: Path, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
