# SPDX-License-Identifier: Apache-2.0
"""Explicit, offline OAIF edition 6 candidate consumer (GEN-WP-06/08).

This module does not participate in the historical edition-five consumer surface, production
runtime, provider negotiation or release gates: it takes no verdict, no conformance result and no
authorization from that surface, and nothing here widens it. It does read the shipped authority
record for one purpose — `authority_pin_findings` compares this module's typed pin copies against
it and refuses the Genesis path on drift, so the package holds one answer to "which OAIF revision
is this" rather than two that are free to disagree.
The caller must provision and trust the separate verifier environment. No downloads, installs,
fallback or cutover occur.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
import re
import struct
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

SPECIFICATION = "154a7585881b06a0e45547a9b7536eec277e62d3"
SPECIFICATION_TREE = "6b3383249af01d112cf28739d8de2ceb5b4786de"
VERIFIER = "e3abfa19259351655c8884bd89a5faec5eea93ac"
VERIFIER_TREE = "557aec356dd1c01445624504332113847d6e7558"
FORMAT = "oaif/6.0.0"
MAX_BYTES = 4 * 1024 * 1024
MAX_NODES = 100_000
MAX_DEPTH = 128
SAFE_INTEGER = 2**53 - 1
# Exact Git blob identities and byte lengths from the pinned upstream trees.
# Nothing from the publication-blocked specification is redistributed here.
#
# These are upstream identities read out of the pinned revision, so quoting them is permitted by
# the rule that forbids deriving an expectation from the implementation under test. What quoting
# does cost is a second copy of one pin, which is why `authority_pin_findings` below compares every
# line of this table against `authority.json` and refuses on drift: the copy is checkable, not a
# second authority. The record already pins all four spec-side paths at this very commit
# (`edition6/bundle.schema.json`, `edition6/example-leaves.json`, `edition6/release.json`,
# `edition6/genesis-zonal.json`), so the two statements must agree or one of them describes a file
# the other has never seen.
_SPEC_FILES = {
    "bundle.schema.json": ("f92a4d8bb96bdc4303cf2cd8b7002fc59bbffe8f", 60597),
    "example-leaves.json": ("d5a813ee75fc415d5b8dd8d297f649cfa0559c52", 137),
    "release.json": ("3869a4c4eac2d2e740e708253474c2d08832a4e4", 1937),
}
GENESIS_PIN = ("83e8a3d5bf16ad705ac4ff8dd81f36a819704eb9", 25288)
_VERIFIER_FILES = {
    "check.py": ("ee341da60686654e388e782991b1f1e3af814121", 7880),
    "language.py": ("406588f8845ae2b6fc146d11b36bb66b90c09144", 10066),
}
#: `VERIFIER` / `VERIFIER_TREE` / `_VERIFIER_FILES` name the separate OAIF-verification repository
#: (the conformance-checker source the caller must provision and trust), not the OAIF specification
#: repository and not the authority record this package ships. They are deliberately NOT compared
#: against the record's `files` rows: the record carries no row for that repository, so agreement
#: with it would be an unfalsifiable claim. They ARE compared against the revision the vendored
#: Edition 6 bundle itself declares (`authority.verifier_identity`, read out of the two digest-pinned
#: `edition6/` control documents), which is a checkable statement about bytes this record does pin.
#: Two repositories pinned in one module is a fact to name, not a second reader to consolidate.
#:
#: How this module's spec-side keys map onto the paths `authority.json` pins. A table rather than
#: prefix concatenation, because the correspondence is an assertion to be reviewed: if the candidate
#: ever reads a file the record does not carry, this mapping is what must be extended.
_AUTHORITY_SPEC_PATHS = {
    "bundle.schema.json": "edition6/bundle.schema.json",
    "example-leaves.json": "edition6/example-leaves.json",
    "release.json": "edition6/release.json",
}
_AUTHORITY_GENESIS_PATH = "edition6/genesis-zonal.json"
_AUTHORITY = {
    "consumer_cutover": "NOT_AUTHORIZED",
    "normative_admission": "NOT_APPROVED",
    "rights_clearance": "NOT_RECORDED",
    "release_authorization": "NOT_GRANTED",
    "independent_review": "NOT_RUN",
}


class CandidateRefusal(ValueError):
    """A stable local refusal code; never an OAIF conformance verdict."""

    def __init__(self, code: str, detail: str = ""):
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}" if detail else code)


def _require(condition: Any, code: str, detail: str = "") -> None:
    """Turn a failed predicate into a coded refusal; the only way this module says no."""
    if not condition:
        raise CandidateRefusal(code, detail)


#: Three outcomes that are routinely spoken of as one. A document can be well-formed and still
#: refused on admission; a document can be admitted by upstream's own checker and still be
#: unsupported here, because this build's authority block reads `normative_admission NOT_APPROVED`
#: and grants no runtime, transport or product qualification. Naming them apart is what stops the
#: first from being reported as the third.
PARSE_WELL_FORMED = "WELL_FORMED"
PARSE_MALFORMED = "MALFORMED"
ADMISSION_ADMITTED = "ADMITTED"
ADMISSION_REFUSED = "REFUSED"
ADMISSION_NOT_ASSESSED = "NOT_ASSESSED"
#: The only value this build may ever report on the support axis. It is a constant rather than a
#: computation on purpose: deriving it from the parse or the admission verdict is the conflation.
SUPPORT_CANDIDATE_ONLY = "CANDIDATE_ONLY"


def parse_well_formed(source: bytes) -> dict[str, Any]:
    """Outcome one, and only outcome one: are these bytes a well-formed document under the dialect?

    Reads the input through the same bounded, duplicate-refusing, non-finite-refusing parser
    :meth:`CandidateEnvironment.admit` uses, and stops there. The `format` token is deliberately NOT
    consulted: an `oaif/5.0.0` bundle is perfectly well-formed bytes whose *admission* is refused, and
    a reader that reports it as malformed loses the difference between "this is not JSON we can read"
    and "this is readable and not admitted". No verifier runs, no digest is claimed, no support
    statement is made.
    """
    try:
        document = _read_json(source)
    except CandidateRefusal as exc:
        return {"parse": PARSE_MALFORMED, "code": exc.code, "document": None}
    return {"parse": PARSE_WELL_FORMED, "code": None, "document": document}


def authority_pin_findings() -> list[str]:
    """Compare this module's typed pin copies against the shipped authority record.

    Returns one line per disagreement, and the empty list when the two statements of the pin are
    identical. Reads `authority.json` only; never reads corpus bytes, never asks the historical
    consumer for a verdict, and returns no authorization of any kind. The import is deliberately
    local: this module is import-safe with no side effects, and a test that patches `_SPEC_FILES`
    with synthetic blobs must still be able to import it, so the comparison is invoked where an
    upstream checkout is actually being consumed (`admit_genesis`) and by the guard test.

    The record is the single authority for what the vendored corpus *is*; this table is the second
    copy that the Genesis path needs because it verifies a live checkout rather than the corpus.
    Two copies of a pin are acceptable when one is checked against the other; they are not
    acceptable when they are free to disagree.
    """
    try:
        from engineering.integration.oaif import authority as _record
    except Exception as exc:  # fail closed: no record, no agreement claim
        return [f"authority record unreadable from the candidate module: {type(exc).__name__}: {exc}"]
    try:
        auth = _record.authority()
    except Exception as exc:
        return [f"authority record invalid: {type(exc).__name__}: {exc}"]
    findings: list[str] = []
    if auth.commit != SPECIFICATION:
        findings.append(f"SPECIFICATION {SPECIFICATION[:12]}... but the record pins "
                        f"{auth.commit[:12]}...")
    if auth.tree != SPECIFICATION_TREE:
        findings.append(f"SPECIFICATION_TREE {SPECIFICATION_TREE[:12]}... but the record pins "
                        f"{auth.tree[:12]}...")
    for name, relative in _AUTHORITY_SPEC_PATHS.items():
        pin = _SPEC_FILES.get(name)
        if pin is None:
            findings.append(f"{name}: no local pin to compare")
            continue
        findings.extend(_pin_against_row(auth, relative, pin))
    findings.extend(_pin_against_row(auth, _AUTHORITY_GENESIS_PATH, GENESIS_PIN))
    # The verifier leg reads the identity out of the vendored bundle instead of trusting this
    # module's typed copy: `authority.verifier_identity` re-reads two digest-pinned `edition6/`
    # documents, refuses when they disagree with each other, and refuses a bundle whose publication
    # state or format token moved. That is a statement about bytes the record pins, so it is
    # falsifiable in a way a comparison against the record's absent verifier key never could be.
    try:
        declared = _record.verifier_identity()["revision"]
    except Exception as exc:
        findings.append(f"verifier identity unreadable from the vendored bundle: "
                        f"{type(exc).__name__}: {exc}")
    else:
        if declared != VERIFIER:
            findings.append(f"VERIFIER {VERIFIER[:12]}... but the pinned edition6 bundle declares "
                            f"{str(declared)[:12]}...")
    return findings


def _pin_against_row(auth: Any, relative: str, pin: tuple[str, int]) -> list[str]:
    """One `(git blob, byte length)` copy against the record's row for `relative`."""
    try:
        row = auth.row(relative)
    except Exception as exc:
        return [f"{relative}: the authority record carries no row for it "
                f"({type(exc).__name__}); the candidate table asserts a file the record has not seen"]
    if row.git_blob != pin[0]:
        return [f"{relative}: local blob pin {pin[0][:12]}... but the record pins "
                f"{row.git_blob[:12]}..."]
    if row.size != pin[1]:
        return [f"{relative}: local length pin {pin[1]} but the record pins {row.size}"]
    return []


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    _require(len(result) == len(pairs), "DUPLICATE_KEY",
                   f"{len(pairs)} member names for {len(result)} unique keys")
    return result


