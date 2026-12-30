# SPDX-License-Identifier: Apache-2.0
"""Unit tests for the isolated OAIF edition 6 CANDIDATE module (GEN-WP-06/08).

Scope and honesty statement
---------------------------
These are in-process unit tests over `engineering.integration.oaif.edition6_candidate`.
They need no OAIF checkout, no network, no install, and no interpreter other than the one
running the tests. They prove refusal behaviour and internal consistency only.

Nothing here is evidence of OAIF conformance, of native or hosted execution, or of any
adoption of OAIF 6.0.0. The upstream record measured on 2026-12-28 says the opposite of
adoption: OAIF `main` carries `edition6/release.json` with `"publication": "blocked"` and
`governance/release-gates.json` still records candidate_version 5.0.0. The module is also
referenced by no other file under `src/` (asserted as a tripwire below), so none of this is
evidence that any caller executes it.

Declared test seams
-------------------
Two seams are used, only where the real thing cannot exist inside this repository:

1. `mock.patch.dict` on the module's `_SPEC_FILES` / `_VERIFIER_FILES` pin tables. Those
   tables pin git blob identities of files from a publication-blocked upstream specification
   that ZARC deliberately does not redistribute, so no test can produce matching bytes. The
   tables are reference data; the verifier `_pin_bytes` (including its SHA-1 blob
   recomputation) is the module's own code and runs unchanged, PIN_MISMATCH included.
2. `mock.patch.object` on the module's `subprocess` name, to feed it verifier answers. The
   substitution only carries the documented stdout shape
   (`{"bundle": b64, "contract": b64, "digest": "sha256:.."}` or `{"error": CODE}`); each
   assertion below concerns how the module treats that shape. The real `_WORKER` source is
   untouched and `test_real_worker_refuses_when_dependency_pins_are_unmet` runs it in a real
   subprocess.

Independent expectations come from three places only, per the lane rules: the module's own
documented contract, structural/algebraic invariants (round-trip stability, idempotence,
monotonicity, alias equivalence, copy isolation, set equality against hand-written fixtures),
and refusal paths. Four `expectedFailure` canaries mark measured defects (DEFECT-1 to DEFECT-4
in `GEN-TEST-B.md`: see `Edition6DefectTests`, `MappingAndCompareTests` and
`VerifierResponseTests`); they are not pass claims and the module was not modified for them.
"""
import ast
import base64
import copy
import hashlib
import io
import json
import os
import pathlib
import re
import struct
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from fractions import Fraction
from unittest import mock

from engineering.integration.oaif import edition6_candidate as ed

ROOT = pathlib.Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "engineering" / "integration" / "oaif" / "edition6_candidate.py"

TOKEN = re.compile(r"[A-Z][A-Z0-9_]{2,}")
# Affirmative status words. If the module ever starts emitting one as a bare value, these
# tests fail: that is the point. Hand-written here, not derived from the implementation.
AFFIRMATIVE_WORDS = (
    "CONFORMANT", "CONFORMING", "ADOPTED", "ADOPTION", "RELEASED", "APPROVED", "APPROVAL",
    "AUTHORIZED", "AUTHORISED", "AUTHORIZATION", "CERTIFIED", "QUALIFIED", "GRANTED",
    "VERIFIED", "SIGNED", "SIGNOFF", "CUTOVER",
)
AFFIRMATIVE_SINGLE_WORDS = {
    "GRANTED", "APPROVED", "AUTHORIZED", "AUTHORISED", "CLEARED", "DONE", "RUN", "PASSED",
    "YES", "TRUE", "ADOPTED", "RELEASED", "CONFORMANT", "VERIFIED", "NATIVE_VERIFIED",
    "HOSTED_VERIFIED",
}


def git_blob_id(content: bytes) -> str:
    """Reference git blob identity, computed here so the module's check stays independent."""
    return hashlib.sha1(b"blob %d\0" % len(content) + content).hexdigest()


def sha256_digest(content: bytes) -> str:
    return "sha256:" + hashlib.sha256(content).hexdigest()


def assert_no_affirmative_claim(case, payload):
    """No bare affirmative status word may appear anywhere in a report the module emits."""
    dumped = json.dumps(payload)
    for word in AFFIRMATIVE_WORDS:
        case.assertIsNone(
            re.search(rf"(?<![A-Z_]){word}(?![A-Z_])", dumped.upper()),
            f"report asserts {word}: {dumped[:200]}")


def refuse(fn, *args, **kwargs):
    """Return the refusal code of a call, asserting the code is a stable token. None if it
    did not refuse; exceptions other than CandidateRefusal propagate (they are not refusals)."""
    try:
        fn(*args, **kwargs)
    except ed.CandidateRefusal as exc:
        assert TOKEN.fullmatch(exc.code), f"refusal code {exc.code!r} is not a stable token"
        return exc.code
    return None


def release_json(**overrides):
    """The edition-6 declaration the module's own gate demands: blocked publication."""
    doc = {
        "format": "oaif/6.0.0",
        "publication": "blocked",
        "decisions": {"independentReview": "pending", "rights": "pending", "owner": "pending"},
        # Upstream identity, not the module's constant: read from zarc-labs/OAIF main 154a75858
        # (`git show origin/main:edition6/release.json`), whose own record still says
        # publication "blocked". PR #1752 re-pinned the candidate to 8db91c4f0 and this fixture
        # had to move with it; the 154a75858 re-key does NOT move it, because that file is
        # byte-identical across the window (blob 3869a4c4), which is itself what the guard below
        # would catch if upstream ever changed it. A stale dependency identity trips the module's
        # AUTHORITY_DRIFT gate before any VerifierResponse case reaches its own assertion.
        "dependencies": {"verifier": "e3abfa19259351655c8884bd89a5faec5eea93ac"},
    }
    doc.update(overrides)
    return json.dumps(doc).encode("utf-8")


class Checkout:
    """Synthetic stand-in for the two separately provisioned upstream directories.

    Only the artifact bytes are synthetic. `_pin_bytes`, `_read_json` and the AUTHORITY_DRIFT
    policy inside `_artifacts` are the module's own code.
    """

    def __init__(self, parent: pathlib.Path, name: str = "checkout", release: bytes | None = None):
        root = parent / name
        self.spec = root / "specification"
        self.verifier = root / "verifier"
        self.spec.mkdir(parents=True, exist_ok=True)
        self.verifier.mkdir(parents=True, exist_ok=True)
        files = {
            "bundle.schema.json": b'{"type": "object"}',
            "example-leaves.json": b"[]",
            "release.json": release if release is not None else release_json(),
            "check.py": b"UNIQUE = 1\n",
            "language.py": b"LANG = 1\n",
        }
        self.spec_pins, self.verifier_pins = {}, {}
        for filename, content in files.items():
            target = ((self.verifier if filename in ("check.py", "language.py") else self.spec)
                      / filename)
            target.write_bytes(content)
            pin = (git_blob_id(content), len(content))
            ((self.verifier_pins if filename in ("check.py", "language.py")
              else self.spec_pins))[filename] = pin

    def patchers(self):
        return (mock.patch.dict(ed._SPEC_FILES, self.spec_pins, clear=True),
                mock.patch.dict(ed._VERIFIER_FILES, self.verifier_pins, clear=True))

    def environment(self, interpreter=None, timeout=30):
        return ed.CandidateEnvironment(
            self.spec, self.verifier,
            pathlib.Path(sys.executable if interpreter is None else str(interpreter)), timeout)


# --------------------------------------------------------------------------
# Fixture: the admitted-bundle shape the module documents. Written by hand.
# --------------------------------------------------------------------------
def contract_document():
    types = [
        {"name": "speed", "kind": "fixed", "storage": "int16", "numerator": 1,
         "denominator": 10, "offset": 0, "rounding": "reject"},
        {"name": "temp", "kind": "fixed", "storage": "int8", "numerator": 1,
         "denominator": 4, "offset": -40, "rounding": "floor"},
        {"name": "near", "kind": "fixed", "storage": "int16", "numerator": 3,
         "denominator": 2, "offset": 1, "rounding": "nearest"},
        {"name": "lossy", "kind": "fixed", "storage": "int16", "numerator": 1,
         "denominator": 10, "offset": 0.5, "rounding": "reject"},
        {"name": "mode", "kind": "enum", "bits": 8, "symbols": [
            {"name": "off", "value": 0}, {"name": "on", "value": 1},
            {"name": "turbo", "value": 7}]},
        {"name": "flg", "kind": "flags", "bits": 8, "symbols": [
            {"name": "a", "value": 1}, {"name": "b", "value": 2}, {"name": "c", "value": 4}]},
        {"name": "rec", "kind": "record", "fields": [
            {"name": "a", "type": "uint8", "optional": False},
            {"name": "b", "type": "string", "optional": True}]},
        {"name": "var", "kind": "variant", "fields": [
            {"name": "i", "type": "int32"}, {"name": "s", "type": "string"}]},
        {"name": "opt", "kind": "optional", "element": "uint16"},
        {"name": "arr3", "kind": "array", "element": "uint8", "bound": 3},
        {"name": "seq4", "kind": "sequence", "element": "uint8", "bound": 4},
        {"name": "chain", "kind": "sequence", "element": "@chain", "bound": 3},
        {"name": "node", "kind": "record", "fields": [
            {"name": "next", "type": "@node", "optional": True}]},
        {"name": "wide", "kind": "sequence", "element": "uint8", "bound": 300_000},
        {"name": "ten", "kind": "tensor", "element": "int16", "shape": [2, 3]},
        {"name": "mp", "kind": "map", "key": "uint8", "value": "int16", "bound": 2},
        {"name": "opq", "kind": "opaque", "bound": 4},
        {"name": "weird", "kind": "quantum"},
    ]
    members = [
        {"name": "speed", "type": "@speed", "kind": "property", "access": "read",
         "wire": {"order": "little", "maxBytes": 2}, "quality": ["good", "stale"]},
        {"name": "temp", "type": "@temp", "kind": "property", "access": "write",
         "wire": {"order": "big", "maxBytes": 1}},
        {"name": "rw", "type": "uint16", "kind": "property", "access": "read-write",
         "range": ["0", "1000"], "wire": {"order": "little", "maxBytes": 2}},
        {"name": "mode", "type": "@mode", "kind": "event", "access": "read",
         "quality": ["good"], "wire": {"order": "little", "maxBytes": 1}},
        {"name": "flg", "type": "@flg", "kind": "property", "access": "read",
         "wire": {"order": "little", "maxBytes": 1}},
        {"name": "flag", "type": "bool", "kind": "property", "access": "read-write",
         "wire": {"order": "little", "maxBytes": 1}},
        {"name": "stream1", "type": "@seq4", "kind": "stream", "access": "read",
         "wire": {"order": "little", "maxBytes": 8}},
        {"name": "op", "type": "string", "kind": "operation", "access": "read-write",
         "call": {"mode": "request-response",
                  "inputs": [{"name": "a", "type": "@rec", "optional": False}],
                  "errors": [{"name": "e", "type": "uint8", "optional": False}]}},
        {"name": "ping", "type": "void", "kind": "operation", "access": "read-write",
         "call": {"mode": "oneway", "inputs": [], "errors": []}},
        {"name": "f32", "type": "float32", "kind": "property", "access": "read-write",
         "range": ["-1000", "1000"], "wire": {"order": "little", "maxBytes": 4}},
        {"name": "f16", "type": "float16", "kind": "property", "access": "read-write",
         "range": ["0", "65500"], "wire": {"order": "little", "maxBytes": 2}},
        {"name": "u64", "type": "uint64", "kind": "property", "access": "read",
         "wire": {"order": "little", "maxBytes": 8}},
        {"name": "i64", "type": "int64", "kind": "property", "access": "read",
         "wire": {"order": "little", "maxBytes": 8}},
        {"name": "ts", "type": "timestamp", "kind": "property", "access": "read",
         "wire": {"order": "big", "maxBytes": 8}},
        {"name": "dur", "type": "duration", "kind": "property", "access": "read",
         "wire": {"order": "little", "maxBytes": 8}},
        {"name": "text", "type": "string", "kind": "property", "access": "read",
         "wire": {"order": "little", "maxBytes": 4}},
        {"name": "noWire", "type": "uint8", "kind": "property", "access": "read"},
        {"name": "tight", "type": "uint64", "kind": "property", "access": "read",
         "wire": {"order": "little", "maxBytes": 2}},
        {"name": "weird", "type": "@weird", "kind": "property", "access": "read",
         "wire": {"order": "little", "maxBytes": 4}},
        {"name": "lossy", "type": "@lossy", "kind": "property", "access": "read",
         "wire": {"order": "little", "maxBytes": 2}},
    ]
    return {"id": "zarc.genb.contract", "version": "7", "members": members, "types": types}


def bundle_document(**overrides):
    doc = {
        "format": "oaif/6.0.0",
        "contract": contract_document(),
        "profiles": ["motion", "motion", "diagnostics"],
        "mapping": [{"target": "VSS", "edition": "1", "selector": "Vehicle.Speed",
                     "role": "forward"},
                    {"target": "KUKSA", "edition": "1", "selector": "Vehicle.Speed",
                     "role": "mirror"}],
    }
    doc.update(overrides)
    return doc


def make_bundle(**overrides):
    doc = bundle_document(**overrides)
    bundle_bytes = json.dumps(doc, sort_keys=True).encode("utf-8")
    contract_bytes = json.dumps(doc["contract"], sort_keys=True).encode("utf-8")
    source_bytes = json.dumps(doc).encode("utf-8")
    return ed.CandidateBundle(bundle_bytes, contract_bytes, sha256_digest(source_bytes))


def bus_bundle(rows):
    """Bundle whose mapping rows are all bus-style, so selector rules apply uniformly."""
    doc = {"format": "oaif/6.0.0",
           "contract": {"id": "zarc.genb.bus", "version": "1", "members": [],
                        "types": contract_document()["types"]},
           "mapping": rows}
    canonical = json.dumps(doc, sort_keys=True).encode("utf-8")
    return ed.CandidateBundle(canonical, canonical, sha256_digest(canonical))


