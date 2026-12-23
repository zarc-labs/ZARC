# SPDX-License-Identifier: Apache-2.0
"""ZARC's canonical core scored against OAIF's published conformance corpus.

OAIF publishes a canonicalisation corpus (`conformance/manifest.json` plus `conformance/vectors/`)
whose expectations were produced by the reference implementation. Until this file, ZARC named none of
its 35 vectors: ZARC runs 22 vectors of its own authorship that overlap the published corpus by zero
ids, so a fully green ZARC suite said nothing about whether ZARC's canonicaliser reproduces the bytes
upstream actually ships.

This is a **profile-parity observation, not a conformance claim**, and the distinction is deliberate:

* Nothing here advances a pin. The corpus lives at the *observed* sibling OAIF revision and is read
  from the git object store; no vector byte is copied into ZARC, vendored, or added to
  `docs/governance/oaif-2-0-0-candidate-pin.json`. Upstream's `consumer_cutover` gate is
  `NOT_AUTHORIZED`, so accepting 4.0.0 bytes as authority is an owner decision, while measuring
  ZARC's reader against them is not.
* The corpus describes the `oaif-canonical-json/1` profile, which is dialect-independent: it pins how
  a document becomes bytes and a hash, not which key vocabulary an interface uses. A pass therefore
  says "ZARC canonicalises the way OAIF's own reference tool does" and says nothing about which
  grammar a contract instance is written in.
* `test_zarc_still_disclaims_conformance` keeps the disclaimer in code: the module that turns a
  contract into a consumer disposition must keep reporting `conformance_claim: NONE`, so no downstream
  reader can mistake the arms below for a qualification.

Failure posture: every corpus read happens inside a test method, never at import. An absent sibling
checkout, a revision that publishes no corpus, or a corpus under a different profile is a `SkipTest`
naming the condition and the knob that supplies it — not an error at collection time. ZARC defect
#1662 is the cautionary case: an import-time assertion in a sibling tree raises `AssertionError` at
collection and aborts the whole suite.
"""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import unittest

from engineering.integration.oaif_candidate.capabilities import advertise
from engineering.oaif2 import authority
from engineering.oaif2.canonical import InvalidContract, canonical, canonical_file, load_document
from engineering.oaif2.canonical import read_yaml_source

ROOT = Path(__file__).resolve().parents[1]
PIN_PATH = ROOT / "docs" / "governance" / "oaif-2-0-0-candidate-pin.json"
#: The sibling OAIF checkout whose *object store* is read. Override with `OAIF_REPO` to point the
#: observation at another clone; the working tree is never consulted.
OAIF_REPO = Path(os.environ.get("OAIF_REPO", str(ROOT.parent / "OAIF")))
CORPUS_PROFILE = "oaif-canonical-json/1"
#: Quoted from `conformance/manifest.json`. ZARC's canonicaliser claims this exact rule set, so the
#: corpus and the implementation have to agree on what is being measured before any vector is scored.
NORMALIZATION_RULES = ["object-keys-sorted-by-code-point",
                       "compact-separators-no-insignificant-whitespace",
                       "utf8-no-ascii-escaping-beyond-json-required",
                       "array-order-preserved",
                       "digest-input-has-no-trailing-newline",
                       "sha256-lowercase-hex"]

_CACHE: dict[str, object] = {}


def _run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=str(OAIF_REPO), capture_output=True)


def _observed_revision() -> str:
    """The 40-hex revision being observed: `main`, else `HEAD`.

    Deliberately resolved rather than written down. A literal here would read as a second pin
    competing with `oaif-2-0-0-candidate-pin.json`, which is the authority this repository refuses to
    move without an owner decision.
    """
    if "revision" in _CACHE:
        return str(_CACHE["revision"])
    if not OAIF_REPO.is_dir():
        raise unittest.SkipTest(f"no OAIF object DB at {OAIF_REPO} (set OAIF_REPO) to observe the "
                                "canonicalisation corpus")
    for ref in ("refs/heads/main", "HEAD"):
        probe = _run("rev-parse", "--verify", ref)
        if probe.returncode == 0:
            revision = probe.stdout.decode("ascii", "replace").strip()
            if len(revision) == 40:
                _CACHE["revision"] = revision
                return revision
    raise unittest.SkipTest(f"{OAIF_REPO} resolves neither main nor HEAD")