def _integer(token: str) -> int:
    _require(len(token) <= 17, "UNSAFE_INTEGER",
                   f"integer literal has {len(token)} digits; expected at most 17")
    value = int(token)
    _require(abs(value) <= SAFE_INTEGER, "UNSAFE_INTEGER",
                   f"integer {value} is outside the safe range +/-{SAFE_INTEGER}")
    return value


#: A decimal significand is nonzero when at least one of its digits is. `1e-400` and `-0` are
#: told apart by this and by nothing else the module owns: both parse to a finite double, and
#: the schema admits `0` for every bounded float, so only the token carries the identity.
_NONZERO_DIGIT = re.compile(r"[1-9]")


def _float(token: str) -> float:
    value = float(token)
    _require(math.isfinite(value), "NONFINITE",
                   f"JSON number token {token} is not a finite number")
    # FINDING F-1 closed: a token with a nonzero significand that parses to exactly zero has
    # underflowed, and admitting it would silently replace "compare within a band" with an
    # exact-equality claim while leaving a digest over the projected value. Refuse, never saturate.
    if value == 0.0 and _NONZERO_DIGIT.search(token):
        raise CandidateRefusal("UNDERFLOW",
                               f"JSON number token {token} is nonzero but underflows to 0.0")
    return value


def _constant(token: str) -> Any:
    raise CandidateRefusal("NONFINITE", token)


