# SPDX-License-Identifier: Apache-2.0
"""Score ZARC's canonical core against the OAIF 6.0.0 corpus held in this package.

This is the in-tree successor to the sibling-checkout observation in
`tests/test_oaif2_conformance_corpus.py`. That file reads upstream's vectors from a neighbouring
git object store, which is why an installed wheel could never answer the question; here the corpus
is pinned bytes under `contract/`, declared as package data, so the same 35 vectors are scored from
a pip install with no network and no sibling.

What a pass means, and nothing more: OAIF's own manifest disclaims that "matching every vector
proves byte-identical canonicalisation and nothing else". The profile is dialect-independent -- it
pins how a document becomes bytes and a hash, not which key vocabulary a contract instance uses.
So this module reports tallies and disagreements; it never reports conformance, admission, approval
or qualification, and `tests.test_oaif6_conformance_corpus.test_the_runner_still_disclaims` keeps
that law in code.

Three verification legs, deliberately independent:

1. `verify_pinned_bytes` -- every byte under `contract/` still matches the digest `authority.json`
   recorded for the pinned upstream commit. A silent edit to a vector is caught here.
2. `verify_manifest` -- the manifest's own rows agree with the files they name (sha256 and octets),
   its `counts` agree with its rows, and each vector's declared input attestation agrees with the
   vendored example it reads. Upstream's arithmetic is re-measured, never trusted.
3. `score_vector` -- ZARC's reader produces the expected canonical bytes, or refuses with the
   expected message at the expected stage.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import engineering.integration.oaif.authority as _authority
from engineering.integration.oaif.canonical import (
    InvalidContract, canonical, fail, no_number, read_yaml_source, scan_json_depth, strict_int,
    unique_dict,
)

#: The corpus lives beside this module and its digest rows live in `authority.json`; both are
#: owned by `authority.py` so there is one statement of where the pinned bytes are.
CONTRACT = _authority.CONTRACT

#: `conformance/manifest.json` `profile` -- the dialect this corpus measures.
PROFILE = "oaif-canonical-json/1"
#: Quoted from the manifest so a silent change of what is being measured fails closed.
NORMALIZATION_RULES = [
    "object-keys-sorted-by-code-point",
    "compact-separators-no-insignificant-whitespace",
    "utf8-no-ascii-escaping-beyond-json-required",
    "array-order-preserved",
    "digest-input-has-no-trailing-newline",
    "sha256-lowercase-hex",
]
#: Every published refusal is attributed to this stage; the corpus does not distinguish the legs.
REFUSAL_STAGE = "read-or-canonicalise"

HOME = _authority.HOME


class CorpusError(RuntimeError):
    """The pinned corpus is unreadable, inconsistent, or not the corpus this module measures."""


def _pinned(relpath: str) -> bytes:
    """Vendored bytes for `relpath`, read the only way this package permits.

    Three things happen here that a bare `path.read_bytes()` does none of. The path is checked
    against the record's own relative-path rule, so a `..` or an absolute path taken from inside a
    corpus document cannot escape the corpus root. The path has to be named by the record at all, so
    nothing outside the pinned release is readable. And the bytes are re-hashed against the record,
    so a silent edit to a vendored vector is a refusal at the read site instead of a finding that
    only :func:`verify_pinned_bytes` would ever have noticed. Every other reader in this module goes
    through here, which is what makes the authority the single place pinned bytes enter Python.
    """
    try:
        relative = _authority.checked_path(relpath, "conformance read")
    except _authority.AuthorityError as exc:
        raise CorpusError(f"{relpath}: refused by the pinned-path rule: {exc}") from exc
    try:
        return _authority.artifact_bytes(relative)
    except _authority.UnknownArtifact as exc:
        raise CorpusError(f"{relpath}: not a path the pinned record names") from exc
    except _authority.DigestMismatch as exc:
        raise CorpusError(f"{relpath}: {exc}") from exc


def _load(path: Path) -> bytes:
    """Deprecated alias kept for the corpus-root re-export; resolves relative to `CONTRACT`.

    A caller that hands this anything outside the corpus root gets a refusal, not bytes: the
    function exists so the module's historical shape survives, and its whole body is a delegation.
    """
    try:
        relative = path.relative_to(CONTRACT).as_posix()
    except ValueError as exc:
        raise CorpusError(f"{path}: outside the pinned corpus root {CONTRACT}") from exc
    return _pinned(relative)


def authority() -> dict[str, Any]:
    """The pinned record, read through the package's single authority module.

    Re-read from disk on every call: a runner that cached the record could report drift it had
    already been shown.
    """
    return _authority.load().record


def source_text(relpath: str) -> str:
    """Vendored upstream bytes for `relpath`, hash-verified and decoded strictly."""
    return _pinned(relpath).decode("utf-8")


def verify_pinned_bytes() -> list[str]:
    """Drift descriptions for any vendored file whose bytes no longer match the pin.

    Re-hashing is the authority's own job now, so this leg asks it rather than duplicating the
    arithmetic: a length or SHA-256 disagreement arrives as a `CorpusError` and is reported per path,
    which keeps this a *report* while `source_text` stays a refusal. The blob-identity check lives in
    :func:`engineering.integration.oaif.authority.verify_corpus`, which compares the record's two
    digests against each other; this function is the corpus-side tally the crosscheck prints.
    """
    record = authority()
    drift: list[str] = []
    for rel in record["executed_paths"]:
        row = record["files"][rel]
        try:
            data = _pinned(rel)
        except CorpusError as exc:
            drift.append(str(exc))
            continue
        if len(data) != row["bytes"]:
            drift.append(f"{rel}: {len(data)} bytes on disk, pin says {row['bytes']}")
        elif hashlib.sha256(data).hexdigest() != row["sha256"]:
            drift.append(f"{rel}: sha256 does not match the pinned release")
    return drift


def read_source(text: str, reader: str) -> Any:
    """Apply the reader the vector declares, then the document-kind rule.

    Upstream's reference tool reports a read failure as ``source: <exception message>``, so
    :class:`json.JSONDecodeError` is translated rather than allowed to escape: three published
    refusals (trailing content, a byte order mark, and a non-UTF-8 source) *are* that text, and a
    runner that lets the decoder raise cannot tell a correct refusal from a crash. An unknown
    reader is a refusal of the corpus, never a silent default.
    """
    if reader == "strict-json":
        try:
            scan_json_depth(text)
            value = json.loads(text, object_pairs_hook=unique_dict, parse_int=strict_int,
                               parse_float=no_number, parse_constant=no_number)
        except json.JSONDecodeError as exc:
            fail("source", str(exc))
            raise
    elif reader == "restricted-yaml":
        value = read_yaml_source(text)
    else:
        raise CorpusError(f"unsupported reader in the pinned corpus: {reader!r}")
    if not isinstance(value, dict):
        fail("source", "top-level document must be an object")
    return value


def vector_input(doc: dict[str, Any]) -> str:
    """The source text a vector feeds its reader, from any of the three declared input modes.

    ``inline_text`` is handed through as text on purpose: a lone surrogate is valid in a Python
    string and the refusal the corpus expects is the one :func:`check_tree` raises for it, not an
    encode error from a round trip. The byte-carrying modes decode strictly, and a decode failure
    is published as a refusal rather than raised.
    """
    block = doc["input"]
    mode = block.get("mode")
    if mode == "inline_text":
        return block["text"]
    if mode == "inline_hex":
        try:
            data = bytes.fromhex(block["hex"])
        except ValueError as exc:
            raise CorpusError(f"{doc['vector']}: input hex is not well-formed: {exc}") from exc
    elif mode == "tracked_file":
        rel = block["path"]
        data = _load(CONTRACT / rel)
        if hashlib.sha256(data).hexdigest() != block["source_sha256"]:
            raise CorpusError(f"{doc['vector']}: {rel} does not match its declared source_sha256")
        if len(data) != block["source_octets"]:
            raise CorpusError(f"{doc['vector']}: {rel} is {len(data)} octets, vector says "
                              f"{block['source_octets']}")
    else:
        raise CorpusError(f"{doc['vector']}: unsupported input mode {mode!r}")
    try:
        return data.decode("utf-8", errors="strict")
    except UnicodeError as exc:
        fail("source", str(exc))
        raise


def score_vector(doc: dict[str, Any]) -> list[str]:
    """Disagreements between ZARC's reader and one vector's published expectation."""
    name = doc["vector"]
    outcome = doc["outcome"]
    expected = doc["expected"]
    if doc["profile"] != PROFILE:
        return [f"{name}: profile {doc['profile']!r} is not {PROFILE!r}"]
    if doc["normalization_rules"] != NORMALIZATION_RULES:
        return [f"{name}: normalization rules differ from the profile this module implements"]

    try:
        value = read_source(vector_input(doc), doc["reader"])
        blob = canonical(value)
    except InvalidContract as exc:
        if outcome != "REFUSE":
            return [f"{name}: expected acceptance, refused with {exc}"]
        message = str(exc)
        want = expected["refusal"]
        bad = [f"{name}: refusal {message!r} lacks {want['message_contains']!r}"
               if want["message_contains"] not in message else "",
               f"{name}: refusal {message!r} is not the published reference {want['reference_message']!r}"
               if message != want["reference_message"] else "",
               f"{name}: refusal stage {want['stage']!r} is not the corpus stage {REFUSAL_STAGE!r}"
               if want["stage"] != REFUSAL_STAGE else ""]
        return [line for line in bad if line]
    except CorpusError:
        raise

    if outcome != "ACCEPT":
        return [f"{name}: expected a refusal, accepted and canonicalised to {blob[:60]!r}"]
    bad = []
    if blob != bytes.fromhex(expected["canonical_hex"]):
        bad.append(f"{name}: canonical bytes differ from canonical_hex")
    if blob.decode("utf-8") != expected["canonical_text"]:
        bad.append(f"{name}: canonical text differs from canonical_text")
    if len(blob) != expected["octets"]:
        bad.append(f"{name}: {len(blob)} octets, expected {expected['octets']}")
    if hashlib.sha256(blob).hexdigest() != expected["sha256"]:
        bad.append(f"{name}: digest differs from the published sha256")
    return bad


def load_corpus() -> list[dict[str, Any]]:
    """The manifest's rows paired with their vectors, in manifest order, self-digests checked."""
    manifest = json.loads(_load(CONTRACT / "conformance" / "manifest.json").decode("utf-8"))
    if manifest.get("profile") != PROFILE:
        raise CorpusError(f"corpus profile is {manifest.get('profile')!r}, not {PROFILE!r}")
    rows = manifest["vectors"]
    declared = manifest.get("counts", {})
    observed = {
        "total": len(rows),
        "accept": sum(1 for r in rows if r["outcome"] == "ACCEPT"),
        "refuse": sum(1 for r in rows if r["outcome"] == "REFUSE"),
    }
    if declared != observed:
        raise CorpusError(f"manifest counts {declared} do not match its own rows {observed}")
    corpus = []
    for row in rows:
        data = _load(CONTRACT / "conformance" / row["path"])
        if hashlib.sha256(data).hexdigest() != row["sha256"]:
            raise CorpusError(f"{row['vector']}: file bytes differ from the manifest sha256")
        if len(data) != row["octets"]:
            raise CorpusError(f"{row['vector']}: {len(data)} octets, manifest says {row['octets']}")
        corpus.append(json.loads(data.decode("utf-8")))
    return corpus


def run_corpus() -> dict[str, Any]:
    """Score the whole pinned corpus. Recomputes every tally; asserts none of them."""
    corpus = load_corpus()
    failures = [line for doc in corpus for line in score_vector(doc)]
    return {
        "profile": PROFILE,
        "release": authority()["release"],
        "source_commit": authority()["source_commit"],
        "vectors": len(corpus),
        "accept": sum(1 for d in corpus if d["outcome"] == "ACCEPT"),
        "refuse": sum(1 for d in corpus if d["outcome"] == "REFUSE"),
        "readers": sorted({d["reader"] for d in corpus}),
        "failures": failures,
        "conformance_claim": "NONE",
        "note": ("Byte-identical canonicalisation of the published corpus only. Not a conformance "
                 "certificate, an admission, an approval, or evidence of production readiness."),
    }


__all__ = ["CONTRACT", "NORMALIZATION_RULES", "PROFILE", "REFUSAL_STAGE", "CorpusError",
           "authority", "load_corpus", "read_source", "run_corpus", "score_vector",
           "source_text", "verify_pinned_bytes"]