def _blob(relative: str, revision: str) -> bytes:
    result = _run("show", f"{revision}:{relative}")
    if result.returncode != 0:
        raise unittest.SkipTest(f"{OAIF_REPO} at {_observed_revision()[:8]} publishes no {relative}; "
                                "the observed revision carries no canonicalisation corpus")
    return result.stdout


def _corpus() -> dict:
    """Manifest plus the vector documents it names, from the object store only."""
    if "corpus" in _CACHE:
        return _CACHE["corpus"]  # type: ignore[return-value]
    revision = _observed_revision()
    manifest = json.loads(_blob("conformance/manifest.json", revision).decode("utf-8"))
    if manifest.get("profile") != CORPUS_PROFILE:
        raise unittest.SkipTest(f"observed corpus profile is {manifest.get('profile')!r}, not "
                                f"{CORPUS_PROFILE!r}; these vectors would no longer measure ZARC's "
                                "canonicaliser")
    vectors = {}
    for entry in manifest["vectors"]:
        vectors[entry["vector"]] = (entry,
                                    json.loads(_blob(f"conformance/{entry['path']}",
                                                     revision).decode("utf-8")))
    corpus = {"revision": revision, "manifest": manifest, "vectors": vectors}
    _CACHE["corpus"] = corpus
    return corpus


def _input_bytes(document: dict, revision: str) -> bytes:
    """The source under test, per the vector's own `input.mode`."""
    spec = document["input"]
    mode = spec["mode"]
    if mode == "inline_text":
        return spec["text"].encode("utf-8")
    if mode == "inline_hex":
        return bytes.fromhex(spec["hex"])
    if mode == "tracked_file":
        raw = _blob(spec["path"], revision)
        # `tracked_file` vectors attest the input by hash and length; if the attestation fails the
        # corpus no longer describes the bytes ZARC would be scored against, so say that instead of
        # reporting a canonicalisation mismatch that is really a moved upstream example.
        assert hashlib.sha256(raw).hexdigest() == spec["source_sha256"], spec["path"]
        assert len(raw) == spec["source_octets"], spec["path"]
        return raw
    raise unittest.SkipTest(f"unsupported input mode {mode!r} in the observed corpus")


def _read(raw: bytes, reader: str):
    if reader == "restricted-yaml":
        return read_yaml_source(raw.decode("utf-8"))
    if reader == "strict-json":
        return load_document(raw, "vector.json")
    raise unittest.SkipTest(f"unsupported reader {reader!r} in the observed corpus")


class CorpusShapeTests(unittest.TestCase):
    """The corpus has to describe itself before its verdicts mean anything."""

    def test_the_manifest_counts_match_its_own_rows(self):
        corpus = _corpus()
        manifest = corpus["manifest"]
        counts = manifest["counts"]
        rows = manifest["vectors"]
        self.assertEqual(len(rows), counts["total"], counts)
        self.assertEqual(sum(1 for r in rows if r["outcome"] == "ACCEPT"), counts["accept"], counts)
        self.assertEqual(sum(1 for r in rows if r["outcome"] == "REFUSE"), counts["refuse"], counts)
        self.assertEqual(len(corpus["vectors"]), counts["total"])

    def test_the_corpus_declares_the_rules_zarc_implements(self):
        manifest = _corpus()["manifest"]
        self.assertEqual(manifest["normalization_rules"], NORMALIZATION_RULES)
        for name, (entry, document) in sorted(_corpus()["vectors"].items()):
            with self.subTest(vector=name):
                self.assertEqual(document["profile"], CORPUS_PROFILE)
                self.assertEqual(document["normalization_rules"], NORMALIZATION_RULES)
                self.assertEqual(document["outcome"], entry["outcome"])
                self.assertEqual(document["reader"], entry["reader"])

    def test_the_corpus_publishes_its_own_non_normative_status(self):
        # Recorded, not assumed: if upstream ever marks this corpus normative, the arms below stop
        # being an observation of a draft profile and the framing of this file has to change.
        manifest = _corpus()["manifest"]
        self.assertIn("NON-NORMATIVE", manifest["status"])
        for token in ("not a qualification", "conformance certificate", "nothing else"):
            self.assertIn(token, manifest["disclaimer"], token)
        self.assertNotIn("APPROVED", manifest["status"])