class RefusalTestCase(unittest.TestCase):
    def assert_refuses(self, expected_code, fn, *args, **kwargs):
        actual = refuse(fn, *args, **kwargs)
        self.assertEqual(expected_code, actual,
                         f"expected refusal {expected_code!r}, got {actual!r}"
                         + ("" if actual else " (the call did not refuse at all)"))

    def assert_accepts(self, fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ed.CandidateRefusal as exc:
            self.fail(f"unexpected refusal {exc.code}: {exc.detail}")


# ==========================================================================
# Group 1 - strict JSON layer
# ==========================================================================
class StrictJsonLayerTests(RefusalTestCase):
    def test_duplicate_object_keys_are_refused_not_last_wins(self):
        self.assert_refuses("DUPLICATE_KEY", ed._read_json, b'{"a": 1, "a": 2}')
        self.assert_refuses("DUPLICATE_KEY", ed._read_json, b'{"a": {"b": 1, "b": 2}}')
        self.assert_refuses("DUPLICATE_KEY", ed._read_json, b'{"k": {"a": 1, "a": 2}}')
        self.assert_refuses("DUPLICATE_KEY", ed._read_json,
                           b'{"outer": {"inner": {"x": 1, "x": 2}}}')

    def test_unique_object_keys_are_parsed(self):
        self.assertEqual({"a": 1, "b": {"c": 2}}, ed._read_json(b'{"a": 1, "b": {"c": 2}}'))

    def test_nonfinite_float_constants_are_refused(self):
        for token in (b"NaN", b"Infinity", b"-Infinity"):
            with self.subTest(token=token.decode()):
                self.assert_refuses("NONFINITE", ed._read_json, b'{"a": ' + token + b"}")

    def test_overflowing_float_literal_is_refused(self):
        # 1e400 exceeds the largest double, so a finite-value guard must fire on it.
        self.assert_refuses("NONFINITE", ed._read_json, b'{"a": 1e400}')

    def test_integer_beyond_the_ieee754_safe_range_is_refused(self):
        # Independent expectation: 2**53 is the first integer a double cannot represent
        # exactly, so a "safe integer" contract ends at 2**53 - 1.
        self.assert_accepts(ed._read_json, b'{"a": %d}' % (2**53 - 1))
        self.assert_refuses("UNSAFE_INTEGER", ed._read_json, b'{"a": %d}' % (2**53))
        self.assert_refuses("UNSAFE_INTEGER", ed._read_json, b'{"a": -%d}' % (2**53))
        self.assert_refuses("UNSAFE_INTEGER", ed._read_json, b'{"a": %d}' % (10**17))

    def test_negative_zero_integer_stays_an_integer(self):
        parsed = ed._read_json(b'{"a": -0}')
        self.assertEqual(0, parsed["a"])
        self.assertIs(int, type(parsed["a"]))

    def test_top_level_non_object_documents_are_refused(self):
        for raw in (b"[]", b'[{"a": 1}]', b'"text"', b"5", b"null", b"true"):
            with self.subTest(raw=raw.decode()):
                self.assert_refuses("DOCUMENT_OBJECT", ed._read_json, raw)

    def test_malformed_or_non_utf8_documents_are_refused_as_invalid_json(self):
        for raw in (b"{", b'{"a": }', b'{"a": 1}{"b": 2}', b'{"a": 1,}', b'{"a": "x}',
                    b'{"a": "\xff\xfe"}', b"", b'{"a": 01}'):
            with self.subTest(raw=raw[:16].decode("latin-1")):
                self.assert_refuses("INVALID_JSON", ed._read_json, raw)

    def test_oversized_document_is_refused_before_parsing(self):
        limit = 4 * 1024 * 1024          # the 4 MiB ceiling the module states in its constants
        self.assert_refuses("DOCUMENT_LIMIT", ed._read_json,
                           b'{"a": "' + b"x" * limit + b'"}')
        self.assertEqual({"a": ""}, ed._read_json(b'{"a": ""}'))

    def test_non_bytes_input_is_refused_rather_than_coerced(self):
        self.assert_refuses("DOCUMENT_LIMIT", ed._read_json, '{"a": 1}')
        self.assert_refuses("DOCUMENT_LIMIT", ed._read_json, None)

    def test_depth_beyond_the_document_limit_is_refused(self):
        def nested(depth):
            value = 1
            for _ in range(depth):
                value = [value]
            return json.dumps({"a": value}).encode("utf-8")

        self.assert_accepts(ed._read_json, nested(16))
        self.assert_accepts(ed._read_json, nested(100))
        self.assert_refuses("DOCUMENT_LIMIT", ed._read_json, nested(150))
        self.assert_refuses("DOCUMENT_LIMIT", ed._read_json, nested(400))

    def test_node_count_beyond_the_document_limit_is_refused(self):
        self.assert_accepts(ed._read_json, json.dumps({"m": list(range(99_000))}).encode())
        self.assert_refuses("DOCUMENT_LIMIT", ed._read_json,
                           json.dumps({"m": list(range(100_001))}).encode())

    def test_lone_surrogate_text_is_refused_as_invalid_unicode(self):
        # json.loads accepts the escape; the module's own UTF-8 interchange check must not.
        self.assert_refuses("INVALID_UNICODE", ed._read_json, b'{"a": "\\ud800"}')
        self.assert_accepts(ed._read_json, b'{"a": "\\ud83d\\ude00"}')

    def test_nonzero_token_that_underflows_to_zero_is_refused(self):
        # FINDING F-1 CLOSED (was: "float underflow is not detected"). The assertion below is a
        # correction of a recorded defect, NOT a relaxed assertion. It replaces the aliasing
        # inequality `self.assertEqual(zero, tiny)` that pinned the wrong behaviour -- that line
        # asserted the refusal was absent, and its own comment said "it must start failing if
        # underflow is ever refused". It does, and this is that failure, now stated as the law.
        #
        # Independent expectation, not read back from the implementation: `1e-400` is a nonzero
        # exact decimal. The Edition 6 candidate schema bounds `twin[].tolerance` with
        # `minimum: 0` and a float64 maximum only, so it cannot catch a silently-zero tolerance,
        # and a zero tolerance converts a band comparison into an exact-equality claim. A reader
        # that cannot represent the value must refuse it rather than substitute 0.0.
        for token in (b"1e-400", b"-1e-400", b"1.5e-400", b"-3e-350",
                      b"0.000000000000000000000000000001e-320"):
            with self.subTest(token=token.decode()):
                self.assert_refuses("UNDERFLOW", ed._read_json, b'{"a": ' + token + b"}")

    def test_exact_zero_and_representable_small_floats_are_still_admitted(self):
        # The negative control for the F-1 correction: refusal is for underflow, not for zero.
        # `-0` and `0.0` have a zero significand and stay admissible; the smallest normal double
        # and the smallest subnormal double are exact float64 values, so nothing was lost.
        self.assertEqual({"a": 0.0}, ed._read_json(b'{"a": 0.0}'))
        self.assertEqual(0.0, ed._read_json(b'{"a": -0.0}')["a"])
        self.assertEqual(0.0, ed._read_json(b'{"a": -0}')["a"])
        self.assert_accepts(ed._read_json, b'{"a": 2.2250738585072014e-308}')
        self.assert_accepts(ed._read_json, b'{"a": 5e-324}')
        self.assertNotEqual(0.0, ed._read_json(b'{"a": 5e-324}')["a"])


# ==========================================================================
# Group 2 - artifact reads and pinned blob identity (I/O layer)
# ==========================================================================
class ArtifactPinTests(RefusalTestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="zarc-genb-")
        self.dir = pathlib.Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_read_file_returns_exactly_the_file_bytes(self):
        path = self.dir / "a.json"
        payload = b'{"z": 1}'
        path.write_bytes(payload)
        self.assertEqual(payload, ed._read_file(path, 16))

    def test_read_file_accepts_the_exact_limit_and_refuses_one_byte_over(self):
        path = self.dir / "b.json"
        payload = b"0123456789"
        path.write_bytes(payload)
        self.assertEqual(payload, ed._read_file(path, len(payload)))
        self.assert_refuses("ARTIFACT_LIMIT", ed._read_file, path, len(payload) - 1)

    def test_read_file_refuses_a_missing_path_and_a_directory(self):
        self.assert_refuses("ARTIFACT_UNAVAILABLE", ed._read_file, self.dir / "absent.json", 16)
        self.assert_refuses("ARTIFACT_UNAVAILABLE", ed._read_file, self.dir, 16)

    def test_pin_accepts_only_content_matching_the_declared_blob_identity(self):
        content = b'{"publication": "blocked"}'
        path = self.dir / "pinned.json"
        path.write_bytes(content)
        self.assertEqual(content, ed._pin_bytes(path, (git_blob_id(content), len(content))))

    def test_pin_refuses_tampered_content_of_the_same_length(self):
        original = b'{"publication": "blocked"}'
        tampered = b'{"publication": "release"}'      # same length, different bytes
        self.assertEqual(len(original), len(tampered))
        path = self.dir / "tampered.json"
        path.write_bytes(tampered)
        self.assert_refuses("PIN_MISMATCH", ed._pin_bytes, path,
                           (git_blob_id(original), len(original)))

    def test_pin_refuses_a_wrong_declared_length_for_correct_content(self):
        content = b"same bytes"
        path = self.dir / "sized.json"
        path.write_bytes(content)
        self.assert_refuses("PIN_MISMATCH", ed._pin_bytes, path,
                           (git_blob_id(content), len(content) + 1))

    def test_pin_is_not_satisfiable_by_a_content_only_hash(self):
        # Git blob identity covers the declared length, so an attacker who hashes only the
        # payload cannot produce a matching pin.
        content = b"AAAA"
        path = self.dir / "short.json"
        path.write_bytes(content)
        self.assertNotEqual(git_blob_id(content), hashlib.sha1(content).hexdigest())
        self.assert_refuses("PIN_MISMATCH", ed._pin_bytes, path,
                           (hashlib.sha1(content).hexdigest(), len(content)))

    def test_pin_names_the_offending_file_in_the_refusal_detail(self):
        path = self.dir / "named.json"
        path.write_bytes(b"x")
        with self.assertRaises(ed.CandidateRefusal) as caught:
            ed._pin_bytes(path, ("0" * 40, 1))
        self.assertEqual("named.json", caught.exception.detail)

    def test_digest_is_the_prefixed_sha256_of_the_bytes(self):
        for payload in (b"", b"a", b"\x00\x01\x02", b'{"format": "oaif/6.0.0"}'):
            with self.subTest(size=len(payload)):
                self.assertEqual(sha256_digest(payload), ed._digest(payload))

    def test_digest_distinguishes_documents_that_differ_only_in_key_order(self):
        left, right = b'{"a": 1, "b": 2}', b'{"b": 2, "a": 1}'
        self.assertEqual(ed._read_json(left), ed._read_json(right))
        self.assertNotEqual(ed._digest(left), ed._digest(right))


# ==========================================================================
# Group 3 - environment gates before any upstream byte is trusted
# ==========================================================================
class EnvironmentGateTests(RefusalTestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="zarc-genb-")
        self.dir = pathlib.Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.checkout = Checkout(self.dir)
        self.ed6 = json.dumps({"format": "oaif/6.0.0", "mapping": []}).encode("utf-8")

    def test_foreign_edition_never_reaches_the_verifier_environment(self):
        # Directories that do not exist: the edition gate must fire first, so the refusal
        # code identifies the edition, not the missing artifacts.
        env = ed.CandidateEnvironment(self.dir / "no-spec", self.dir / "no-verifier",
                                      self.dir / "no-interpreter", 30)
        for doc in (b'{"format": "oaif/5.0.0"}', b'{"format": "oaif/6.0.1"}',
                    b'{"format": "oaif/6"}', b'{"format": "OAIF/6.0.0"}',
                    b'{"format": "6.0.0"}', b'{"format": "oaif/6.0.0-beta"}',
                    b'{"format": "oaif/6.0.0 "}', b'{}'):
            with self.subTest(doc=doc.decode("latin-1")):
                self.assert_refuses("EDITION_REFUSED", env.admit, doc)

    def test_malformed_json_is_refused_before_the_edition_gate(self):
        env = ed.CandidateEnvironment(self.dir / "no-spec", self.dir / "no-verifier",
                                      self.dir / "no-interpreter", 30)
        self.assert_refuses("INVALID_JSON", env.admit, b'{"format": ')
        self.assert_refuses("DUPLICATE_KEY", env.admit,
                           b'{"format": "oaif/6.0.0", "format": "oaif/6.0.0"}')

    def test_interpreter_must_be_an_absolute_existing_file(self):
        for bad in ("python3", self.dir / "missing-python.exe", self.dir):
            with self.subTest(interpreter=str(bad).replace(str(self.dir), "<tmp>")):
                env = self.checkout.environment(interpreter=bad)
                self.assert_refuses("VERIFIER_INTERPRETER", env.admit, self.ed6)

    def test_timeout_outside_the_supported_window_is_refused(self):
        for bad in (0, 121, -5, True, "30", None, 1.0):
            with self.subTest(timeout=repr(bad)):
                env = self.checkout.environment(timeout=bad)
                self.assert_refuses("VERIFIER_TIMEOUT_CONFIGURATION", env.admit, self.ed6)

    def test_timeout_window_edges_pass_the_configuration_gate(self):
        # 1 and 120 are the window edges; past the gate the next failure must be the missing
        # artifact read, never the timeout code.
        for edge in (1, 120):
            with self.subTest(timeout=edge):
                env = ed.CandidateEnvironment(self.dir / "no-spec", self.dir / "no-verifier",
                                              pathlib.Path(sys.executable), edge)
                self.assertEqual("ARTIFACT_UNAVAILABLE", refuse(env.admit, self.ed6))

    def test_admit_file_refuses_an_absent_bundle_before_anything_else(self):
        env = self.checkout.environment()
        self.assert_refuses("ARTIFACT_UNAVAILABLE", env.admit_file, self.dir / "absent.json")

    def test_artifacts_gate_accepts_a_blocked_publication_declaration(self):
        first, second = self.checkout.patchers()
        with first, second:
            artifacts = self.checkout.environment()._artifacts()
        self.assertEqual({"bundle.schema.json", "example-leaves.json", "release.json",
                          "check.py", "language.py"}, set(artifacts))
        self.assertEqual(json.loads(release_json()), json.loads(artifacts["release.json"]))

    def test_artifacts_gate_refuses_any_declaration_that_relaxes_the_blocked_state(self):
        # The module's own honesty guard: a release.json claiming publication, a different
        # format, a swapped verifier dependency, or a settled decision is refused.
        settled = {**json.loads(release_json()),
                   "decisions": {"independentReview": "pending", "rights": "pending",
                                 "owner": "approved"}}
        extra = {**json.loads(release_json()),
                 "decisions": {"independentReview": "pending", "rights": "pending",
                               "owner": "pending", "signature": "done"}}
        stripped = json.dumps({k: v for k, v in json.loads(release_json()).items()
                               if k != "publication"}).encode("utf-8")
        cases = (
            ("released", release_json(publication="released")),
            ("published", release_json(publication="published")),
            ("empty-publication", release_json(publication="")),
            ("missing-publication", stripped),
            ("format-5", release_json(format="oaif/5.0.0")),
            ("verifier-swapped", release_json(dependencies={"verifier": "0" * 40})),
            ("no-dependencies", release_json(dependencies={})),
            ("owner-approved", json.dumps(settled).encode("utf-8")),
            ("extra-decision", json.dumps(extra).encode("utf-8")),
        )
        for label, blob in cases:
            with self.subTest(case=label):
                checkout = Checkout(self.dir, name=f"case-{label}", release=blob)
                first, second = checkout.patchers()
                with first, second:
                    self.assert_refuses("AUTHORITY_DRIFT", checkout.environment()._artifacts)

    def test_unverifiable_artifacts_stop_admission_without_spawning_anything(self):
        # Real pin table, real `_pin_bytes`: the upstream blobs cannot be reproduced here.
        spec = self.dir / "real-spec"
        verifier = self.dir / "real-verifier"
        spec.mkdir()
        verifier.mkdir()
        env = ed.CandidateEnvironment(spec, verifier, pathlib.Path(sys.executable), 30)
        with mock.patch.object(subprocess, "run") as spy:
            self.assert_refuses("ARTIFACT_UNAVAILABLE", env.admit, self.ed6)
            spec.joinpath("bundle.schema.json").write_bytes(b'{"type": "object"}')
            self.assert_refuses("PIN_MISMATCH", env.admit, self.ed6)
            self.assertFalse(spy.called, "a verifier ran without verified artifacts")

    def test_real_worker_refuses_when_dependency_pins_are_unmet(self):
        # No install, no network: the module's pinned dependency check must refuse in a real
        # subprocess rather than fall back to something looser.
        env = self.checkout.environment()
        first, second = self.checkout.patchers()
        doc = json.dumps({"format": "oaif/6.0.0", "contract": {}}).encode("utf-8")
        with first, second:
            code = refuse(env.admit, doc)
        self.assertIn(code, {"VERIFIER_DEPENDENCY_PIN", "VERIFIER_DEPENDENCY_UNAVAILABLE"},
                      f"expected a dependency refusal, got {code!r}")


# ==========================================================================
# Group 4 - how the adapter treats what the isolated verifier answers
# ==========================================================================
class VerifierResponseTests(RefusalTestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="zarc-genb-")
        self.dir = pathlib.Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.checkout = Checkout(self.dir)
        self.doc = {"format": "oaif/6.0.0",
                    "contract": {"id": "zarc.genb", "version": "1", "members": [], "types": []},
                    "mapping": [{"target": "CAN", "edition": "1", "selector": "0:5:12"}]}
        self.source = json.dumps(self.doc).encode("utf-8")

    class FakeProcess:
        PIPE = -1

        def __init__(self, payload=None, stdout=None, returncode=0, error=None):
            self.payload, self.stdout = payload, stdout
            self.returncode, self.error = returncode, error
            self.calls = []
            self.TimeoutExpired = subprocess.TimeoutExpired

        def run(self, argv, **kwargs):
            self.calls.append((list(argv), kwargs))
            if self.error is not None:
                raise self.error
            out = (self.stdout if self.stdout is not None
                   else json.dumps(self.payload).encode("utf-8"))
            return subprocess.CompletedProcess(argv, self.returncode, out, b"")

    def canonical(self, doc=None, contract=None):
        doc = self.doc if doc is None else doc
        contract = doc["contract"] if contract is None else contract
        return (json.dumps(doc, sort_keys=True, separators=(",", ":")).encode("utf-8"),
                json.dumps(contract, sort_keys=True, separators=(",", ":")).encode("utf-8"))

    def response(self, doc=None, **changes):
        bundle_bytes, contract_bytes = self.canonical(doc)
        payload = {"bundle": base64.b64encode(bundle_bytes).decode("ascii"),
                   "contract": base64.b64encode(contract_bytes).decode("ascii"),
                   "digest": sha256_digest(bundle_bytes)}
        payload.update(changes)
        return payload

    def admit(self, fake, source=None):
        env = self.checkout.environment()
        first, second = self.checkout.patchers()
        with first, second, mock.patch.object(ed, "subprocess", fake):
            return env.admit(self.source if source is None else source)

    def test_canonical_verifier_response_is_admitted(self):
        bundle = self.admit(self.FakeProcess(self.response()))
        self.assertIsInstance(bundle, ed.CandidateBundle)
        self.assertEqual(json.loads(self.source), bundle.document())
        self.assertEqual(json.loads(self.source)["contract"], bundle.contract())
        bundle_bytes, contract_bytes = self.canonical()
        self.assertEqual(bundle_bytes, bundle.canonical_bundle)
        self.assertEqual(contract_bytes, bundle.canonical_contract)
        # The source digest covers the submitted bytes, so it must differ from the canonical
        # digest: the two are not the same thing.
        self.assertEqual(sha256_digest(self.source), bundle.source_digest)
        self.assertNotEqual(bundle.source_digest, bundle.bundle_digest)
        self.assertEqual(sha256_digest(bundle_bytes), bundle.bundle_digest)
        self.assertEqual(sha256_digest(contract_bytes), bundle.contract_digest)

    def test_verifier_is_launched_isolated_with_the_submitted_bytes(self):
        fake = self.FakeProcess(self.response())
        self.admit(fake)
        self.assertEqual(1, len(fake.calls))
        argv, kwargs = fake.calls[0]
        self.assertEqual(str(pathlib.Path(sys.executable)), argv[0])
        self.assertIn("-I", argv)
        self.assertIn("-B", argv)
        self.assertIn("-c", argv)
        scratch = pathlib.Path(argv[-1])
        self.assertEqual(scratch, pathlib.Path(kwargs["cwd"]))
        self.assertTrue(scratch.is_absolute())
        self.assertNotIn(ROOT, scratch.parents)
        self.assertNotIn(self.checkout.spec, scratch.parents)
        self.assertNotIn(self.checkout.verifier, scratch.parents)
        self.assertEqual(self.source, kwargs["input"])
        self.assertEqual(30, kwargs["timeout"])
        self.assertFalse(kwargs["check"])

    def test_verifier_environment_is_scrubbed_of_paths_and_credentials(self):
        fake = self.FakeProcess(self.response())
        with mock.patch.dict(os.environ, {"PYTHONPATH": "/somewhere",
                                          "PYTHONHOME": "/somewhere",
                                          "AWS_SECRET_ACCESS_KEY": "x",
                                          "ZARC_TEST_CREDENTIAL": "y"}, clear=False):
            self.admit(fake)
        passed = fake.calls[0][1]["env"]
        for name in ("PYTHONPATH", "PYTHONHOME", "AWS_SECRET_ACCESS_KEY",
                     "ZARC_TEST_CREDENTIAL", "PATH"):
            self.assertNotIn(name, passed)

    def test_digest_that_does_not_match_the_canonical_bytes_is_refused(self):
        self.assert_refuses("CANONICAL_MISMATCH", self.admit,
                           self.FakeProcess(self.response(digest=sha256_digest(b"other"))))

    def test_canonical_bytes_that_change_the_document_are_refused(self):
        moved = {**self.doc, "contract": {**self.doc["contract"], "version": "2"}}
        bundle_bytes, _ = self.canonical(moved)
        self.assert_refuses("CANONICAL_MISMATCH", self.admit,
                           self.FakeProcess(self.response(moved, bundle=base64.b64encode(
                               bundle_bytes).decode("ascii"))))

    def test_contract_bytes_that_are_not_the_document_contract_are_refused(self):
        _, contract_bytes = self.canonical(contract={"id": "other"})
        self.assert_refuses("CANONICAL_MISMATCH", self.admit,
                           self.FakeProcess(self.response(
                               contract=base64.b64encode(contract_bytes).decode("ascii"))))

    def test_malformed_verifier_response_shapes_are_refused(self):
        cases = {
            "not-json": (self.FakeProcess(stdout=b"i am not json"),),
            "json-list": (self.FakeProcess(stdout=b"[1, 2]"),),
            "json-string": (self.FakeProcess(stdout=b'"hello"'),),
            "missing-key": (self.FakeProcess({"bundle": "e30=", "digest": "sha256:" + "0" * 64}),),
            "null-bundle": (self.FakeProcess(self.response(bundle=None)),),
            "non-base64": (self.FakeProcess(self.response(bundle="!!!!")),),
            "extra-key": (self.FakeProcess(self.response(extra="e30=")),),
            "lowercase-error": (self.FakeProcess({"error": "boom"}),),
            "empty-error": (self.FakeProcess({"error": ""}),),
            "non-string-error": (self.FakeProcess({"error": 7}),),
            "padded-error": (self.FakeProcess({"error": " SEMANTIC_REFUSAL "}),),
        }
        for label, (fake,) in cases.items():
            with self.subTest(case=label):
                self.assert_refuses("VERIFIER_OUTPUT", self.admit, fake)

    def test_duplicate_keys_in_the_verifier_response_are_refused(self):
        self.assert_refuses("DUPLICATE_KEY", self.admit,
                           self.FakeProcess(stdout=b'{"bundle": "e30=", "bundle": "e30="}'))

    def test_declared_worker_error_codes_are_propagated_as_refusals(self):
        for code in ("VERIFIER_DEPENDENCY_PIN", "VERIFIER_DEPENDENCY_UNAVAILABLE",
                     "SEMANTIC_REFUSAL"):
            with self.subTest(code=code):
                self.assert_refuses(code, self.admit, self.FakeProcess({"error": code}))

    def test_nonzero_verifier_exit_is_refused_as_failure(self):
        self.assert_refuses("VERIFIER_FAILURE", self.admit,
                           self.FakeProcess(self.response(), returncode=1))

    def test_verifier_timeout_and_launch_failure_are_distinct_codes(self):
        self.assert_refuses("VERIFIER_TIMEOUT", self.admit,
                           self.FakeProcess(error=subprocess.TimeoutExpired("v", 1)))
        self.assert_refuses("VERIFIER_UNAVAILABLE", self.admit,
                           self.FakeProcess(error=OSError("cannot exec")))

    def test_oversized_verifier_output_is_refused(self):
        ceiling = 12 * 4 * 1024 * 1024         # twelve document ceilings
        self.assert_refuses("VERIFIER_OUTPUT_LIMIT", self.admit,
                           self.FakeProcess(stdout=b"x" * (ceiling + 1)))

    def test_colliding_padded_mapping_selectors_are_refused(self):
        # Contract: zero-padded decimal parts name the same frame, so two rows differing only
        # by padding are a collision rather than two mappings.
        doc = {**self.doc, "mapping": [
            {"target": "CAN", "edition": "1", "selector": "0:005:012"},
            {"target": "CAN", "edition": "1", "selector": "0:5:12"}]}
        self.assert_refuses("COLLISION", self.admit, self.FakeProcess(self.response(doc)),
                           json.dumps(doc).encode("utf-8"))

    def test_distinct_mapping_selectors_do_not_collide(self):
        doc = {**self.doc, "mapping": [
            {"target": "CAN", "edition": "1", "selector": "0:5:12"},
            {"target": "CAN", "edition": "1", "selector": "0:5:13"},
            {"target": "CAN", "edition": "2", "selector": "0:5:12"},
            {"target": "CAN", "edition": "1", "selector": "0:6:12"}]}
        self.assertIsInstance(self.admit(self.FakeProcess(self.response(doc)),
                                         json.dumps(doc).encode("utf-8")), ed.CandidateBundle)

    def test_empty_mapping_table_admits_without_inventing_rows(self):
        doc = {**self.doc, "mapping": []}
        bundle = self.admit(self.FakeProcess(self.response(doc)), json.dumps(doc).encode())
        self.assertEqual([], bundle.document()["mapping"])

    def test_mapping_row_missing_a_key_is_refused_by_code_not_traceback(self):
        # DEFECT-3 canary: `admit` reads row["target"]/row["edition"]/row["selector"]
        # directly (edition6_candidate.py:277), so a row missing one of them surfaces as a
        # raw KeyError instead of a refusal code.
        doc = {**self.doc, "mapping": [{"target": "CAN", "edition": "1"}]}
        self.assert_refuses("MAPPING_INVALID", self.admit, self.FakeProcess(self.response(doc)),
                           json.dumps(doc).encode("utf-8"))


# ==========================================================================
# Group 5 - admitted-bundle report surface and claim hygiene
# ==========================================================================
class BundleReportTests(RefusalTestCase):
    def setUp(self):
        self.bundle = make_bundle()

    def test_reparse_is_idempotent_and_stable(self):
        first = self.bundle.document()
        self.assertEqual(first, self.bundle.document())
        self.assertEqual(first["contract"], self.bundle.contract())

    def test_digests_are_the_prefixed_sha256_of_the_carried_bytes(self):
        summary = self.bundle.summary()
        self.assertEqual(sha256_digest(self.bundle.canonical_bundle), summary["bundle_digest"])
        self.assertEqual(sha256_digest(self.bundle.canonical_contract),
                         summary["contract_digest"])
        self.assertEqual(self.bundle.bundle_digest, summary["bundle_digest"])
        self.assertEqual(self.bundle.contract_digest, summary["contract_digest"])

    def test_status_field_is_not_evidence_of_admission_finding_f8(self):
        # FINDING F-8: CandidateBundle is a plain frozen dataclass (:286-292) that performs no
        # self-check, and summary() hard-codes "status": "CANDIDATE_ADMITTED" (:312) plus
        # "format": FORMAT (:313). Bytes that admit() refuses can therefore be wrapped directly
        # and report the same status as a real admission. The report is not self-authenticating;
        # only the call path through CandidateEnvironment.admit is evidence.
        refused = bundle_document(format="oaif/5.0.0")
        raw = json.dumps(refused, sort_keys=True).encode("utf-8")
        contract_raw = json.dumps(refused["contract"], sort_keys=True).encode("utf-8")
        env = ed.CandidateEnvironment(pathlib.Path("absent-spec"), pathlib.Path("absent-verifier"),
                                      pathlib.Path(sys.executable), 30)
        self.assert_refuses("EDITION_REFUSED", env.admit, raw)
        wrapped = ed.CandidateBundle(raw, contract_raw, sha256_digest(raw))
        summary = wrapped.summary()
        self.assertEqual("CANDIDATE_ADMITTED", summary["status"])
        self.assertEqual(ed.FORMAT, summary["format"])
        self.assertEqual("oaif/5.0.0", wrapped.document()["format"])
        self.assertIsInstance(summary["authority"], dict)
        for key, value in summary["authority"].items():
            self.assertTrue(value.startswith("NOT_"), f"{key}={value}")
        assert_no_affirmative_claim(self, summary)

    def test_report_is_recomputed_and_does_not_share_mutable_state(self):
        # A report is a snapshot: writing on a returned copy must not be able to rewrite what
        # the next report says.
        first = self.bundle.summary()
        before = copy.deepcopy(first)
        for key in first["authority"]:
            first["authority"][key] = "GRANTED"
        first["limitations"].append("invented limitation")
        first["profiles"].append("invented profile")
        second = self.bundle.summary()
        self.assertEqual(before, second)
        self.assertNotEqual(first, second)

    def test_profile_report_is_deduplicated_and_keeps_declaration_order(self):
        declared = bundle_document()["profiles"]
        profiles = self.bundle.summary()["profiles"]
        self.assertEqual(len(profiles), len(set(profiles)))
        unique_declared = [name for i, name in enumerate(declared) if name not in declared[:i]]
        self.assertEqual(set(unique_declared) - set(profiles), set())
        self.assertEqual(unique_declared, [p for p in profiles if p in unique_declared])
        self.assertLessEqual(len(profiles), len(unique_declared) + 1)

    def test_member_count_matches_the_declared_member_table(self):
        self.assertEqual(len(self.bundle.contract()["members"]), self.bundle.summary()["members"])

    def test_unknown_member_is_refused_by_name(self):
        self.assert_refuses("UNKNOWN_MEMBER", self.bundle.member, "not-a-member")
        self.assertEqual("speed", self.bundle.member("speed")["name"])

    def test_declared_types_are_namespaced_and_bare_names_are_refused(self):
        self.assert_refuses("UNKNOWN_TYPE", self.bundle.validate_value, "speed", 12)
        self.assert_accepts(self.bundle.validate_value, "@speed", 12)
        self.assert_refuses("UNKNOWN_TYPE", self.bundle.validate_value, "@nosuch", 1)

    def test_reports_carry_no_adoption_or_conformance_claim(self):
        for label, report in (("summary", self.bundle.summary()),
                              ("compare", self.bundle.compare(make_bundle()))):
            with self.subTest(report=label):
                assert_no_affirmative_claim(self, report)

    def test_authority_block_is_non_empty_and_carries_only_negative_states(self):
        for report in (self.bundle.summary(), self.bundle.compare(make_bundle())):
            authority = report["authority"]
            self.assertTrue(authority)
            for key, value in authority.items():
                self.assertNotIn(value.upper(), AFFIRMATIVE_SINGLE_WORDS,
                                 f"{key} claims {value}")
                self.assertTrue(value.startswith("NOT_"), f"{key} = {value} is not NOT_*")

    def test_limitations_are_stated_as_disclaimers(self):
        limitations = self.bundle.summary()["limitations"]
        self.assertTrue(limitations)
        self.assertTrue(all(isinstance(text, str) and text for text in limitations))
        self.assertEqual(len(limitations), len(set(limitations)))
        # A limitation that does not negate anything is not a limitation.
        self.assertTrue(any(re.search(r"\bnot\b|\bno\b", text, re.IGNORECASE)
                            for text in limitations), limitations)

    def test_status_field_is_not_an_affirmative_state(self):
        status = self.bundle.summary()["status"]
        self.assertNotIn(status.upper(), AFFIRMATIVE_SINGLE_WORDS)
        self.assertIsNotNone(re.fullmatch(r"[A-Z][A-Z0-9_]+", status))

    def test_report_identity_fields_are_derived_from_the_document(self):
        contract = self.bundle.contract()
        summary = self.bundle.summary()
        self.assertEqual(contract["id"], summary["contract_id"])
        self.assertEqual(contract["version"], summary["contract_version"])
        moved = make_bundle(contract={**contract, "id": "other.id", "version": "8"})
        self.assertEqual("other.id", moved.summary()["contract_id"])
        self.assertEqual("8", moved.summary()["contract_version"])

    def test_admission_operations_cannot_change_the_authority_block(self):
        bundle = self.bundle
        before = bundle.summary()["authority"]
        bundle.member("speed")
        bundle.compare(make_bundle())
        bundle.summary()["status"] = "rewritten"
        self.assertEqual(before, bundle.summary()["authority"])


# ==========================================================================
# Group 6 - the type kernel
# ==========================================================================
class TypeKernelTests(RefusalTestCase):
    def setUp(self):
        self.bundle = make_bundle()
        self.validate = self.bundle.validate_value

    def test_booleans_are_never_integers_and_integers_never_booleans(self):
        self.assert_refuses("BOOL_VALUE", self.validate, "bool", 1)
        self.assert_refuses("BOOL_VALUE", self.validate, "bool", "true")
        self.assert_accepts(self.validate, "bool", True)
        self.assert_refuses("INTEGER_VALUE", self.validate, "uint8", True)
        self.assert_refuses("INTEGER_VALUE", self.validate, "int64", False)

    def test_integer_widths_are_enforced_from_their_own_bit_widths(self):
        edges = {
            "uint8": (0, 255, 256, -1), "uint16": (0, 65535, 65536, -1),
            "uint32": (0, 2**32 - 1, 2**32, -1),
            "uint64": (0, 2**64 - 1, 2**64, -1),
            "int8": (-128, 127, 128, -129),
            "int16": (-32768, 32767, 32768, -32769),
            "int32": (-2**31, 2**31 - 1, 2**31, -2**31 - 1),
            "int64": (-2**63, 2**63 - 1, 2**63, -2**63 - 1),
        }
        for name, (low_ok, high_ok, high_bad, low_bad) in edges.items():
            with self.subTest(type=name):
                self.assert_accepts(self.validate, name, low_ok)
                self.assert_accepts(self.validate, name, high_ok)
                self.assert_refuses("INTEGER_VALUE", self.validate, name, high_bad)
                self.assert_refuses("INTEGER_VALUE", self.validate, name, low_bad)
                self.assert_refuses("INTEGER_VALUE", self.validate, name, "5")

    def test_timestamp_and_duration_are_signed_64_bit(self):
        for name in ("timestamp", "duration"):
            with self.subTest(type=name):
                self.assert_accepts(self.validate, name, -1)
                self.assert_accepts(self.validate, name, 2**63 - 1)
                self.assert_refuses("INTEGER_VALUE", self.validate, name, 2**63)
                self.assert_refuses("INTEGER_VALUE", self.validate, name, -2**63 - 1)
                self.assert_refuses("INTEGER_VALUE", self.validate, name, 1.5)

    def test_float_types_reject_nonfinite_values_bools_and_text(self):
        for name in ("float16", "float32", "float64"):
            with self.subTest(type=name):
                for bad in (float("nan"), float("inf"), float("-inf"), Decimal("Infinity"),
                            Decimal("NaN"), Decimal("-Infinity"), True, False, "1.5", [1]):
                    with self.subTest(value=repr(bad)):
                        self.assert_refuses("FLOAT_VALUE", self.validate, name, bad)

    def test_float_type_bound_is_the_binary_format_maximum(self):
        maxima = {"float16": 65504, "float32": Decimal("3.402823466e38"),
                  "float64": Decimal("1.7976931348623157e308")}
        for name, maximum in maxima.items():
            with self.subTest(type=name):
                self.assert_accepts(self.validate, name, maximum)
                self.assert_refuses("FLOAT_VALUE", self.validate, name, maximum * 10)
                self.assert_accepts(self.validate, name, 0)

    def test_absurdly_large_integers_are_refused_before_string_conversion(self):
        self.assert_refuses("FLOAT_VALUE", self.validate, "float64", 10**5000)

    def test_string_and_bytes_kinds_are_not_interchangeable(self):
        self.assert_accepts(self.validate, "string", "ok")
        self.assert_refuses("STRING_VALUE", self.validate, "string", b"ok")
        self.assert_refuses("STRING_VALUE", self.validate, "string", 5)
        self.assert_accepts(self.validate, "bytes", b"ok")
        self.assert_refuses("BYTES_VALUE", self.validate, "bytes", "ok")
        self.assert_refuses("BYTES_VALUE", self.validate, "bytes", bytearray(b"ok"))

    def test_void_accepts_only_none(self):
        self.assert_accepts(self.validate, "void", None)
        for value in (0, "", b"", [], {}, False):
            with self.subTest(value=repr(value)):
                self.assert_refuses("VOID_VALUE", self.validate, "void", value)

    def test_enum_codes_must_be_declared_symbols(self):
        for code in (0, 1, 7):
            self.assert_accepts(self.validate, "@mode", code)
        for code in (2, 6, 8, 255):            # representable, but not declared
            with self.subTest(code=code):
                self.assert_refuses("SYMBOL_VALUE", self.validate, "@mode", code)
        for code in (-1, 256, "off", True):     # not even a uint8
            with self.subTest(code=repr(code)):
                self.assert_refuses("INTEGER_VALUE", self.validate, "@mode", code)

    def test_flags_admit_only_subsets_of_declared_bits(self):
        for bits in (0, 1, 2, 4, 3, 5, 6, 7):
            self.assert_accepts(self.validate, "@flg", bits)
        for bits in (8, 16, 8 + 1, 255):
            with self.subTest(bits=bits):
                self.assert_refuses("SYMBOL_VALUE", self.validate, "@flg", bits)
        for bits in (-1, 256, True, "1"):
            with self.subTest(bits=repr(bits)):
                self.assert_refuses("INTEGER_VALUE", self.validate, "@flg", bits)

    def test_records_require_mandatory_fields_and_reject_extras(self):
        self.assert_accepts(self.validate, "@rec", {"a": 1})
        self.assert_accepts(self.validate, "@rec", {"a": 1, "b": "x"})
        for bad, code in (({}, "RECORD_FIELDS"), ({"a": 1, "z": 2}, "RECORD_FIELDS"),
                          ({"b": "x"}, "RECORD_FIELDS"), ([["a", 1]], "RECORD_VALUE"),
                          (("a", 1), "RECORD_VALUE"), (None, "RECORD_VALUE"),
                          ({"a": 256}, "INTEGER_VALUE")):
            with self.subTest(value=repr(bad)):
                self.assert_refuses(code, self.validate, "@rec", bad)

    def test_variants_are_exactly_one_declared_tag(self):
        self.assert_accepts(self.validate, "@var", {"i": -5})
        self.assert_accepts(self.validate, "@var", {"s": "text"})
        for bad, code in (({}, "VARIANT_VALUE"), ({"i": 1, "s": "x"}, "VARIANT_VALUE"),
                          ([("i", 1)], "VARIANT_VALUE"), ("i", "VARIANT_VALUE"),
                          ({"d": 1}, "VARIANT_TAG"), ({"i": "x"}, "INTEGER_VALUE")):
            with self.subTest(value=repr(bad)):
                self.assert_refuses(code, self.validate, "@var", bad)

    def test_optional_accepts_none_or_exactly_one_element(self):
        self.assert_accepts(self.validate, "@opt", None)
        self.assert_accepts(self.validate, "@opt", 5)
        self.assert_refuses("INTEGER_VALUE", self.validate, "@opt", 65536)
        self.assert_refuses("INTEGER_VALUE", self.validate, "@opt", True)

    def test_array_is_exact_length_and_sequence_is_bounded(self):
        self.assert_accepts(self.validate, "@arr3", [1, 2, 3])
        self.assert_accepts(self.validate, "@seq4", [])
        self.assert_accepts(self.validate, "@seq4", [1, 2, 3, 4])
        for bad, code in (([1, 2], "SEQUENCE_BOUND"), ([1, 2, 3, 4], "SEQUENCE_BOUND"),
                          ((1, 2), "SEQUENCE_VALUE"), ("12", "SEQUENCE_VALUE"),
                          ([1, 2, 256], "INTEGER_VALUE"), ([1, 2, 3, 4, 5], "SEQUENCE_BOUND")):
            with self.subTest(value=repr(bad)):
                self.assert_refuses(code, self.validate, "@arr3", bad)

    def test_tensor_length_is_the_product_of_the_declared_shape(self):
        self.assert_accepts(self.validate, "@ten", [1] * 6)
        for size in (0, 5, 7, 2 * 3 + 1):
            with self.subTest(size=size):
                self.assert_refuses("SEQUENCE_BOUND", self.validate, "@ten", [1] * size)
        self.assert_refuses("INTEGER_VALUE", self.validate, "@ten", [1] * 5 + [2**20])

    def test_maps_are_bounded_and_typed_on_both_sides(self):
        self.assert_accepts(self.validate, "@mp", {})
        self.assert_accepts(self.validate, "@mp", {1: 2, 3: 4})
        self.assert_refuses("MAP_BOUND", self.validate, "@mp", {1: 2, 3: 4, 5: 6})
        self.assert_refuses("INTEGER_VALUE", self.validate, "@mp", {"a": 2})
        self.assert_refuses("INTEGER_VALUE", self.validate, "@mp", {1: 32768})
        self.assert_refuses("MAP_BOUND", self.validate, "@mp", [(1, 2)])

    def test_opaque_is_bytes_up_to_its_bound(self):
        self.assert_accepts(self.validate, "@opq", b"abcd")
        self.assert_refuses("OPAQUE_BOUND", self.validate, "@opq", b"abcde")
        self.assert_refuses("BYTES_VALUE", self.validate, "@opq", "abcd")

    def test_unknown_type_kinds_are_refused_not_assumed_scalar(self):
        self.assert_refuses("TYPE_UNSUPPORTED", self.validate, "@weird", 1)
        self.assert_refuses("UNKNOWN_TYPE", self.validate, "@nope", 1)

    def test_recursive_nesting_past_the_depth_ceiling_is_refused(self):
        def nest(depth):
            value = {}
            for _ in range(depth):
                value = {"next": value}
            return value

        self.assert_accepts(self.validate, "@node", nest(8))
        self.assert_accepts(self.validate, "@node", nest(120))
        self.assert_refuses("VALUE_LIMIT", self.validate, "@node", nest(150))
        self.assert_refuses("VALUE_LIMIT", self.validate, "@node", nest(300))

    def test_visit_budget_refuses_a_sequence_wider_than_the_document_limit(self):
        # "wide" declares a bound far past the module's node budget, so the budget must bite.
        self.assert_refuses("VALUE_LIMIT", self.validate, "@wide", [1] * 200_000)

    def test_budget_is_per_call_and_not_shared_between_calls(self):
        first = refuse(self.validate, "@wide", [1] * 200_000)
        self.assertEqual("VALUE_LIMIT", first)
        self.assert_accepts(self.validate, "@seq4", [1, 2, 3, 4])


# ==========================================================================
# Group 7 - member access, quality, range, operation signatures
# ==========================================================================
class MemberContractTests(RefusalTestCase):
    def setUp(self):
        self.bundle = make_bundle()

    def test_read_and_write_purposes_follow_the_declared_access(self):
        self.assert_accepts(self.bundle.validate_member_value, "speed", 12,
                           purpose="read", quality="good")
        self.assert_refuses("MEMBER_ACCESS", self.bundle.validate_member_value, "speed", 12,
                           purpose="write", quality="good")
        self.assert_accepts(self.bundle.validate_member_value, "temp", -40, purpose="write")
        self.assert_refuses("MEMBER_ACCESS", self.bundle.validate_member_value, "temp", -40,
                           purpose="read")
        for purpose in ("read", "write"):
            with self.subTest(purpose=purpose):
                self.assert_accepts(self.bundle.validate_member_value, "rw", 5, purpose=purpose)

    def test_purposes_outside_the_declared_set_are_refused(self):
        for purpose in ("publish", "call", "invoke", "", None, "READ", "Read"):
            with self.subTest(purpose=repr(purpose)):
                self.assert_refuses("MEMBER_ACCESS", self.bundle.validate_member_value, "rw", 5,
                                   purpose=purpose)

    def test_payload_and_result_purposes_are_kind_specific(self):
        self.assert_accepts(self.bundle.validate_member_value, "mode", 1, purpose="payload",
                           quality="good")
        self.assert_refuses("MEMBER_ACCESS", self.bundle.validate_member_value, "rw", 5,
                           purpose="payload")
        self.assert_accepts(self.bundle.validate_member_value, "op", "x", purpose="result")
        self.assert_refuses("MEMBER_ACCESS", self.bundle.validate_member_value, "rw", 5,
                           purpose="result")
        self.assert_refuses("MEMBER_ACCESS", self.bundle.validate_member_value, "stream1", [1],
                           purpose="read")

    def test_quality_declaring_members_must_state_quality_when_read(self):
        self.assert_refuses("QUALITY", self.bundle.validate_member_value, "mode", 1,
                           purpose="payload")
        self.assert_refuses("QUALITY", self.bundle.validate_member_value, "mode", 1,
                           purpose="payload", quality="stale")
        self.assert_refuses("QUALITY", self.bundle.validate_member_value, "speed", 12,
                           purpose="read")
        self.assert_refuses("QUALITY", self.bundle.validate_member_value, "speed", 12,
                           purpose="read", quality="bogus")

    def test_quality_of_a_member_that_declares_none_is_still_checked_when_offered(self):
        self.assert_refuses("QUALITY", self.bundle.validate_member_value, "flag", True,
                           purpose="write", quality="unspecified")
        self.assert_accepts(self.bundle.validate_member_value, "flag", True, purpose="write")

    def test_ranges_are_checked_on_the_declared_scale(self):
        self.assert_accepts(self.bundle.validate_member_value, "rw", 0, purpose="read")
        self.assert_accepts(self.bundle.validate_member_value, "rw", 1000, purpose="read")
        for bad in (1001, -1, 2**16 - 1):
            with self.subTest(value=bad):
                actual = refuse(self.bundle.validate_member_value, "rw", bad, purpose="read")
                self.assertIn(actual, {"RANGE", "INTEGER_VALUE"}, f"got {actual!r}")
        self.assert_refuses("RANGE", self.bundle.validate_member_value, "f32", 1000.5,
                           purpose="read")
        self.assert_refuses("RANGE", self.bundle.validate_member_value, "f32", Decimal("1000.5"),
                           purpose="read")
        self.assert_accepts(self.bundle.validate_member_value, "f32", Decimal("999.5"),
                           purpose="read")

    def test_wrong_typed_values_report_the_type_code_before_the_range_code(self):
        self.assert_refuses("INTEGER_VALUE", self.bundle.validate_member_value, "rw", "abc",
                           purpose="read")

    def test_operation_signature_is_exact_on_both_phases(self):
        self.assert_accepts(self.bundle.validate_call, "op", {"a": {"a": 1}})
        self.assert_accepts(self.bundle.validate_call, "op", {"e": 3}, phase="errors")
        for fields, phase, code in (
            ({"a": 1}, "inputs", "RECORD_VALUE"),
            ({"a": {"a": 1, "z": 2}}, "inputs", "RECORD_FIELDS"),
            ({"a": {"a": 1}, "q": 1}, "inputs", "RECORD_FIELDS"),
            ({"a": {}}, "inputs", "RECORD_FIELDS"),
            ({}, "inputs", "RECORD_FIELDS"),
            ({"e": 300}, "errors", "INTEGER_VALUE"),
            ("e", "errors", "RECORD_VALUE"),
        ):
            with self.subTest(fields=repr(fields), phase=phase):
                self.assert_refuses(code, self.bundle.validate_call, "op", fields, phase=phase)

    def test_non_operation_members_and_unknown_phases_are_refused(self):
        self.assert_refuses("CALL_SIGNATURE", self.bundle.validate_call, "speed", {})
        self.assert_refuses("CALL_SIGNATURE", self.bundle.validate_call, "op", {},
                           phase="outputs")
        self.assert_refuses("CALL_SIGNATURE", self.bundle.validate_call, "op", {}, phase=None)
        self.assert_refuses("UNKNOWN_MEMBER", self.bundle.validate_call, "ghost", {})

    def test_oneway_operations_have_no_error_phase(self):
        self.assert_refuses("ONEWAY", self.bundle.validate_call, "ping", {}, phase="errors")
        self.assert_accepts(self.bundle.validate_call, "ping", {})


# ==========================================================================
# Group 8 - mapping resolution and contract comparison
# ==========================================================================
class MappingAndCompareTests(RefusalTestCase):
    def setUp(self):
        self.bundle = make_bundle()
        self.bus = bus_bundle([
            {"target": "CAN", "edition": "1", "selector": "0:5:12", "role": "forward"},
            {"target": "CAN", "edition": "2", "selector": "1:2:3", "role": "other"}])

    def test_padding_aliases_resolve_to_the_same_row(self):
        first = self.bus.mapping("CAN", "1", "0:5:12")
        for spelling in ("00:05:012", "0:005:012", "000:005:012"):
            with self.subTest(spelling=spelling):
                self.assertEqual(first, self.bus.mapping("CAN", "1", spelling))
        self.assertEqual("forward", first["role"])

    def test_target_and_edition_are_part_of_the_resolution_key(self):
        self.assertEqual("other", self.bus.mapping("CAN", "2", "1:2:3")["role"])
        for target, edition, selector in (("CAN", "3", "1:2:3"), ("CAN", "1", "9:9:9"),
                                          ("KUKSA", "1", "0:5:12")):
            with self.subTest(target=target, edition=edition):
                self.assert_refuses("MAPPING_UNRESOLVED", self.bus.mapping, target, edition,
                                   selector)

    def test_malformed_bus_selectors_are_refused(self):
        for selector in ("", "a:b:c", "1:2", "1:2:3:4", "-1:2:3", "1:2:", "1.5:2:3", " 1:2:3",
                         "0:5:0x12"):
            with self.subTest(selector=selector):
                self.assert_refuses("SELECTOR", self.bus.mapping, "CAN", "1", selector)

    def test_malformed_bus_selector_describes_frame_bit_width(self):
        with self.assertRaises(ed.CandidateRefusal) as error:
            ed._selector("CAN", "1:2")
        self.assertEqual(error.exception.code, "SELECTOR")
        self.assertIn("frame:bit:width", error.exception.detail)

    def test_selector_normalization_applies_only_to_bus_targets(self):
        self.assertEqual("Vehicle.Speed", ed._selector("VSS", "Vehicle.Speed"))
        self.assertEqual("Vehicle.Speed", ed._selector("KUKSA", "Vehicle.Speed"))
        self.assertEqual("svc:01:02", ed._selector("SOME/IP", "svc:01:02"))
        self.assertEqual("0:5:12", ed._selector("DBC", "0:05:12"))
        self.assertEqual("0:0:0", ed._selector("LIN", "000:00:000"))

    def test_ambiguous_rows_are_refused_rather_than_chosen_arbitrarily(self):
        duplicated = bus_bundle([
            {"target": "CAN", "edition": "1", "selector": "0:5:12", "role": "a"},
            {"target": "CAN", "edition": "1", "selector": "0:05:012", "role": "b"}])
        self.assert_refuses("MAPPING_UNRESOLVED", duplicated.mapping, "CAN", "1", "0:5:12")

    def test_inverse_requests_never_handed_back_a_forward_row(self):
        # FINDING F-4: `inverse` is an allow/deny switch plus a label on a hard-coded identifier
        # (edition6_candidate.py:620-635, where the only inverse resolution is
        # `{**matches[0], "direction": "inverse"}`); no inverse direction is resolved at all. Where
        # an inverse call is permitted it must not simply be the forward row.
        refused = refuse(self.bundle.mapping, "VSS", "1", "Vehicle.Speed", inverse=True)
        if refused is None:
            inverse = self.bundle.mapping("VSS", "1", "Vehicle.Speed", inverse=True)
            forward = self.bundle.mapping("VSS", "1", "Vehicle.Speed")
            self.assertNotEqual(forward, inverse,
                                "inverse=True returned the forward mapping row unchanged")
        else:
            self.assertEqual("INVERSE_REFUSED", refused)

    def test_compare_with_an_identical_bundle_reports_no_change(self):
        report = self.bundle.compare(make_bundle())
        self.assertEqual([], report["changed_or_removed_members"])
        self.assertEqual([], report["added_members"])
        self.assertEqual([], report["side_sections_changed"])
        self.assertFalse(report["types_changed"])
        self.assertFalse(report["reassessment_required"])
        self.assertEqual(report["old_contract_digest"], report["new_contract_digest"])
        self.assertEqual(self.bundle.contract_digest, report["old_contract_digest"])

    def test_added_members_are_not_breaking_for_the_old_consumer_but_removals_are(self):
        base = contract_document()
        extra = {"name": "extra", "type": "uint8", "kind": "property", "access": "read",
                 "wire": {"order": "little", "maxBytes": 1}}
        grown = make_bundle(contract={**base, "members": base["members"] + [extra]})
        forward = self.bundle.compare(grown)
        self.assertEqual(["extra"], forward["added_members"])
        self.assertEqual([], forward["changed_or_removed_members"])
        self.assertFalse(forward["reassessment_required"])
        back = grown.compare(self.bundle)
        self.assertEqual(["extra"], back["changed_or_removed_members"])
        self.assertEqual([], back["added_members"])
        self.assertTrue(back["reassessment_required"])
        self.assertEqual(forward["new_contract_digest"], back["old_contract_digest"])
        self.assertEqual(forward["old_contract_digest"], back["new_contract_digest"])

    def test_changed_member_definition_is_breaking(self):
        base = contract_document()
        edited = {**base, "members": [
            ({**m, "range": ["0", "999"]} if m["name"] == "rw" else m)
            for m in base["members"]]}
        report = self.bundle.compare(make_bundle(contract=edited))
        self.assertEqual(["rw"], report["changed_or_removed_members"])
        self.assertEqual("BREAKING", report["member_compatibility"])
        self.assertTrue(report["reassessment_required"])
        self.assertEqual([], report["added_members"])

    def test_type_table_changes_are_breaking_even_with_identical_members(self):
        base = contract_document()
        types = copy.deepcopy(base["types"])
        next(t for t in types if t["name"] == "speed")["denominator"] = 100
        report = self.bundle.compare(make_bundle(contract={**base, "types": types}))
        self.assertTrue(report["types_changed"])
        self.assertEqual("BREAKING", report["member_compatibility"])
        self.assertEqual([], report["changed_or_removed_members"])
        self.assertTrue(report["reassessment_required"])

    def test_side_section_changes_require_reassessment_without_breaking_members(self):
        report = self.bundle.compare(make_bundle(profiles=["motion"], mapping=[]))
        self.assertEqual("COMPATIBLE", report["member_compatibility"])
        self.assertEqual({"mapping", "profiles"}, set(report["side_sections_changed"]))
        self.assertTrue(report["reassessment_required"])
        self.assertEqual([], report["changed_or_removed_members"])

    def test_format_and_contract_sections_are_never_listed_as_side_sections(self):
        report = self.bundle.compare(make_bundle(format="oaif/5.0.0"))
        self.assertNotIn("format", report["side_sections_changed"])
        self.assertNotIn("contract", report["side_sections_changed"])
        self.assertFalse(report["reassessment_required"])

    def test_comparison_across_contract_ids_is_refused(self):
        other = make_bundle(contract={**contract_document(), "id": "different.id"})
        self.assert_refuses("IDENTITY", self.bundle.compare, other)

    def test_comparison_report_carries_no_affirmative_claim(self):
        assert_no_affirmative_claim(self, self.bundle.compare(make_bundle()))


# ==========================================================================
# Group 9 - fixed-point conversion and the scalar wire subset
# ==========================================================================
class FixedPointTests(RefusalTestCase):
    def setUp(self):
        self.bundle = make_bundle()

    def test_raw_to_physical_round_trips_exactly_for_reject_rounding(self):
        for raw in (-32768, -1, 0, 1, 7, 123, 32767):
            with self.subTest(raw=raw):
                physical = self.bundle.fixed_physical("@speed", raw)
                self.assertIsInstance(physical, Fraction)
                self.assertEqual(raw, self.bundle.fixed_raw("@speed", physical))

    def test_physical_values_stay_exact_rationals(self):
        self.assertEqual(Fraction(123, 10), self.bundle.fixed_physical("@speed", 123))
        self.assertEqual(Fraction(-1, 2), self.bundle.fixed_physical("@near", -1))

    def test_guard_message_never_stringifies_an_operator_scale_physical(self):
        # A guard's message is an ordinary argument, so CPython builds it even when the condition
        # passes. Past 4,300 integer digits str() raises ValueError, which means interpolating the
        # value into the FIXED_FRACTION message turned a *successful* reject-rounding conversion
        # into an error -- and an error that main() does not catch, because it traps
        # CandidateRefusal only. This is the lock for that class, not for one line: the same shape
        # was found and fixed in the float64 Decimal guard, where
        # test_absurdly_large_integers_are_refused_before_string_conversion reproduces it.
        huge = 10 ** 5000
        self.assertGreater(huge.bit_length(), 4300)  # str(huge) itself is what the limit forbids
        for physical in (huge, Fraction(huge, 3), Decimal(huge)):
            with self.subTest(kind=type(physical).__name__):
                try:
                    self.bundle.fixed_raw("@speed", physical)
                except ed.CandidateRefusal as exc:
                    # Refusing on the int16 storage domain is the correct outcome; the point of the
                    # case is only that the guard's own message never becomes the failure mode.
                    self.assertIsNotNone(TOKEN.fullmatch(exc.code), exc.code)
                except (ValueError, OverflowError) as exc:
                    self.fail(f"a passing guard stringified its value: {exc!r}")

    def test_conversion_is_strictly_monotonic_in_the_raw_domain(self):
        raws = [-4000, -1200, -3, 0, 91, 200, 12345]
        physicals = [self.bundle.fixed_physical("@speed", raw) for raw in raws]
        self.assertEqual(sorted(physicals), physicals)
        self.assertEqual(len(set(physicals)), len(physicals))
        self.assertEqual(raws, [self.bundle.fixed_raw("@speed", p) for p in physicals])

    def test_fixed_conversion_refuses_types_that_are_not_fixed(self):
        for name in ("@mode", "uint16", "@nosuch", "@rec"):
            with self.subTest(name=name):
                self.assert_refuses("FIXED_TYPE", self.bundle.fixed_physical, name, 1)
                self.assert_refuses("FIXED_TYPE", self.bundle.fixed_raw, name, Fraction(1))

    def test_negative_offset_is_applied_in_both_directions(self):
        self.assertEqual(Fraction(-40), self.bundle.fixed_physical("@temp", 0))
        self.assertEqual(0, self.bundle.fixed_raw("@temp", Fraction(-40)))
        self.assertEqual(4, self.bundle.fixed_raw("@temp", Fraction(-39)))
        # raw -1 -> -1/4 - 40, exactly, never a binary float.
        self.assertEqual(Fraction(-161, 4), self.bundle.fixed_physical("@temp", -1))

    def test_fixed_physical_is_monotonic_with_a_negative_offset(self):
        raws = range(-128, 128, 17)
        physicals = [self.bundle.fixed_physical("@temp", raw) for raw in raws]
        self.assertEqual(sorted(physicals), physicals)

    def test_rounding_reject_refuses_unrepresentable_physical_values(self):
        self.assert_refuses("FIXED_FRACTION", self.bundle.fixed_raw, "@speed", Fraction(123, 7))
        self.assert_refuses("FIXED_FRACTION", self.bundle.fixed_raw, "@speed", Decimal("1.05"))
        self.assertEqual(15, self.bundle.fixed_raw("@speed", Decimal("1.5")))

    def test_rounding_nearest_lands_on_the_closest_representable_raw(self):
        for request in (Fraction(1), Fraction(4), Fraction(7, 2), Fraction(-8), Fraction(0),
                        Decimal("2.5")):
            with self.subTest(request=str(request)):
                raw = self.bundle.fixed_raw("@near", request)
                got = self.bundle.fixed_physical("@near", raw)
                for neighbour in (raw - 1, raw + 1):
                    if -32768 <= neighbour <= 32767:
                        alt = self.bundle.fixed_physical("@near", neighbour)
                        self.assertLessEqual(abs(got - Fraction(request)),
                                             abs(alt - Fraction(request)))

    def test_rounding_floor_never_exceeds_the_requested_value(self):
        for request in (Fraction(-40), Fraction(-39), Fraction(-9), Fraction(-17, 2),
                        Decimal("-39.9")):
            with self.subTest(request=str(request)):
                raw = self.bundle.fixed_raw("@temp", request)
                self.assertLessEqual(self.bundle.fixed_physical("@temp", raw),
                                     Fraction(request))

    def test_storage_width_is_enforced_after_rounding(self):
        self.assert_refuses("INTEGER_VALUE", self.bundle.fixed_raw, "@temp", Fraction(10**6))
        self.assert_refuses("INTEGER_VALUE", self.bundle.fixed_raw, "@speed", Fraction(-10**6))

    def test_non_numeric_physical_inputs_are_refused_not_coerced(self):
        for value in (True, False, "1.5", None, [], {}, b"1", Fraction, 1 + 0j, object()):
            with self.subTest(value=type(value).__name__):
                self.assert_refuses("FIXED_VALUE", self.bundle.fixed_raw, "@speed", value)

    def test_unconvertible_rationals_are_refused_rather_than_raising(self):
        for value in (Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity")):
            with self.subTest(value=str(value)):
                self.assert_refuses("FIXED_VALUE", self.bundle.fixed_raw, "@speed", value)


class WireCodecTests(RefusalTestCase):
    def setUp(self):
        self.bundle = make_bundle()

    def purpose_for(self, name):
        member = self.bundle.member(name)
        if member["kind"] in ("event", "stream"):
            return "payload"
        return "read" if "read" in str(member.get("access", "read")) else "write"

    def encode(self, name, value):
        return self.bundle.encode_scalar(
            name, value, purpose=self.purpose_for(name),
            quality="good" if "quality" in self.bundle.member(name) else None)

    def decode(self, name, raw):
        return self.bundle.decode_scalar(
            name, raw, purpose=self.purpose_for(name),
            quality="good" if "quality" in self.bundle.member(name) else None)

    def test_scalar_round_trip_preserves_exact_values(self):
        for name, value in (("speed", 123), ("temp", -40), ("rw", 1000), ("mode", 7),
                            ("flg", 5), ("flag", True), ("flag", False), ("u64", 2**64 - 1),
                            ("i64", -2**63), ("ts", 1234567890123), ("dur", -7)):
            with self.subTest(member=name):
                raw = self.encode(name, value)
                self.assertIsInstance(raw, bytes)
                self.assertEqual(value, self.decode(name, raw))
                self.assertEqual(raw, self.encode(name, self.decode(name, raw)))

    def test_wire_width_is_the_declared_storage_width(self):
        # Each member carries a type whose width the fixture states independently of the
        # module: bool 1, uint8 1, int8 1, uint16 2, int16 2, float16 2, float32 4, int64 8.
        for name, value, width in (("flag", True, 1), ("mode", 1, 1), ("flg", 1, 1),
                                   ("temp", 1, 1), ("rw", 1, 2), ("speed", 1, 2),
                                   ("u64", 1, 8), ("i64", 1, 8), ("ts", 1, 8), ("dur", 1, 8),
                                   ("f32", 1, 4), ("f16", 1, 2)):
            with self.subTest(member=name):
                self.assertEqual(width, len(self.encode(name, value)))
                self.assertEqual(width, self.bundle._scalar_codec(
                    self.bundle.member(name)).size)

    def test_byte_order_follows_the_declaration(self):
        little = self.encode("u64", 1)
        big = self.encode("ts", 1)
        self.assertEqual(b"\x01" + b"\x00" * 7, little)
        self.assertEqual(b"\x00" * 7 + b"\x01", big)
        self.assertEqual(little, bytes(reversed(big)))

    def test_distinct_values_produce_distinct_bytes(self):
        seen = {self.encode("rw", value) for value in range(300)}
        self.assertEqual(300, len(seen))

    def test_boolean_wire_accepts_only_zero_and_one(self):
        self.assertTrue(self.decode("flag", b"\x01"))
        self.assertFalse(self.decode("flag", b"\x00"))
        for raw in (b"\x02", b"\xff", b"\x80"):
            with self.subTest(raw=raw):
                self.assert_refuses("WIRE_BOOL", self.bundle.decode_scalar, "flag", raw,
                                   purpose="read")
        for raw in (b"", b"\x01\x00"):
            with self.subTest(raw=raw):
                self.assert_refuses("WIRE_SIZE", self.bundle.decode_scalar, "flag", raw,
                                   purpose="read")

    def test_wrong_wire_length_is_refused(self):
        for raw in (b"", b"\x01", b"\x01\x02\x03", b"\x01" * 5):
            with self.subTest(size=len(raw)):
                self.assert_refuses("WIRE_SIZE", self.bundle.decode_scalar, "rw", raw,
                                   purpose="read")

    def test_non_bytes_wire_input_is_refused(self):
        for raw in ("ab", [1], None, bytearray(b"\x01\x00"), memoryview(b"\x01\x00")):
            with self.subTest(raw=repr(raw)):
                self.assert_refuses("WIRE_SIZE", self.bundle.decode_scalar, "rw", raw,
                                   purpose="read")

    def test_types_without_a_scalar_codec_are_refused_not_framed(self):
        self.assert_refuses("WIRE_UNSUPPORTED", self.bundle.encode_scalar, "text", "hi",
                           purpose="read")
        self.assert_refuses("WIRE_UNSUPPORTED", self.bundle.encode_scalar, "noWire", 1,
                           purpose="read")
        self.assert_refuses("WIRE_UNSUPPORTED", self.bundle._scalar_codec,
                           self.bundle.member("stream1"))
        self.assert_refuses("WIRE_UNSUPPORTED", self.bundle.decode_scalar, "text", b"abcd",
                           purpose="read")

    def test_declared_max_bytes_below_the_codec_width_is_refused(self):
        self.assert_refuses("WIRE_SIZE", self.bundle.encode_scalar, "tight", 1, purpose="read")
        self.assert_refuses("WIRE_SIZE", self.bundle._scalar_codec,
                           self.bundle.member("tight"))

    def test_unsupported_type_kinds_are_refused_before_packing(self):
        self.assert_refuses("TYPE_UNSUPPORTED", self.bundle.encode_scalar, "weird", 1,
                           purpose="read")

    def test_validation_runs_before_encoding(self):
        self.assert_refuses("RANGE", self.bundle.encode_scalar, "rw", 1001, purpose="read")
        self.assert_refuses("INTEGER_VALUE", self.bundle.encode_scalar, "rw", 70000,
                           purpose="read")
        self.assert_refuses("MEMBER_ACCESS", self.bundle.encode_scalar, "temp", 0, purpose="read")
        self.assert_refuses("QUALITY", self.bundle.encode_scalar, "speed", 1, purpose="read")
        self.assert_refuses("UNKNOWN_MEMBER", self.bundle.encode_scalar, "ghost", 1,
                           purpose="read")

    def test_post_rounding_range_is_checked(self):
        # 65490 is inside @f16's declared range, but the nearest binary16 value above it is
        # 65504, which is outside. The encoder must refuse rather than emit an out-of-range
        # encoding.
        self.assert_refuses("RANGE", self.bundle.encode_scalar, "f16", 65490, purpose="read")
        self.assertLess(65490, 65500)
        self.assert_accepts(self.bundle.encode_scalar, "f16", 65000, purpose="read")

    def test_float_members_widen_integers_finding_f2(self):
        # FINDING F-2: the encoder calls float() on the value
        # (edition6_candidate.py:452), so an int survives the round trip in value but not in
        # kind, even though the docstring at :346 promises "No coercion".
        raw = self.bundle.encode_scalar("f32", 5, purpose="read")
        decoded = self.bundle.decode_scalar("f32", raw, purpose="read")
        self.assertEqual(5, decoded)
        self.assertIs(float, type(decoded))
        self.assertEqual(struct.pack("<f", 5.0), raw)

    def test_integer_members_are_not_widened_to_float(self):
        raw = self.bundle.encode_scalar("rw", 5, purpose="read")
        self.assertEqual(struct.pack("<H", 5), raw)
        self.assertIs(int, type(self.bundle.decode_scalar("rw", raw, purpose="read")))

    def test_decimal_inputs_pack_to_the_declared_format(self):
        self.assertEqual(struct.pack("<f", 1.5),
                         self.bundle.encode_scalar("f32", Decimal("1.5"), purpose="read"))

    def test_fixed_member_wire_carries_the_raw_storage_integer(self):
        raw = self.bundle.encode_scalar("speed", 123, purpose="read", quality="good")
        self.assertEqual(struct.pack("<h", 123), raw)
        self.assertEqual(123, self.bundle.decode_scalar("speed", raw, purpose="read",
                                                        quality="good"))

    def test_enum_and_flags_members_pack_their_declared_bit_width(self):
        self.assertEqual(struct.pack("<B", 7), self.bundle.encode_scalar("mode", 7,
                                                                        purpose="payload",
                                                                        quality="good"))
        self.assertEqual(struct.pack("<B", 5), self.bundle.encode_scalar("flg", 5,
                                                                        purpose="read"))


# ==========================================================================
# Group 10 - the command line surface
# ==========================================================================
class CommandLineTests(RefusalTestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="zarc-genb-")
        self.dir = pathlib.Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.empty = self.dir / "empty-checkout"
        self.empty.mkdir()

    def run_main(self, payload, extra=(), compare=None):
        path = self.dir / "bundle.json"
        path.write_bytes(payload)
        argv = ["--specification-dir", str(self.empty), "--verifier-dir", str(self.empty),
                "--interpreter", str(pathlib.Path(sys.executable)), *extra, str(path)]
        if compare is not None:
            other = self.dir / "other.json"
            other.write_bytes(compare)
            argv += ["--compare", str(other)]
        buffer = io.StringIO()
        with mock.patch("sys.stdout", buffer):
            code = ed.main(argv)
        return code, buffer.getvalue()

    def test_failure_exits_nonzero_with_one_machine_readable_object(self):
        code, text = self.run_main(b'{"format": "oaif/5.0.0"}')
        self.assertEqual(2, code)
        report = json.loads(text)
        self.assertIsInstance(report, dict)
        self.assertEqual("REFUSED", report["status"])
        self.assertTrue(TOKEN.fullmatch(report["code"]))
        self.assertTrue(set(report) >= {"status", "code", "detail", "format", "authority"})

    def test_malformed_bundle_documents_are_reported_as_refusals(self):
        for payload in (b"{", b'{"format": "oaif/6.0.0"', b'{"a": 1, "a": 2}', b"[1]",
                        b'{"format": 5}', b'{"format": null}'):
            with self.subTest(payload=payload[:20].decode("latin-1")):
                code, text = self.run_main(payload)
                self.assertEqual(2, code)
                self.assertEqual("REFUSED", json.loads(text)["status"])
                self.assertNotIn("CANDIDATE_ADMITTED", text)

    def test_foreign_editions_are_named_as_edition_refusals(self):
        for doc in ({"format": "oaif/5.0.0"}, {"format": "oaif/7.0.0"}, {"format": "other"},
                    {}, {"format": "oaif/6.0.0.1"}):
            with self.subTest(doc=repr(doc)):
                code, text = self.run_main(json.dumps(doc).encode("utf-8"))
                self.assertEqual(2, code)
                self.assertEqual("EDITION_REFUSED", json.loads(text)["code"])

    def test_refusal_report_never_contains_an_adoption_or_conformance_claim(self):
        code, text = self.run_main(b'{"format": "oaif/5.0.0"}')
        for word in AFFIRMATIVE_WORDS:
            self.assertIsNone(re.search(rf"(?<![A-Z_]){word}(?![A-Z_])", text.upper()),
                              f"CLI output asserts {word}")
        report = json.loads(text)
        for key, value in report["authority"].items():
            self.assertTrue(value.startswith("NOT_"), f"{key} = {value}")
        self.assertEqual(2, code)

    def test_bad_timeout_is_reported_before_any_verifier_runs(self):
        with mock.patch.object(subprocess, "run") as spy:
            code, text = self.run_main(
                json.dumps({"format": "oaif/6.0.0", "mapping": []}).encode("utf-8"),
                extra=["--timeout", "0"])
        self.assertEqual(2, code)
        self.assertEqual("VERIFIER_TIMEOUT_CONFIGURATION", json.loads(text)["code"])
        self.assertFalse(spy.called)

    def test_cli_and_library_report_the_same_code_for_the_same_input(self):
        payload = b'{"format": "oaif/5.0.0"}'
        _, text = self.run_main(payload)
        printed = json.loads(text)["code"]
        env = ed.CandidateEnvironment(self.empty, self.empty, pathlib.Path(sys.executable), 30)
        self.assertEqual(refuse(env.admit, payload), printed)

    def test_compare_flag_does_not_change_the_refusal_of_an_unadmittable_bundle(self):
        code, text = self.run_main(b'{"format": "oaif/5.0.0"}', compare=b'{"format": "5"}')
        self.assertEqual(2, code)
        self.assertEqual("EDITION_REFUSED", json.loads(text)["code"])

    def test_no_bundle_can_be_admitted_on_this_host_without_a_provisioned_verifier(self):
        # Tripwire against a future test or caller quietly reporting an admission: with the
        # real (unpinned) checkout nothing reaches the report surface.
        doc = {"format": "oaif/6.0.0", "mapping": [],
               "contract": {"id": "x", "version": "1", "members": [], "types": []}}
        code, text = self.run_main(json.dumps(doc).encode("utf-8"))
        self.assertEqual(2, code)
        self.assertNotIn("CANDIDATE_ADMITTED", text)
        self.assertNotIn('"comparison"', text)


# ==========================================================================
# Group 11 - module-level claims checkable without running the adapter
# ==========================================================================
class ModuleClaimTests(RefusalTestCase):
    def setUp(self):
        self.source = MODULE_PATH.read_text(encoding="utf-8")
        self.tree = ast.parse(self.source)

    def _in_repo_targets(self):
        """Every repository module the candidate binds, as a dotted target.

        Spelling is not the rule: `from pkg import name` reaches `pkg.name`, and that is what a
        surface claim has to be measured against. A relative import is refused rather than resolved
        here -- the candidate states no in-package side channel, so one appearing is itself the
        finding.
        """
        reached = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                reached.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                self.assertEqual(0, node.level, "the candidate gained a relative import; its "
                                                "documented surface states absolute targets only")
                reached.update(f"{node.module}.{alias.name}" for alias in node.names)
        return {name for name in reached if name.startswith("engineering")}

    def test_no_third_party_or_network_library_is_imported(self):
        roots = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                roots.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                roots.add(node.module.split(".")[0])
        stdlib_only = {"__future__", "argparse", "base64", "dataclasses", "decimal",
                       "fractions", "hashlib", "json", "math", "os", "pathlib", "re",
                       "struct", "subprocess", "sys", "tempfile", "typing"}
        # One in-repo read exists: `authority_pin_findings` imports the shipped authority record so
        # the module's typed pin copy is checked against it instead of being free to disagree
        # (commit f2ea14d5; `admit_genesis` refuses AUTHORITY_DRIFT from it). Adding "engineering"
        # to `stdlib_only` would have erased this rule, so the allowance is the exact dotted target
        # asserted below: any second in-repo module, or any non-stdlib third-party root, still fails.
        self.assertEqual(set(), roots - stdlib_only - {"engineering"},
                         "an import outside the documented set")
        self.assertEqual({"engineering.integration.oaif.authority"}, self._in_repo_targets(),
                         "the candidate's in-repo dependency surface changed; it may read exactly "
                         "the shipped authority record and nothing else")
        for forbidden in ("requests", "urllib", "http", "socket", "ssl", "pip", "git"):
            self.assertNotIn(forbidden, roots)

    def test_the_module_does_not_reference_the_edition_5_authority_surface(self):
        # "from engineering" and "import engineering" were spelling proxies for "reaches the
        # repository tree at all". f2ea14d5 ended that premise: the candidate now reads the shipped
        # authority record for one stated purpose -- pin identity agreement through
        # `authority_pin_findings`, which takes no verdict, conformance result or authorization --
        # and 1b07bd65 already pinned that third load-bearing use of the identity constants inside
        # this same class. The rule's substance is kept as identity rather than syntax: the
        # historical surface is still named and refused anywhere in the file, and every repository
        # target the module binds is enumerated exactly, so a fourth-era read fails here too.
        for marker in ("release_gates", "docs/upstream", "oaif-6.0.0",
                       "engineering.integration.oaif.consumer",
                       "engineering.integration.oaif.conformance",
                       "engineering.integration.oaif.negotiation",
                       "engineering.integration.oaif.crosscheck"):
            self.assertNotIn(marker, self.source)
        self.assertEqual({"engineering.integration.oaif.authority"}, self._in_repo_targets(),
                         "the candidate reaches an edition-6-surface module other than the shipped "
                         "authority record")

    def test_the_module_ships_no_redistributed_upstream_bytes(self):
        # The comment at edition6_candidate.py:42 ("Nothing from the publication-blocked
        # specification is redistributed here.") promises the 40-hex constants are identities only.
        # Ten such literals exist in the module at this revision. The count is proved here because
        # the walk is otherwise vacuous: rewriting the literals so `re.findall` returns nothing
        # left this leg printing `Ran 1 test ... OK` without executing the assertion once.
        literals = re.findall(r'"([0-9a-f]{40})"', self.source)
        self.assertGreater(len(literals), 1,
                           "no 40-hex literal is left in the module, so this leg certifies "
                           "nothing about redistributed upstream bytes")
        for literal in literals:
            self.assertNotIn(literal, self.source.replace(f'"{literal}"', ""))

    def test_module_file_is_lf_utf8_and_newline_terminated(self):
        raw = MODULE_PATH.read_bytes()
        self.assertNotIn(b"\r\n", raw)
        self.assertTrue(raw.endswith(b"\n"))
        raw.decode("utf-8")

    def test_every_report_field_key_is_lowercase_snake_case(self):
        bundle = make_bundle()
        for label, report in (("summary", bundle.summary()),
                              ("compare", bundle.compare(make_bundle()))):
            with self.subTest(report=label):
                # 15 keys in `summary`, 9 in `compare` at this revision. Without this the leg
                # passes on an empty report: making `compare` return `{}` left it printing
                # `Ran 1 test ... OK` with the key rule never applied.
                self.assertGreater(len(report), 1,
                                   f"the {label} report carries no field, so the naming rule "
                                   "below is asserted over nothing")
                for key in report:
                    self.assertIsNotNone(re.fullmatch(r"[a-z][a-z0-9_]*", key), key)

    def test_specification_identity_constants_are_verified_at_one_named_site(self):
        # GEN-TEST-B originally recorded these constants as CARRIED BUT NEVER VERIFIED: they appeared
        # only in their assignment and in the report literal, so the module asserted an upstream
        # identity it never checked. That case asserted "every use is a report line" and its comment
        # said a future load-bearing use must make it fail and be re-read rather than deleted.
        # PR #1752 did exactly that: admit_genesis() now compares the constants against the provisioned
        # checkout. The original claim is therefore superseded here, not quietly relaxed -- the
        # enumeration below still refuses any third kind of use.
        # Uses are classified from the AST, never from pinned line numbers. The refusal-text pass
        # shifted this file by ~18 lines and would have broken a line-number form of the same claim
        # for a reason that had nothing to do with the claim.
        import ast
        checked_args = {"SPECIFICATION", "SPECIFICATION_TREE", "VERIFIER", "VERIFIER_TREE"}
        tree = ast.parse(self.source)
        checker = next((n for n in ast.walk(tree)
                        if isinstance(n, ast.FunctionDef) and n.name == "_check_checkout"), None)
        self.assertIsNotNone(checker, "_check_checkout is gone; the identity claim needs re-reading")
        self.assertTrue(any(isinstance(n, ast.Compare) for n in ast.walk(checker)),
                        "_check_checkout no longer compares anything")
        verified = set()
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == "_check_checkout"):
                for arg in node.args[1:]:
                    verified.update(x.id for x in ast.walk(arg)
                                    if isinstance(x, ast.Name) and x.id in checked_args)
        report_lines, other = set(), set()
        agreement_names: set[str] = set()
        check_lines = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "_check_checkout":
                check_lines.update(x.lineno for x in ast.walk(node) if hasattr(x, "lineno"))
        # A third load-bearing kind was added by the authority-consolidation pass: the constants are
        # also compared against `authority.json` inside `authority_pin_findings`, so the typed copy
        # in this module cannot silently disagree with the record the package ships. That is a new
        # use of the kind this case was written to catch, so it is enumerated by name and pinned
        # exactly rather than absorbed -- a fourth kind still has to be re-read.
        agreement = next((n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
                          and n.name == "authority_pin_findings"), None)
        self.assertIsNotNone(agreement,
                             "authority_pin_findings is gone; the record-agreement claim needs re-reading")
        agreement_lines = (set() if agreement is None
                           else set(range(agreement.lineno, agreement.end_lineno + 1)))
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
                    and node.id in ("SPECIFICATION", "SPECIFICATION_TREE")):
                continue
            if node.lineno in check_lines:
                continue
            line = self.source.splitlines()[node.lineno - 1]
            if re.match(r'\s*"(?:specification|specification_tree)": ', line):
                report_lines.add(node.lineno)
            elif node.lineno in agreement_lines:
                agreement_names.add(node.id)
            else:
                other.add((node.lineno, line.strip()[:60]))
        self.assertEqual({"SPECIFICATION", "SPECIFICATION_TREE", "VERIFIER", "VERIFIER_TREE"}, verified,
                         f"identity constants no longer all reach the checkout check: {sorted(verified)}")
        self.assertEqual(set(), other, f"identity constants used outside a report or the check: {sorted(other)}")
        self.assertEqual(2, len(report_lines), f"expected exactly the two report literals, got {report_lines}")
        self.assertEqual({"SPECIFICATION", "SPECIFICATION_TREE"}, agreement_names,
                         "authority_pin_findings no longer compares exactly the two specification "
                         f"identity constants against the record: {sorted(agreement_names)}")

    def test_references_under_src_are_enumerated_by_kind_tripwire(self):
        # Records every reference to this module in the shipped tree, split by KIND. An `import`
        # statement is a caller; a sentence of prose is not. Two earlier predicates were wrong:
        # a whole-file substring scan called a docstring mention a caller, and the first AST
        # version read only `ImportFrom.module`, which is empty-headed for `from pkg import name`
        # -- so tooling/verification/oaif6_candidate.py, a caller since #1752, was filed as prose.
        # Aliases are resolved into dotted names now, relative imports included.
        # A failure means a new reference exists: re-verify GEN-TEST-B section 5 rather than editing
        # the expected sets. The enumeration is exact on purpose -- a new importer is a scope change.
        import ast
        target = "engineering.integration.oaif.edition6_candidate"
        importers, prose, edges = [], [], {}
        for path in sorted((ROOT / "src").rglob("*.py")):
            relative = path.relative_to(ROOT / "src").with_suffix("")
            origin = ".".join(relative.parts[:-1] if path.name == "__init__.py" else relative.parts)
            text = path.read_text(encoding="utf-8", errors="ignore")
            package = path.parent.relative_to(ROOT / "src").parts
            names = set()
            for node in ast.walk(ast.parse(text)):
                if isinstance(node, ast.Import):
                    names.update(alias.name for alias in node.names)
                elif isinstance(node, ast.ImportFrom):
                    if node.level == 0:
                        base = node.module or ""
                    else:
                        owners = package[:len(package) - (node.level - 1)] if node.level > 1 else package
                        base = ".".join(list(owners)
                                        + (node.module.split(".") if node.module else []))
                    names.add(base)
                    names.update(f"{base}.{alias.name}" for alias in node.names)
            edges[origin] = {name for name in names if name.startswith("engineering.")}
            if path == MODULE_PATH or "edition6_candidate" not in text:
                continue
            rel = str(path.relative_to(ROOT)).replace("\\", "/")
            direct = any(name == target or name.endswith(".edition6_candidate") for name in names)
            (importers if direct else prose).append(rel)
        # edition6_capture_projection.py left this list on 2026-12-28 when its two
        # engineering.simulation imports were removed: it now takes the capture codec as an
        # argument and no longer names edition6_candidate either, so it is not scanned here.
        # The change narrows the allowlist (four direct importers became three); nothing gained reach.
        self.assertEqual(["src/engineering/integration/oaif/edition6_data_projection.py",
                          "src/engineering/tooling/verification/oaif6_can_binding.py",
                          "src/engineering/tooling/verification/oaif6_candidate.py"], importers,
                         f"unexpected importers: {importers}")
        # The second prose-only mention is the vendor generator: it cites `edition6_candidate
        # ._SPEC_FILES` and `GENESIS_PIN` as the measured reason each edition-6 path is classified
        # executed rather than documented. It names the candidate to explain a decision; it does not
        # read it, so it stays prose and the import census above is untouched.
        # Three further prose entries arrived with the rest of the edition-6 family, each verified by
        # reading its site, and none of them is an import:
        #   `authority.py:562` is the `verifier_identity` docstring naming where the verifier tree
        #     identity IS checked (3cc286ec); the record states the boundary, it does not read the
        #     candidate, and the candidate is the one-way reader there.
        #   `edition6_responsibility_map.py:85` is the `contract` row's `anchor=` value (92ede8c5):
        #     the map's whole purpose is naming the module that owns a concept, so the candidate path
        #     is load-bearing data in a record that imports nothing.
        #   `edition6_timing_boundary.py:325` is the provenance comment stating which revision pins
        #     the transcribed arithmetic (78c4f314); it cites `SPECIFICATION`/`VERIFIER` as names in
        #     prose and reaches no object.
        # GEN-TEST-B.md is not in this checkout, so its section 5 could not be re-read here; the
        # importer list -- the scope-bearing half -- is unchanged, and this list stays an exact
        # enumeration that fails on the next new reference.
        self.assertEqual(["src/engineering/integration/oaif/authority.py",
                          "src/engineering/integration/oaif/edition6_responsibility_map.py",
                          "src/engineering/integration/oaif/edition6_timing_boundary.py",
                          "src/engineering/simulation/oaif6_can_binding.py",
                          "src/engineering/tooling/verification/oaif6_vendor.py"], prose,
                         f"unexpected prose-only mentions: {prose}")
        # The candidate is reachable as a product command surface now, which is what the wiring was
        # for: exactly these three catalogued commands. The claim that survives -- and which the old
        # `cli.py` text scan never actually tested, because dispatch is by catalog row and that scan
        # passed vacuously -- is that command reach is not production reach. The exact reference sets
        # above only see a file that names this module, so the import graph is walked: no module in a
        # runtime package may reach the candidate layer even transitively. The graph is built here
        # rather than taken from the layering gate, because that gate resolves `from pkg import
        # submodule` onto the package `__init__` and a probe edge proved it misses this case.
        # The one edition-6 name a runtime package does reach is the pre-existing,
        # candidate-agnostic `engineering.simulation.oaif6_can_binding`, listed as prose above and
        # deliberately outside this layer.
        from engineering.tooling.catalog import TOOLS
        # Census by edition prefix AND by the retired one. Filtering only on the current release's
        # spelling is how this claim would have gone blind: at 5.0.0 the two generator rows were
        # `oaif5_vendor` and `oaif5_corpus_census`, so they sat outside this filter and the exact set
        # below read as though the edition-6 surface had three rows. After the carrier rename they
        # appear -- and a row must never be reachable merely because its name changed.
        self.assertEqual(set(), {name for name in TOOLS if name.startswith("oaif5_")},
                         "a row still carries the retired release in its name")
        rows = {name: tool for name, tool in TOOLS.items() if name.startswith("oaif6_")}
        self.assertEqual({"oaif6_candidate", "oaif6_can_binding", "oaif6_data_projection",
                          "oaif6_corpus_census", "oaif6_vendor"}, set(rows),
                         "the oaif6 command surface changed: re-verify GEN-WP-04 section 3")
        # The three demonstration forwards are product commands; the vendor and the corpus census are
        # verification forwards, because a command surface must not ship the generator that rewrites
        # the authority it reads.
        self.assertEqual({"oaif6_candidate", "oaif6_can_binding", "oaif6_data_projection",
                          "oaif6_corpus_census"},
                         {name for name, tool in rows.items() if tool.domain == "oaif"},
                         f"an oaif6 row changed domain without review: {rows}")
        for name, tool in rows.items():
            self.assertTrue(tool.executable, f"{name} stopped being an executable forward: {tool}")
            self.assertEqual(f"engineering.tooling.verification.{name}", tool.module,
                             f"{name} stopped being the thin wrapper its row names")
        # The layer a runtime package must never reach, transitively: the candidate and its two
        # product surfaces, their three tooling forwards, and now the two generators. Vendoring and
        # recounting are build-time acts; nothing in services, platform, the local exchange or the
        # pipeline may pull them in at runtime.
        layer = {"engineering.integration.oaif.edition6_candidate",
                 "engineering.integration.oaif.edition6_data_projection",
                 "engineering.tooling.verification.oaif6_candidate",
                 "engineering.tooling.verification.oaif6_can_binding",
                 "engineering.tooling.verification.oaif6_data_projection",
                 "engineering.tooling.verification.oaif6_vendor",
                 "engineering.tooling.verification.oaif6_corpus_census"}
        runtime = ("engineering.services", "engineering.platform", "engineering.local_exchange",
                   "engineering.pipeline")

        def closure(start):
            seen, queue = {start}, [start]
            while queue:
                for nxt in edges.get(queue.pop(), ()):
                    if nxt not in seen:
                        seen.add(nxt)
                        queue.append(nxt)
            return seen

        prefixes = tuple(name + "." for name in runtime)
        reached = {}
        for name in edges:
            if name not in runtime and not name.startswith(prefixes):
                continue
            hit = sorted(closure(name) & layer)
            if hit:
                reached[name] = hit
        self.assertEqual({}, reached,
                         f"the candidate layer is reachable from a runtime package: {reached}")