def _limits(value: Any) -> None:
    pending = [(value, 0)]
    count = 0
    while pending:
        item, depth = pending.pop()
        count += 1
        _require(count <= MAX_NODES and depth <= MAX_DEPTH, "DOCUMENT_LIMIT",
                       f"walk passed the {MAX_NODES}-node budget or depth {MAX_DEPTH}")
        if isinstance(item, dict):
            pending.extend((key, depth + 1) for key in item)
            pending.extend((child, depth + 1) for child in item.values())
        elif isinstance(item, list):
            pending.extend((child, depth + 1) for child in item)
        elif isinstance(item, str):
            try:
                item.encode("utf-8", errors="strict")
            except UnicodeError as exc:
                raise CandidateRefusal("INVALID_UNICODE",
                                       f"a {len(item)}-character string member is not strict UTF-8;"
                                       " expected text without an unpaired surrogate") from exc


def _read_json(raw: bytes) -> dict[str, Any]:
    _require(isinstance(raw, bytes) and len(raw) <= MAX_BYTES, "DOCUMENT_LIMIT",
                   f"input is {len(raw) if isinstance(raw, bytes) else type(raw).__name__}; expected bytes up to {MAX_BYTES}")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                           parse_int=_integer, parse_float=_float, parse_constant=_constant)
    except (UnicodeError, json.JSONDecodeError, RecursionError, OverflowError) as exc:
        raise CandidateRefusal("INVALID_JSON",
                               f"{len(raw)} bytes are not one strict JSON object ({type(exc).__name__});"
                               " expected a single object, no NaN/Infinity, no duplicate member") from exc
    _require(isinstance(value, dict), "DOCUMENT_OBJECT",
                   f"top-level JSON value is {type(value).__name__}; expected an object")
    _limits(value)
    return value


def _read_file(path: Path, limit: int) -> bytes:
    try:
        with path.open("rb") as stream:
            raw = stream.read(limit + 1)
    except OSError as exc:
        raise CandidateRefusal("ARTIFACT_UNAVAILABLE", str(path)) from exc
    _require(len(raw) <= limit, "ARTIFACT_LIMIT", str(path))
    return raw


def _pin_bytes(path: Path, pin: tuple[str, int]) -> bytes:
    oid, size = pin
    raw = _read_file(path, size)
    # Git blob identity includes the object type and byte count.
    actual = hashlib.sha1(f"blob {len(raw)}\0".encode("ascii") + raw).hexdigest()
    _require(len(raw) == size and actual == oid, "PIN_MISMATCH", path.name)
    return raw