class CorpusDigestTests(unittest.TestCase):
    """ZARC must be able to *emit* the bytes the corpus files are, not only consume them."""

    def test_zarc_reproduces_every_vector_file_byte_for_byte(self):
        # `manifest.digest_input` states each entry's sha256 covers "the canonical UTF-8 JSON
        # document plus a single trailing LF". `canonical_file` is that composition, so this arm
        # proves ZARC's emitter and upstream's agree on 35 shipped files.
        corpus = _corpus()
        revision = corpus["revision"]
        mismatched = {}
        for name, (entry, _) in sorted(corpus["vectors"].items()):
            raw = _blob(f"conformance/{entry['path']}", revision)
            rebuilt = canonical_file(json.loads(raw.decode("utf-8")))
            if hashlib.sha256(rebuilt).hexdigest() != entry["sha256"]:
                mismatched[name] = (hashlib.sha256(rebuilt).hexdigest()[:16], entry["sha256"][:16])
        self.assertEqual(mismatched, {}, f"{len(mismatched)} of {len(corpus['vectors'])} differ")
        self.assertEqual(len(corpus["vectors"]), 35)


class AcceptArmTests(unittest.TestCase):
    def test_every_accept_vector_matches_bytes_digest_and_length(self):
        corpus = _corpus()
        failures = []
        scored = 0
        for name, (entry, document) in sorted(corpus["vectors"].items()):
            if entry["outcome"] != "ACCEPT":
                continue
            scored += 1
            expected = document["expected"]
            try:
                got = canonical(_read(_input_bytes(document, corpus["revision"]), entry["reader"]))
            except (InvalidContract, ValueError, UnicodeError, KeyError) as exc:
                failures.append(f"{name}: refused an accepted input ({type(exc).__name__}: {exc})")
                continue
            want = bytes.fromhex(expected["canonical_hex"])
            if got != want:
                failures.append(f"{name}: canonical bytes differ "
                                f"({got[:24]!r} vs {want[:24]!r})")
            if hashlib.sha256(got).hexdigest() != expected["sha256"]:
                failures.append(f"{name}: sha256 differs")
            if len(got) != expected["octets"]:
                failures.append(f"{name}: {len(got)} octets, expected {expected['octets']}")
        self.assertEqual(scored, corpus["manifest"]["counts"]["accept"])
        self.assertEqual(failures, [], "\n".join(failures))

    def test_the_restricted_yaml_legs_are_actually_exercised(self):
        # Two of the 22 accepted inputs are YAML. If a reader change regressed them the arm above
        # would still report a single list, so name the count here: a silent fallback to JSON on a
        # `.yaml` input would read as a pass.
        corpus = _corpus()
        yaml_vectors = [name for name, (entry, _) in sorted(corpus["vectors"].items())
                        if entry["reader"] == "restricted-yaml"]
        self.assertEqual(len(yaml_vectors), 2, yaml_vectors)
        for name in yaml_vectors:
            entry, document = corpus["vectors"][name]
            raw = _input_bytes(document, corpus["revision"])
            got = canonical(read_yaml_source(raw.decode("utf-8")))
            self.assertEqual(got.hex(), document["expected"]["canonical_hex"], name)
            self.assertNotEqual(raw[:1], b"{", f"{name} was not read as YAML source")