# ==========================================================================
# Group 12 - measured defects kept as expected failures (not pass claims)
# ==========================================================================
class Edition6DefectTests(RefusalTestCase):
    """Canaries for measured defects. Each is an expected failure, i.e. a documented bug.

    They exist so a fix is noticed: when the module is corrected, the test starts passing and
    unittest reports it as an unexpected success.
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="zarc-genb-")
        self.dir = pathlib.Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.bundle = make_bundle()

    def test_mapping_resolves_across_target_families(self):
        # `mapping()` normalizes each row with the *queried* target instead of the row's own
        # target, so on a bundle that mixes bus rows with VSS rows any bus lookup dies with
        # SELECTOR. `admit()` normalizes with row["target"] (line 277), so the two disagree.
        mixed = make_bundle(mapping=[{"target": "CAN", "edition": "1", "selector": "0:5:12"},
                                    {"target": "VSS", "edition": "1",
                                     "selector": "Vehicle.Speed"}])
        self.assertEqual({"target": "CAN", "edition": "1", "selector": "0:5:12"},
                         mixed.mapping("CAN", "1", "0:5:12"))

    def test_fixed_point_declarations_that_are_not_rational_are_refused(self):
        # The strict parser admits floats into the type table, and then the fixed-point
        # conversion either degrades to a binary float or raises AttributeError instead of
        # answering with a refusal code.
        self.assertEqual("FIXED_TYPE", refuse(self.bundle.fixed_physical, "@lossy", 5))
        code = refuse(self.bundle.fixed_raw, "@lossy", Fraction(11, 2))
        self.assertIn(code, {"FIXED_VALUE", "FIXED_TYPE"})


# ==========================================================================
# Group 13 - the three outcomes: parse, admission, support (Z-WP03)
# ==========================================================================
class OutcomeSeparationTests(RefusalTestCase):
    """Well-formed bytes, admitted semantics and supported runtime are three separate answers.

    The report surface is what a caller logs, so the test that matters is that a document can be
    readable and refused, refused and still candidate-only-supported, and admitted and still
    candidate-only-supported. Expected canonical bytes and digests are written from the profile
    recipe here, never read back out of the module under test.
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="zarc-outcomes-")
        self.dir = pathlib.Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.checkout = Checkout(self.dir)
        self.doc = {"format": "oaif/6.0.0",
                    "contract": {"id": "zarc.genb", "version": "1", "members": [], "types": []},
                    "mapping": [{"target": "CAN", "edition": "1", "selector": "0:5:12"}]}
        self.source = json.dumps(self.doc).encode("utf-8")
        self.foreign = json.dumps({"format": "oaif/5.0.0", "contract": {}}).encode("utf-8")
        self.broken = b'{"format": "oaif/6.0.0", "contract": {'

    @staticmethod
    def response(document):
        """The verifier's success shape for `document`, computed inside the test."""
        bundle = json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8")
        contract = json.dumps(document["contract"], sort_keys=True,
                              separators=(",", ":")).encode("utf-8")
        return {"bundle": base64.b64encode(bundle).decode("ascii"),
                "contract": base64.b64encode(contract).decode("ascii"),
                "digest": sha256_digest(bundle)}

    def assess(self, source, fake):
        env = self.checkout.environment()
        spec, verifier = self.checkout.patchers()
        with spec, verifier, mock.patch.object(ed, "subprocess", fake):
            return env.assess(source)

    def test_the_parse_leg_is_silent_about_edition_and_about_support(self):
        cases = {b"": "INVALID_JSON", self.broken: "INVALID_JSON",
                 b'{"a": 1, "a": 2}': "DUPLICATE_KEY", b"[1, 2]": "DOCUMENT_OBJECT",
                 "a string": "DOCUMENT_LIMIT",
                 b"x" * (ed.MAX_BYTES + 1): "DOCUMENT_LIMIT"}
        for raw, code in cases.items():
            with self.subTest(input=repr(raw)[:40]):
                outcome = ed.parse_well_formed(raw)
                self.assertEqual(ed.PARSE_MALFORMED, outcome["parse"])
                self.assertEqual(code, outcome["code"])
                self.assertIsNone(outcome["document"])
                self.assertNotIn("admission", outcome)
                self.assertNotIn("runtime_support", outcome)
        for raw in (self.source, self.foreign, b'{"format": "oaif/3.0.0"}'):
            outcome = ed.parse_well_formed(raw)
            with self.subTest(well_formed=repr(raw)[:40]):
                self.assertEqual(ed.PARSE_WELL_FORMED, outcome["parse"])
                self.assertIsNone(outcome["code"])
                self.assertIsInstance(outcome["document"], dict)

    def test_bytes_that_never_parse_are_not_reported_as_an_admission_refusal(self):
        fake = VerifierResponseTests.FakeProcess(self.response(self.doc))
        outcome = self.assess(self.broken, fake)
        self.assertEqual(ed.PARSE_MALFORMED, outcome["parse"])
        self.assertEqual("INVALID_JSON", outcome["code"])
        self.assertEqual(ed.ADMISSION_NOT_ASSESSED, outcome["admission"])
        self.assertEqual("INVALID_JSON", outcome["admission_code"])
        self.assertIsNone(outcome["digest"])
        self.assertFalse(fake.calls, "a checker ran over bytes this build cannot read")

    def test_a_well_formed_foreign_edition_is_refused_before_the_verifier_runs(self):
        fake = VerifierResponseTests.FakeProcess(self.response(self.doc))
        outcome = self.assess(self.foreign, fake)
        self.assertEqual(ed.PARSE_WELL_FORMED, outcome["parse"])
        self.assertEqual(ed.ADMISSION_REFUSED, outcome["admission"])
        self.assertEqual("EDITION_REFUSED", outcome["admission_code"])
        self.assertIsNone(outcome["digest"])
        self.assertFalse(fake.calls, "a foreign edition reached the Edition 6 verifier")

    def test_an_admitted_bundle_reports_the_three_digests_it_claims(self):
        outcome = self.assess(self.source, VerifierResponseTests.FakeProcess(
            self.response(self.doc)))
        self.assertEqual(ed.PARSE_WELL_FORMED, outcome["parse"])
        self.assertEqual(ed.ADMISSION_ADMITTED, outcome["admission"])
        self.assertIsNone(outcome["admission_code"])
        bundle = json.dumps(self.doc, sort_keys=True, separators=(",", ":")).encode("utf-8")
        contract = json.dumps(self.doc["contract"], sort_keys=True,
                              separators=(",", ":")).encode("utf-8")
        self.assertEqual(sha256_digest(self.source), outcome["digest"])
        self.assertEqual(sha256_digest(bundle), outcome["bundle_digest"])
        self.assertEqual(sha256_digest(contract), outcome["contract_digest"])
        self.assertNotEqual(outcome["digest"], outcome["bundle_digest"])

    def test_an_admission_that_is_not_a_digest_still_answers_refused(self):
        fake = VerifierResponseTests.FakeProcess({"error": "DEPENDENCY_PIN"})
        outcome = self.assess(self.source, fake)
        self.assertEqual(ed.PARSE_WELL_FORMED, outcome["parse"])
        self.assertEqual(ed.ADMISSION_REFUSED, outcome["admission"])
        self.assertEqual("DEPENDENCY_PIN", outcome["admission_code"])
        self.assertIsNone(outcome["digest"])

    def test_the_support_axis_is_a_constant_on_every_outcome(self):
        outcomes = [self.assess(self.broken, VerifierResponseTests.FakeProcess(
                        self.response(self.doc))),
                    self.assess(self.foreign, VerifierResponseTests.FakeProcess(
                        self.response(self.doc))),
                    self.assess(self.source, VerifierResponseTests.FakeProcess(
                        self.response(self.doc)))]
        self.assertEqual({ed.ADMISSION_NOT_ASSESSED, ed.ADMISSION_REFUSED,
                          ed.ADMISSION_ADMITTED}, {o["admission"] for o in outcomes})
        for outcome in outcomes:
            with self.subTest(admission=outcome["admission"]):
                self.assertEqual(ed.SUPPORT_CANDIDATE_ONLY, outcome["runtime_support"])
                self.assertNotIn("document", outcome)
                self.assertEqual({
                    "consumer_cutover": "NOT_AUTHORIZED",
                    "normative_admission": "NOT_APPROVED",
                    "rights_clearance": "NOT_RECORDED",
                    "release_authorization": "NOT_GRANTED",
                    "independent_review": "NOT_RUN",
                }, outcome["authority"])

    def test_the_three_axes_cannot_be_collapsed_into_one_vocabulary(self):
        tokens = {ed.PARSE_WELL_FORMED, ed.PARSE_MALFORMED, ed.ADMISSION_ADMITTED,
                  ed.ADMISSION_REFUSED, ed.ADMISSION_NOT_ASSESSED, ed.SUPPORT_CANDIDATE_ONLY}
        self.assertEqual(6, len(tokens),
                         "two axes now share a token; a reader cannot tell them apart")
        for outcome in (self.assess(self.broken, VerifierResponseTests.FakeProcess(
                self.response(self.doc))), self.assess(self.foreign,
                VerifierResponseTests.FakeProcess(self.response(self.doc)))):
            self.assertNotEqual(outcome["parse"], outcome["admission"])
            self.assertNotEqual(outcome["admission"], outcome["runtime_support"])


if __name__ == "__main__":
    unittest.main()