def _check_checkout(directory: Path, commit: str, tree: str) -> None:
    """The demonstration consumes only the pinned main-derived checkout, not a loose file set."""
    try:
        directory = Path(directory).resolve(strict=True)
        result = subprocess.run(
            ["git", "-C", str(directory), "rev-parse", "--show-toplevel", "HEAD", "HEAD^{tree}"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, timeout=10, check=True,
        ).stdout.splitlines()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise CandidateRefusal("CHECKOUT_UNAVAILABLE",
                               f"inspecting {directory} failed with {type(exc).__name__}; expected a readable checkout of the pinned specification revision") from exc
    _require(len(result) == 3 and directory == Path(result[0]).resolve() / "edition6"
             and result[1:] == [commit, tree], "MAIN_REVISION_MISMATCH")


def _digest(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


# Executed only in the explicitly provisioned interpreter. The two imported
# upstream source files and the schema/catalogue are copied from verified bytes
# into an ephemeral directory. The subprocess is not a security sandbox.
_WORKER = r"""
import base64
import importlib.metadata
import json
import pathlib
import re
import sys

def emit(value):
    print(json.dumps(value, separators=(",", ":"), ensure_ascii=True))

try:
    if (importlib.metadata.version("jsonschema") != "4.23.0"
            or importlib.metadata.version("rfc8785") != "0.1.4"):
        emit({"error": "VERIFIER_DEPENDENCY_PIN"})
        sys.exit(0)
    root = pathlib.Path(sys.argv[1])
    sys.path.insert(0, str(root))
    import check
    import rfc8785
    from jsonschema import Draft202012Validator
    spec = check.read(root / "bundle.schema.json")
    Draft202012Validator.check_schema(spec)
    schema = Draft202012Validator(spec)
    catalogue = check.read(root / "example-leaves.json")
    bundle = json.loads(sys.stdin.buffer.read(), object_pairs_hook=check.unique)
    canonical_bundle = rfc8785.dumps(bundle)
    digest = check.validate(bundle, schema, catalogue)
    contract = rfc8785.dumps(bundle["contract"])
    emit({"bundle": base64.b64encode(canonical_bundle).decode("ascii"),
          "contract": base64.b64encode(contract).decode("ascii"),
          "digest": digest})
except (ImportError, importlib.metadata.PackageNotFoundError):
    emit({"error": "VERIFIER_DEPENDENCY_UNAVAILABLE"})
except ValueError as exc:
    code = str(exc)
    emit({"error": code if re.fullmatch(r"[A-Z][A-Z0-9_]{0,80}", code)
          else "SEMANTIC_REFUSAL"})
except Exception:
    emit({"error": "VERIFIER_FAILURE"})
"""


@dataclass(frozen=True)
class CandidateEnvironment:
    """Trusted, separately provisioned OAIF and verifier edition6 directories.

    interpreter is an absolute path to the dedicated verifier Python executable
    with the upstream verifier's own dependency pins installed. It must not be a
    path selected by an untrusted bundle. No interpreter or code is fetched.
    """

    specification_dir: Path
    verifier_dir: Path
    interpreter: Path
    timeout_seconds: int = 30

    def _artifacts(self) -> dict[str, bytes]:
        artifacts = {
            name: _pin_bytes(Path(self.specification_dir) / name, pin)
            for name, pin in _SPEC_FILES.items()
        }
        artifacts.update({
            name: _pin_bytes(Path(self.verifier_dir) / name, pin)
            for name, pin in _VERIFIER_FILES.items()
        })
        release = _read_json(artifacts["release.json"])
        _require(release.get("format") == FORMAT
                 and release.get("publication") == "blocked"
                 and release.get("decisions") == {
                     "independentReview": "pending", "rights": "pending", "owner": "pending"}
                 and release.get("dependencies", {}).get("verifier") == VERIFIER,
                 "AUTHORITY_DRIFT",
                 "release.json format, publication, decisions and dependencies.verifier must equal the pinned authority")
        return artifacts

    def admit(self, source: bytes) -> CandidateBundle:
        """Strict JSON, pinned structural/semantic admission, canonical identities."""
        doc = _read_json(source)
        _require(doc.get("format") == FORMAT, "EDITION_REFUSED",
                 f"bundle.format is {doc.get('format')!r}; expected {FORMAT!r}")
        interpreter = Path(self.interpreter)
        _require(interpreter.is_absolute() and interpreter.is_file(), "VERIFIER_INTERPRETER",
                 f"interpreter path {interpreter} is not an absolute existing file")
        _require(type(self.timeout_seconds) is int and 1 <= self.timeout_seconds <= 120,
                 "VERIFIER_TIMEOUT_CONFIGURATION",
                 f"timeout_seconds is {self.timeout_seconds!r}; expected an int in 1..120")
        artifacts = self._artifacts()
        # Copy exact verified artifacts, not arbitrary modules from either checkout.
        with tempfile.TemporaryDirectory(prefix="zarc-oaif6-") as directory:
            root = Path(directory)
            for name, raw in artifacts.items():
                (root / name).write_bytes(raw)
            # Do not pass application credentials or PYTHONPATH to the verifier.
            env = {name: os.environ[name] for name in ("SYSTEMROOT", "WINDIR", "TMP", "TEMP")
                   if name in os.environ}
            try:
                result = subprocess.run(
                    [str(interpreter), "-I", "-B", "-c", _WORKER, str(root)],
                    input=source, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    cwd=root, env=env, timeout=self.timeout_seconds, check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise CandidateRefusal("VERIFIER_TIMEOUT",
                                       f"the verifier exceeded its {self.timeout_seconds}s budget; expected it to finish within the bound") from exc
            except OSError as exc:
                raise CandidateRefusal("VERIFIER_UNAVAILABLE",
                                       f"starting the verifier failed with {type(exc).__name__}; expected an executable at the pinned verifier checkout") from exc
        _require(result.returncode == 0, "VERIFIER_FAILURE",
                 f"verifier returncode is {result.returncode}; expected 0")
        _require(len(result.stdout) <= 12 * MAX_BYTES, "VERIFIER_OUTPUT_LIMIT",
                 f"verifier stdout is {len(result.stdout)} bytes; expected at most {12 * MAX_BYTES}")
        try:
            response = json.loads(result.stdout, object_pairs_hook=_pairs)
            _require(isinstance(response, dict), "VERIFIER_OUTPUT",
                 f"verifier response is {type(response).__name__}; expected a JSON object")
            if "error" in response:
                error = response["error"]
                _require(isinstance(error, str) and re.fullmatch(r"[A-Z][A-Z0-9_]{0,80}", error),
                         "VERIFIER_OUTPUT",
                         f"response.error is {error!r}; expected an uppercase refusal code")
                raise CandidateRefusal(error)
            _require(set(response) == {"bundle", "contract", "digest"}, "VERIFIER_OUTPUT",
                 f"response keys are {sorted(response)}; expected bundle, contract and digest")
            bundle_bytes = base64.b64decode(response["bundle"], validate=True)
            contract_bytes = base64.b64decode(response["contract"], validate=True)
        except (TypeError, KeyError, UnicodeError, json.JSONDecodeError) as exc:
            raise CandidateRefusal("VERIFIER_OUTPUT",
                                   f"the verifier reply fields are not readable base64 JSON ({type(exc).__name__}); expected bundle, contract and digest members") from exc
        except ValueError as exc:
            if isinstance(exc, CandidateRefusal):
                raise
            raise CandidateRefusal("VERIFIER_OUTPUT",
                                   f"the verifier reply payload is not strict JSON or base64 ({type(exc).__name__}); expected finite numbers and strict base64") from exc
        _require(_read_json(bundle_bytes) == doc
                 and _read_json(contract_bytes) == doc.get("contract")
                 and _digest(bundle_bytes) == response["digest"], "CANONICAL_MISMATCH",
                 "the verifier bundle, contract and digest must reproduce the admitted document canonically")
        # Recheck normalized mapping identity after upstream admission. In
        # particular, decimal frame selectors must not be aliases by padding.
        selectors = set()
        for row in doc.get("mapping", []):
            _require(isinstance(row, dict) and all(isinstance(row.get(k), str)
                     for k in ("target", "edition", "selector")), "MAPPING_INVALID",
                     "mapping rows require string target, edition and selector")
            key = (row["target"], row["edition"], _selector(row["target"], row["selector"]))
            _require(key not in selectors, "COLLISION",
                       f"mapping target={row['target']} edition={row['edition']} selector={key} repeats a row")
            selectors.add(key)
        return CandidateBundle(bundle_bytes, contract_bytes, _digest(source))

    def admit_file(self, path: Path) -> CandidateBundle:
        return self.admit(_read_file(Path(path), MAX_BYTES))

    def assess(self, source: bytes) -> dict[str, Any]:
        """Report the three outcomes separately, and refuse to let one stand for another.

        `parse` is answered from the bytes. `admission` is answered by the pinned verifier over the
        pinned artifacts, and is `NOT_ASSESSED` when the bytes never parsed — running a checker over
        input this module cannot read would produce a verdict about the checker. `runtime_support` is
        the constant :data:`SUPPORT_CANDIDATE_ONLY` on every path, including the admitted one, because
        it is a fact about this build's authority rather than a conclusion about the document: the
        record this package ships says `normative_admission NOT_APPROVED`. A caller that reads an
        admitted bundle as a supported one has skipped the only field that says otherwise.
        """
        outcome = parse_well_formed(source)
        if outcome["parse"] == PARSE_MALFORMED:
            outcome.update({"admission": ADMISSION_NOT_ASSESSED, "admission_code": outcome["code"],
                            "digest": None})
        else:
            try:
                bundle = self.admit(source)
            except CandidateRefusal as exc:
                outcome.update({"admission": ADMISSION_REFUSED, "admission_code": exc.code,
                                "digest": None})
            else:
                outcome.update({"admission": ADMISSION_ADMITTED, "admission_code": None,
                                "digest": bundle.source_digest,
                                "bundle_digest": bundle.bundle_digest,
                                "contract_digest": bundle.contract_digest})
        outcome["runtime_support"] = SUPPORT_CANDIDATE_ONLY
        outcome["authority"] = dict(_AUTHORITY)
        outcome.pop("document")
        return outcome

    def admit_genesis(self) -> CandidateBundle:
        """No relabelled edition-five input or alternate Genesis artifact is admitted."""
        drift = authority_pin_findings()
        _require(not drift, "AUTHORITY_DRIFT",
                 "this module's typed pin table disagrees with authority.json: "
                 + "; ".join(drift))
        def identity():
            _check_checkout(self.specification_dir, SPECIFICATION, SPECIFICATION_TREE)
            _check_checkout(self.verifier_dir, VERIFIER, VERIFIER_TREE)
        identity()
        raw = _pin_bytes(Path(self.specification_dir) / "genesis-zonal.json", GENESIS_PIN)
        admitted = self.admit(raw)
        identity()
        return admitted


@dataclass(frozen=True)
class CandidateBundle:
    """Immutable admitted canonical bytes; this is not an authorization token."""

    canonical_bundle: bytes
    canonical_contract: bytes
    source_digest: str

    @property
    def bundle_digest(self) -> str:
        return _digest(self.canonical_bundle)

    @property
    def contract_digest(self) -> str:
        return _digest(self.canonical_contract)

    def document(self) -> dict[str, Any]:
        return _read_json(self.canonical_bundle)

    def contract(self) -> dict[str, Any]:
        return _read_json(self.canonical_contract)

    def summary(self) -> dict[str, Any]:
        doc = self.document()
        contract = doc["contract"]
        return {
            "status": "CANDIDATE_ADMITTED",
            "format": FORMAT,
            "specification": SPECIFICATION,
            "specification_tree": SPECIFICATION_TREE,
            "verifier": VERIFIER,
            "verifier_tree": VERIFIER_TREE,
            "source_digest": self.source_digest,
            "bundle_digest": self.bundle_digest,
            "contract_digest": self.contract_digest,
            "contract_id": contract["id"],
            "contract_version": contract["version"],
            "profiles": list(dict.fromkeys(["core", *doc.get("profiles", [])])),
            "members": len(contract["members"]),
            "authority": dict(_AUTHORITY),
            "limitations": [
                "Pinned upstream declaration admission, not independent conformance.",
                "No native binding, transport, deployment or provider authentication.",
            ],
        }

    def member(self, name: str) -> dict[str, Any]:
        for member in self.contract()["members"]:
            if member["name"] == name:
                return member
        raise CandidateRefusal("UNKNOWN_MEMBER", name)

    def _types(self) -> dict[str, dict[str, Any]]:
        return {"@" + row["name"]: row for row in self.contract().get("types", [])}

    def validate_value(self, type_name: str, value: Any) -> None:
        """Validate caller-native typed values, not an OAIF wire encoding.

        Integer values are Python ints (including full 64-bit range). Bytes and
        opaque values are bytes. Fixed values are raw storage integers. Variants
        are a one-key dict, tensors are flat lists in declared layout, maps are
        dicts with typed keys. No coercion or implicit unit conversion is made.
        """
        _validate_value(self._types(), type_name, value, [MAX_NODES], 0)

    def validate_member_value(self, name: str, value: Any, *,
                              purpose: str, quality: str | None = None) -> None:
        member = self.member(name)
        kind, access = member["kind"], member["access"]
        allowed = (
            (kind == "property" and purpose == "read" and access in ("read", "read-write"))
            or (kind == "property" and purpose == "write" and access in ("write", "read-write"))
            or (kind in ("event", "stream") and purpose == "payload")
            or (kind == "operation" and purpose == "result")
        )
        _require(allowed, "MEMBER_ACCESS", name)
        if "quality" in member and purpose in ("read", "payload", "result"):
            _require(quality in member["quality"], "QUALITY", name)
        elif quality is not None:
            _require(quality in member.get("quality", []), "QUALITY", name)
        self.validate_value(member["type"], value)
        if "range" in member:
            lo, hi = map(Decimal, member["range"])
            number = Decimal(str(value))
            _require(lo <= number <= hi, "RANGE", name)

    def validate_call(self, name: str, fields: dict[str, Any], *, phase: str = "inputs") -> None:
        """Check exact declared operation inputs or error fields."""
        member = self.member(name)
        _require(member["kind"] == "operation" and phase in ("inputs", "errors"),
                 "CALL_SIGNATURE", name)
        _require(phase != "errors" or member["call"]["mode"] != "oneway", "ONEWAY", name)
        _fields(self._types(), member["call"][phase], fields, [MAX_NODES], 0)

    def mapping(self, target: str, edition: str, selector: str, *,
                inverse: bool = False) -> dict[str, Any]:
        """Resolve only a mapping present in this admitted bundle.

        This yields metadata for a future binding, never transport authority.
        """
        if inverse:
            _require(target in ("VSS", "KUKSA") and selector == "Vehicle.Speed",
                     "INVERSE_REFUSED",
                     f"inverse lookup accepts VSS/KUKSA Vehicle.Speed, got target={target!r} selector={selector!r}")
        key = _selector(target, selector)
        matches = [row for row in self.document().get("mapping", [])
                   if row["target"] == target and row["edition"] == edition
                   and _selector(row["target"], row["selector"]) == key]
        _require(len(matches) == 1, "MAPPING_UNRESOLVED",
                 f"{len(matches)} rows match target={target!r} edition={edition!r} selector={key!r}; expected 1")
        return {**matches[0], "direction": "inverse"} if inverse else matches[0]

    def compare(self, successor: CandidateBundle) -> dict[str, Any]:
        """Old-consumer direction; changed side sections require reassessment."""
        old, new = self.document(), successor.document()
        a, b = old["contract"], new["contract"]
        _require(a["id"] == b["id"], "IDENTITY",
                 f"successor contract.id is {b['id']!r}, predecessor is {a['id']!r}; expected the same id")
        after = {row["name"]: row for row in b["members"]}
        changed = sorted(row["name"] for row in a["members"] if after.get(row["name"]) != row)
        types_changed = a.get("types", []) != b.get("types", [])
        side = sorted(key for key in (old.keys() | new.keys()) - {"format", "contract"}
                      if old.get(key) != new.get(key))
        return {
            "member_compatibility": "BREAKING" if changed or types_changed else "COMPATIBLE",
            "changed_or_removed_members": changed,
            "added_members": sorted(after.keys() - {row["name"] for row in a["members"]}),
            "types_changed": types_changed,
            "side_sections_changed": side,
            "reassessment_required": bool(side or changed or types_changed),
            "old_contract_digest": self.contract_digest,
            "new_contract_digest": successor.contract_digest,
            "authority": dict(_AUTHORITY),
        }

    def _fixed_definition(self, type_name: str) -> dict[str, Any]:
        definition = self._types().get(type_name, {})
        _require(definition.get("kind") == "fixed", "FIXED_TYPE", type_name)
        _require(all(type(definition.get(k)) is int for k in ("numerator", "denominator", "offset"))
                 and definition["numerator"] != 0 and definition["denominator"] > 0,
                 "FIXED_TYPE", "fixed-point scale and offset must be exact integers")
        return definition

    def fixed_physical(self, type_name: str, raw: int) -> Fraction:
        definition = self._fixed_definition(type_name)
        self.validate_value(type_name, raw)
        return (Fraction(raw * definition["numerator"], definition["denominator"])
                + Fraction(definition["offset"]))

    def fixed_raw(self, type_name: str, physical: Fraction | Decimal | int) -> int:
        definition = self._fixed_definition(type_name)
        _require(isinstance(physical, (Fraction, Decimal, int)) and type(physical) is not bool,
                 "FIXED_VALUE",
                 f"physical value is {type(physical).__name__}; expected int, Decimal or Fraction, not bool")
        try:
            value = ((Fraction(physical) - definition["offset"]) * definition["denominator"]
                     / definition["numerator"])
        except (ValueError, OverflowError) as exc:
            raise CandidateRefusal("FIXED_VALUE",
                                   f"scaling this {type(physical).__name__} physical value with the {type_name!r} fixed ratio failed with {type(exc).__name__}; expected a finite value the ratio can represent") from exc
        mode = definition["rounding"]
        if mode == "reject":
            _require(value.denominator == 1, "FIXED_FRACTION",
                       f"raw conversion has denominator {value.denominator}; rounding 'reject' expects an integer")
            raw = value.numerator
        elif mode == "floor":
            raw = math.floor(value)
        else:
            raw = round(value)
        self.validate_value(type_name, raw)
        return raw

    def encode_scalar(self, name: str, value: Any, *, purpose: str,
                      quality: str | None = None) -> bytes:
        """Explicit scalar wire subset, no framing, padding or transport."""
        self.validate_member_value(name, value, purpose=purpose, quality=quality)
        member = self.member(name)
        codec = self._scalar_codec(member)
        try:
            raw = codec.pack(float(value) if member["type"] in _FLOAT_MAX else value)
            # Check the representable value as well, including post-rounding range.
            self.validate_member_value(name, codec.unpack(raw)[0], purpose=purpose, quality=quality)
        except (struct.error, OverflowError) as exc:
            raise CandidateRefusal("WIRE_VALUE", name) from exc
        return raw

    def decode_scalar(self, name: str, raw: bytes, *, purpose: str,
                      quality: str | None = None) -> Any:
        member = self.member(name)
        codec = self._scalar_codec(member)
        _require(type(raw) is bytes and len(raw) == codec.size, "WIRE_SIZE", name)
        if member["type"] == "bool":
            _require(raw in (b"\x00", b"\x01"), "WIRE_BOOL", name)
        value = codec.unpack(raw)[0]
        self.validate_member_value(name, value, purpose=purpose, quality=quality)
        return value

    def _scalar_codec(self, member: dict[str, Any]) -> struct.Struct:
        type_name = member["type"]
        definition = self._types().get(type_name, {})
        if definition.get("kind") == "fixed":
            storage = definition["storage"]
        elif definition.get("kind") in ("enum", "flags"):
            storage = "uint" + str(definition["bits"])
        else:
            storage = type_name
        wire = member.get("wire")
        _require(wire is not None and storage in _SCALARS, "WIRE_UNSUPPORTED", member["name"])
        codec = struct.Struct(("<" if wire["order"] == "little" else ">") + _SCALARS[storage])
        _require(codec.size <= wire["maxBytes"], "WIRE_SIZE", member["name"])
        return codec


_SCALARS = {
    "bool": "?", "int8": "b", "uint8": "B", "int16": "h", "uint16": "H",
    "int32": "i", "uint32": "I", "int64": "q", "uint64": "Q",
    "float16": "e", "float32": "f", "float64": "d", "timestamp": "q", "duration": "q",
}
_FLOAT_MAX = {
    "float16": Decimal("65504"),
    "float32": Decimal("3.402823466e38"),
    "float64": Decimal("1.7976931348623157e308"),
}


def _selector(target: str, selector: str) -> str:
    if target in ("CAN", "CAN FD", "LIN", "DBC"):
        parts = selector.split(":")
        _require(len(parts) == 3 and all(re.fullmatch(r"[0-9]+", p) for p in parts),
                 "SELECTOR",
                 f"selector {selector!r} has {len(parts)} parts; expected frame:bit:width as 3 numeric parts")
        return ":".join(part.lstrip("0") or "0" for part in parts)
    return selector


def _fields(types: dict[str, Any], fields: list[dict[str, Any]],
            value: Any, budget: list[int], depth: int) -> None:
    _require(type(value) is dict, "RECORD_VALUE",
           f"record value is {type(value).__name__}; expected an object of declared field names")
    declared = {field["name"]: field for field in fields}
    _require(value.keys() <= declared.keys()
             and all(field["optional"] or field["name"] in value for field in fields),
             "RECORD_FIELDS",
             f"record keys {sorted(value)} are not a subset of {sorted(declared)} with every required field")
    for name, child in value.items():
        _validate_value(types, declared[name]["type"], child, budget, depth + 1)


def _validate_value(types: dict[str, Any], name: str, value: Any,
                    budget: list[int], depth: int) -> None:
    budget[0] -= 1
    _require(budget[0] >= 0 and depth <= MAX_DEPTH, "VALUE_LIMIT",
           f"node budget left {budget[0]} at depth {depth}; expected budget >= 0 and depth <= {MAX_DEPTH}")
    if name == "void":
        _require(value is None, "VOID_VALUE",
                 f"void field holds {value!r}; expected null")
    elif name == "bool":
        _require(type(value) is bool, "BOOL_VALUE",
                 f"bool field holds {type(value).__name__}; expected true or false")
    elif name in ("timestamp", "duration") or re.fullmatch(r"u?int(8|16|32|64)", name):
        bits = 64 if name in ("timestamp", "duration") else int(re.search(r"[0-9]+", name)[0])
        signed = not name.startswith("uint")
        top = 2**(bits - int(signed))
        _require(type(value) is int and (-top if signed else 0) <= value < top, "INTEGER_VALUE",
                 f"{name} value is {type(value).__name__}; expected an int in {(-top if signed else 0)}..{top - 1}")
    elif name in _FLOAT_MAX:
        _require(type(value) in (float, int, Decimal) and not isinstance(value, bool),
                 "FLOAT_VALUE",
                 f"{name} value is {type(value).__name__}; expected float, int or Decimal")
        _require(not isinstance(value, Decimal) or value.is_finite(), "FLOAT_VALUE",
                 f"{name} Decimal value is not finite; expected a finite Decimal")
        _require(type(value) is not float or math.isfinite(value), "FLOAT_VALUE",
                 f"{name} float value is not finite; expected a finite float")
        # Bound integers before string conversion (Python's integer digit limit).
        _require(type(value) is not int or value.bit_length() <= 1024, "FLOAT_VALUE",
                 f"{name} integer has {value.bit_length() if type(value) is int else 0} bits; expected <= 1024")
        _require(abs(Decimal(str(value))) <= _FLOAT_MAX[name], "FLOAT_VALUE",
                 f"{name} magnitude exceeds +/-{_FLOAT_MAX[name]}")
    elif name == "string":
        _require(type(value) is str and len(value) <= MAX_BYTES, "STRING_VALUE",
                 f"string is {type(value).__name__} of {len(value) if isinstance(value, str) else 0} characters; expected a str up to {MAX_BYTES}")
        try:
            _require(len(value.encode("utf-8")) <= MAX_BYTES, "VALUE_LIMIT",
                       f"string encodes to more than the {MAX_BYTES}-byte document bound")
        except UnicodeError as exc:
            raise CandidateRefusal("INVALID_UNICODE",
                                   f"a {len(value)}-character {name} value is not strict UTF-8; expected text without an unpaired surrogate") from exc
    elif name == "bytes":
        _require(type(value) is bytes and len(value) <= MAX_BYTES, "BYTES_VALUE",
                 f"bytes value is {type(value).__name__}; expected bytes up to {MAX_BYTES}")
    else:
        _require(name in types, "UNKNOWN_TYPE", name)
        definition = types[name]
        kind = definition["kind"]

        def child(type_name: str, item: Any) -> None:
            _validate_value(types, type_name, item, budget, depth + 1)

        if kind == "record":
            _fields(types, definition["fields"], value, budget, depth)
        elif kind == "variant":
            _require(type(value) is dict and len(value) == 1, "VARIANT_VALUE",
                 f"variant value is {type(value).__name__}; expected an object with exactly one tag key")
            tag, item = next(iter(value.items()))
            fields = {field["name"]: field["type"] for field in definition["fields"]}
            _require(tag in fields, "VARIANT_TAG",
                       f"variant tag {tag!r} is not declared for {name}; expected one of {sorted(fields)}")
            child(fields[tag], item)
        elif kind in ("enum", "flags"):
            child("uint" + str(definition["bits"]), value)
            codes = {symbol["value"] for symbol in definition["symbols"]}
            _require(value in codes if kind == "enum" else value & ~sum(codes) == 0,
                     "SYMBOL_VALUE",
                     f"{kind} code {value!r} is not one of the declared symbol values")
        elif kind == "fixed":
            child(definition["storage"], value)
        elif kind == "optional":
            if value is not None:
                child(definition["element"], value)
        elif kind in ("array", "sequence", "tensor"):
            _require(type(value) is list, "SEQUENCE_VALUE",
                       f"sequence value is {type(value).__name__}; expected a list")
            bound = math.prod(definition["shape"]) if kind == "tensor" else definition["bound"]
            _require(len(value) <= bound if kind == "sequence" else len(value) == bound,
                     "SEQUENCE_BOUND",
                     f"{kind} length {len(value) if isinstance(value, list) else 0} does not satisfy the bound {bound}")
            _require(len(value) <= budget[0], "VALUE_LIMIT",
                       f"sequence of {len(value)} items exceeds the remaining node budget {budget[0]}")
            for item in value:
                child(definition["element"], item)
        elif kind == "map":
            _require(type(value) is dict and len(value) <= definition["bound"], "MAP_BOUND",
                       f"map value is {type(value).__name__}; expected an object of at most {definition['bound']} entries")
            _require(2 * len(value) <= budget[0], "VALUE_LIMIT",
                       f"map of {len(value)} entries exceeds the remaining node budget {budget[0]}")
            for key, item in value.items():
                child(definition["key"], key)
                child(definition["value"], item)
        elif kind == "opaque":
            child("bytes", value)
            _require(len(value) <= definition["bound"], "OPAQUE_BOUND",
                       f"opaque value is {len(value)} bytes; expected at most {definition['bound']} bytes")
        else:
            raise CandidateRefusal("TYPE_UNSUPPORTED", kind)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=__name__, description=__doc__)
    parser.add_argument("--specification-dir", type=Path, required=True)
    parser.add_argument("--verifier-dir", type=Path, required=True)
    parser.add_argument("--interpreter", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("bundle", type=Path, nargs="?")
    parser.add_argument("--genesis", action="store_true", help="admit the exact Genesis main declaration")
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args(argv)
    if args.genesis == (args.bundle is not None) or (args.genesis and args.compare):
        parser.error("select either --genesis or a bundle path; no comparison in Genesis mode")
    environment = CandidateEnvironment(args.specification_dir, args.verifier_dir,
                                       args.interpreter, args.timeout)
    try:
        bundle = environment.admit_genesis() if args.genesis else environment.admit_file(args.bundle)
        output = bundle.summary()
        if args.genesis:
            output["scope"] = "GENESIS_MAIN_DECLARATION_ADMISSION_ONLY"
            output["node_ids"] = sorted(node["id"] for node in bundle.document()["node"])
        if args.compare:
            output["comparison"] = bundle.compare(environment.admit_file(args.compare))
        print(json.dumps(output, indent=2, sort_keys=True))
    except CandidateRefusal as exc:
        print(json.dumps({"status": "REFUSED", "code": exc.code, "detail": exc.detail,
                          "format": FORMAT, "authority": dict(_AUTHORITY)}, sort_keys=True))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