class RefuseArmTests(unittest.TestCase):
    def test_every_refuse_vector_is_refused_and_names_the_rule(self):
        # Upstream's own rule (conformance/README.md step 5) is "refusal, not an identical error
        # string", so the assertion is that the published cause appears in ZARC's message.
        corpus = _corpus()
        failures = []
        scored = 0
        for name, (entry, document) in sorted(corpus["vectors"].items()):
            if entry["outcome"] != "REFUSE":
                continue
            scored += 1
            needle = (document["expected"].get("refusal") or {}).get("message_contains", "")
            raw = _input_bytes(document, corpus["revision"])
            try:
                canonical(_read(raw, entry["reader"]))
            except (InvalidContract, ValueError, UnicodeError) as exc:
                message = str(exc).lower()
                if needle and needle.lower() not in message:
                    failures.append(f"{name}: refused for {message[:90]!r}, "
                                    f"published cause {needle!r}")
                continue
            failures.append(f"{name}: accepted an input the corpus refuses")
        self.assertEqual(scored, corpus["manifest"]["counts"]["refuse"])
        self.assertEqual(failures, [], "\n".join(failures))


class NonVacuityTests(unittest.TestCase):
    """Controls: the arms above have to be able to say no."""

    def test_a_single_nibble_of_a_published_digest_does_not_match(self):
        corpus = _corpus()
        broken = 0
        for name, (entry, document) in sorted(corpus["vectors"].items()):
            if entry["outcome"] != "ACCEPT":
                continue
            want = bytes.fromhex(document["expected"]["canonical_hex"])
            got = canonical(_read(_input_bytes(document, corpus["revision"]), entry["reader"]))
            tampered = bytearray(want)
            tampered[-1] ^= 0x01
            if got != bytes(tampered):
                broken += 1
            # The same comparison the real arm makes, run against a perturbed expectation: if it
            # ever reported a match, the digest check would be decorative.
            self.assertNotEqual(hashlib.sha256(got).hexdigest(),
                                hashlib.sha256(bytes(tampered)).hexdigest(), name)
        self.assertEqual(broken, corpus["manifest"]["counts"]["accept"])

    def test_the_validator_does_refuse_a_refused_input_when_given_the_wrong_reader(self):
        # Positive control for `RefuseArmTests`: an input the corpus refuses must still parse under a
        # laxer path, otherwise "refused" would be a property of the harness rather than the rule.
        corpus = _corpus()
        entry, document = corpus["vectors"]["OAIF-REF-012"]   # top-level array
        raw = _input_bytes(document, corpus["revision"])
        self.assertEqual(json.loads(raw.decode("utf-8")), [1, 2])
        with self.assertRaises(InvalidContract):
            load_document(raw, "vector.json")

    def test_a_canonicaliser_that_stopped_sorting_would_fail_the_arm(self):
        # Known-answer control for the byte comparison itself: ZARC sorts object keys by code point,
        # so an insertion-ordered emitter produces different bytes for the same document.
        document = {"b": 1, "a": 2, "A": 3, "\U0001f600": 4}
        self.assertEqual(canonical(document), b'{"A":3,"a":2,"b":1,"\xf0\x9f\x98\x80":4}')
        self.assertNotEqual(canonical(document), json.dumps(document, separators=(",", ":")).encode())


class PostureTests(unittest.TestCase):
    def test_zarc_still_disclaims_conformance(self):
        # The reason this file may exist without becoming a claim: the consumer-facing disposition
        # record still carries `conformance_claim: NONE`, `partial_conformance: False` and a blocked
        # release eligibility for a contract ZARC fully understands.
        pin = authority.load_pin(PIN_PATH)
        relative = next(p for p in pin.paths() if p.startswith("examples/")
                        and p.endswith((".yaml", ".yml")))
        document = authority.document(pin, relative, root=str(ROOT / "docs" / "upstream" /
                                                              "oaif-2.0.0"))
        verdict = advertise(document, sorted(document["members"]))
        self.assertEqual(verdict["conformance_claim"], "NONE", verdict)
        self.assertFalse(verdict["partial_conformance"], verdict)
        self.assertEqual(verdict["release_eligibility"], "BLOCKED", verdict)
        for forbidden in ("approved", "qualified", "reviewer", "signed"):
            self.assertFalse(any(forbidden in key.lower() for key in verdict), sorted(verdict))


if __name__ == "__main__":
    unittest.main()
