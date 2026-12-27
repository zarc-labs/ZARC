# SPDX-License-Identifier: Apache-2.0
"""Golden and negative vectors for the OAIF 2.0.0 canonical core.

The authority pin records upstream's own semantic digests, so agreement here is
evidence that ZARC reads the frozen contract the same way OAIF does, not that
the two were made to agree by construction.
"""
from pathlib import Path
import atexit
import hashlib
import inspect
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from engineering.integration.oaif import authority
from engineering.integration.oaif.canonical import canonical, canonical_file, digest
from engineering.integration.oaif.validate import validate
from engineering.integration.oaif.yaml_subset import InvalidContract, parse_yaml

ROOT = Path(__file__).resolve().parents[1]
PIN_PATH = ROOT / "docs" / "governance" / "oaif-2-0-0-candidate-pin.json"
PIN_RECORD = json.loads(PIN_PATH.read_text(encoding="utf-8"))
REFERENCE = Path(os.environ.get("OAIF2_REFERENCE", r"C:/workspace/scratch/oaif200-ref"))
OAIF_REPO = Path(os.environ.get("OAIF_REPO", str(ROOT.parent / "OAIF")))
REVISION = PIN_RECORD["upstream"]["revision"]
#: ZARC vendors a byte-verified copy of every pinned artifact and `pin.py` digests it,
#: so the differential legs have an in-repo source instead of an operator's scratch dir.
VENDORED = ROOT / "docs" / "upstream" / "oaif-2.0.0"


def _verified_root() -> Path | None:
    """A directory whose bytes actually satisfy the pin, or None.

    Candidates are ordered explicit-first, then the shipped mirror. A candidate
    qualifies only when *every* pinned artifact resolves and hash-matches: checking
    a single artifact let a partially-updated tree qualify, which would have made the
    differential legs below agree on bytes the pin never verified.
    """
    pin = authority.load_pin(PIN_PATH)
    for candidate in (os.environ.get("OAIF2_ROOT"), str(REFERENCE), str(VENDORED)):
        if not candidate or not Path(candidate).is_dir():
            continue
        try:
            for relative in pin.paths():
                authority.resolve(pin, relative, root=candidate)
        except authority.AuthorityError:
            continue
        return Path(candidate)
    return None


SOURCE = _verified_root()
NEEDS_SOURCE = unittest.skipIf(SOURCE is None, "no byte-verified pinned source available")


def _upstream_blob(relative: str) -> bytes:
    # A missing cwd raises FileNotFoundError from Popen before any returncode exists to guard,
    # so an absent object store needs its own stated reason, naming the knob that supplies it.
    if not OAIF_REPO.is_dir():
        raise unittest.SkipTest(f"no OAIF object DB at {OAIF_REPO} (set OAIF_REPO) for "
                                f"{relative} at {REVISION[:8]}")
    result = subprocess.run(["git", "cat-file", "blob", f"{REVISION}:{relative}"],
                            cwd=OAIF_REPO, capture_output=True)
    if result.returncode != 0:
        raise unittest.SkipTest(f"OAIF object DB unavailable for {relative} at {REVISION[:8]}")
    return result.stdout


_UPSTREAM_PACKAGE: Path | None = None
_UPSTREAM_CONTRACT = None


def _upstream_package() -> Path:
    """The pinned `oaif` package materialised from the object DB into a temporary tree.

    Blob reads at the pin's own revision, never a checkout: the parity legs below compare
    ZARC's canonicaliser against the module that produced the pinned digests, so an operator's
    scratch copy of some other revision cannot stand in for it, and a tree that no longer
    carries that revision skips with the reason named.
    """
    global _UPSTREAM_PACKAGE
    if _UPSTREAM_PACKAGE is not None:
        return _UPSTREAM_PACKAGE
    if not OAIF_REPO.is_dir():
        raise unittest.SkipTest(f"no OAIF object DB at {OAIF_REPO} (set OAIF_REPO) for the "
                                f"upstream package at {REVISION[:8]}")
    listing = subprocess.run(["git", "ls-tree", "-r", "--name-only", REVISION, "--", "oaif/"],
                             cwd=OAIF_REPO, capture_output=True, text=True)
    names = [line for line in listing.stdout.splitlines() if line.endswith(".py")]
    if listing.returncode != 0 or not names:
        raise unittest.SkipTest(f"no pinned oaif package in {OAIF_REPO} at {REVISION[:8]}")
    work = Path(tempfile.mkdtemp(prefix="zarc-oaif2-upstream-"))
    atexit.register(shutil.rmtree, work, ignore_errors=True)
    for name in names:
        target = work / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(_upstream_blob(name))
    _UPSTREAM_PACKAGE = work
    return work


def _upstream_contract():
    """Import `oaif.contract` from the pinned bytes, or skip naming what is missing.

    An ImportError here is a real observation (the pinned module needs a dependency this
    environment lacks), so it is reported rather than retried against a different revision.
    """
    global _UPSTREAM_CONTRACT
    if _UPSTREAM_CONTRACT is not None:
        return _UPSTREAM_CONTRACT
    work = _upstream_package()
    sys.path.insert(0, str(work))
    try:
        from oaif import contract
    except ImportError as exc:
        raise unittest.SkipTest(f"pinned upstream module not importable here: {exc}") from None
    finally:
        sys.path.remove(str(work))
    _UPSTREAM_CONTRACT = contract
    return contract


class PinRecordTests(unittest.TestCase):
    def test_pin_self_validates_as_a_not_authorized_candidate(self):
        pin = authority.load_pin(PIN_PATH)
        self.assertEqual(pin.revision, REVISION)
        self.assertEqual(pin.status, "CANDIDATE_NOT_AUTHORIZED")
        self.assertEqual(pin.candidate_version, "2.0.0")
        self.assertEqual(pin.contract_format, "oaif/2.0.0")
        self.assertEqual(len(pin.artifacts), 26)
        self.assertEqual(len(pin.contract_digests), 13)

    def test_artifact_paths_are_posix_and_unique(self):
        paths = [a["path"] for a in PIN_RECORD["artifacts"]]
        self.assertEqual(len(paths), len(set(paths)))
        for path in paths:
            self.assertNotIn("\\", path, path)
            self.assertFalse(path.startswith("/"), path)
            self.assertFalse(path.endswith("/"), path)

    def test_gates_are_verbatim_upstream_including_the_cutover_refusal(self):
        upstream = json.loads(_upstream_blob("governance/release-gates.json"))
        self.assertEqual(PIN_RECORD["authorization"]["gates"], upstream["gates"])
        gates = PIN_RECORD["authorization"]["gates"]
        self.assertEqual(gates["consumer_cutover"], "NOT_AUTHORIZED")
        self.assertEqual(gates["normative_admission"], "NOT_APPROVED")
        self.assertEqual(gates["independent_review"], "NOT_RUN")
        authorized = [k for k, v in gates.items() if v in {"PASS", "AUTHORIZED", "APPROVED", "GRANTED"}]
        self.assertEqual(authorized, [], f"a candidate pin must not report an authorized gate: {authorized}")

    def test_tampering_a_gate_value_is_rejected(self):
        tampered = json.loads(PIN_PATH.read_text(encoding="utf-8"))
        tampered["authorization"]["gates"]["consumer_cutover"] = "AUTHORIZED"
        with tempfile.TemporaryDirectory() as work:
            scratch = Path(work) / "pin.json"
            scratch.write_text(json.dumps(tampered), encoding="utf-8")
            with self.assertRaises(authority.PinError):
                authority.load_pin(scratch)

    def test_an_unknown_artifact_is_refused_rather_than_read(self):
        pin = authority.load_pin(PIN_PATH)
        with self.assertRaises(authority.UnknownArtifact):
            authority.resolve(pin, "schemas/not-pinned.json", root=SOURCE or REFERENCE)


class GoldenVectorTests(unittest.TestCase):
    @NEEDS_SOURCE
    def test_every_pinned_artifact_digest_matches_the_pinned_revision(self):
        pin = authority.load_pin(PIN_PATH)
        for relative, artifact in pin.artifacts.items():
            with self.subTest(path=relative):
                content = authority.resolve(pin, relative, root=SOURCE)
                self.assertEqual(hashlib.sha256(content).hexdigest(), artifact.sha256, relative)
                self.assertEqual(len(content), artifact.size, relative)

    @NEEDS_SOURCE
    def test_independent_implementation_reproduces_every_upstream_semantic_digest(self):
        pin = authority.load_pin(PIN_PATH)
        for relative, expected in pin.contract_digests.items():
            with self.subTest(path=relative):
                self.assertEqual(digest(parse_yaml(authority.resolve(pin, relative, root=SOURCE))),
                                 expected, relative)

    @NEEDS_SOURCE
    def test_git_object_db_holds_the_same_bytes_as_the_source_tree(self):
        pin = authority.load_pin(PIN_PATH)
        for relative, artifact in pin.artifacts.items():
            result_stdout = _upstream_blob(relative)
            with self.subTest(path=relative):
                self.assertEqual(hashlib.sha256(result_stdout).hexdigest(), artifact.sha256, relative)
                self.assertEqual(result_stdout, authority.resolve(pin, relative, root=SOURCE), relative)
    @NEEDS_SOURCE
    def test_agrees_with_the_upstream_module_on_the_same_bytes(self):
        contract = _upstream_contract()
        pin = authority.load_pin(PIN_PATH)
        for relative in pin.contract_digests:
            with self.subTest(path=relative):
                blob = authority.resolve(pin, relative, root=SOURCE)
                self.assertEqual(digest(parse_yaml(blob)), contract.digest(contract.parse_yaml(blob)))


class StructuralNumberTests(unittest.TestCase):
    def test_non_integer_structural_number_is_refused(self):
        for value in (1.5, 0.1, -2.75, float("inf"), float("nan")):
            with self.subTest(value=value):
                with self.assertRaises(InvalidContract):
                    digest({"n": value})

    def test_yaml_decimal_and_exponent_tokens_are_refused(self):
        for source in (b"n: 1.5\n", b"n: 1e3\n", b"n: -0.25\n", b"n: .5\n", b"n: +5\n", b"n: 007\n"):
            with self.subTest(source=source):
                with self.assertRaises(InvalidContract):
                    parse_yaml(source)

    def test_ambiguous_yaml_scalars_stay_strings_exactly_as_upstream_does(self):
        # PyYAML 1.1 would coerce these to ints/bools; the restricted subset must not.
        for source, expected in ((b"n: 1_000\n", "1_000"), (b"n: 0x10\n", "0x10"),
                                 (b"n: 0o17\n", "0o17"), (b"n: yes\n", "yes"),
                                 (b"n: 'null'\n", "null")):
            with self.subTest(source=source):
                self.assertEqual(parse_yaml(source), {"n": expected})

    def test_integers_are_accepted_and_distinguishable(self):
        self.assertEqual(digest({"n": 0}), digest({"n": 0}))
        self.assertNotEqual(digest({"n": -5}), digest({"n": 5}))
        self.assertNotEqual(digest({"n": 1}), digest({"n": True}))


class UnicodeTests(unittest.TestCase):
    def test_lone_surrogate_is_refused(self):
        for value in ("\ud800", "abc\udfff"):
            with self.subTest(value=repr(value)):
                with self.assertRaises(InvalidContract):
                    digest({"s": value})
        with self.assertRaises(InvalidContract):
            digest({"\ud800": 1})

    def test_astral_plane_characters_are_encoded_not_refused(self):
        self.assertEqual(len(digest({"s": "\U0001F600"})), 64)

    def test_keys_are_emitted_in_unicode_code_point_order(self):
        # Same key set in any insertion order must canonicalize identically, and the
        # emitted order must be code-point (Z, a, a-acute, a-diaeresis, astral).
        produced = canonical({"é": 3, "😀": 6, "a": 2, "ä": 4, "Z": 1})
        self.assertEqual(produced, b'{"Z":1,"a":2,"\xc3\xa4":4,"\xc3\xa9":3,"\xf0\x9f\x98\x80":6}')
        self.assertEqual(canonical({"Z": 1, "a": 2, "é": 3}), canonical({"é": 3, "a": 2, "Z": 1}))

    @NEEDS_SOURCE
    def test_astral_key_ordering_matches_upstream(self):
        contract = _upstream_contract()
        value = {"\U0001F600": 1, "a": 2, "\U0001F4A9": 3, "Z": 4}
        self.assertEqual(digest(value), contract.digest(value))


class OrderingTests(unittest.TestCase):
    def test_digest_is_invariant_to_object_key_order(self):
        self.assertEqual(digest({"x": 1, "y": {"p": 1, "q": 2}}),
                         digest({"y": {"q": 2, "p": 1}, "x": 1}))

    def test_digest_is_sensitive_to_array_order(self):
        self.assertNotEqual(digest({"l": [1, 2]}), digest({"l": [2, 1]}))

    def test_nested_empty_containers_are_distinguishable(self):
        self.assertNotEqual(digest({"a": {}}), digest({"a": []}))


class FileTerminatorTests(unittest.TestCase):
    def test_canonical_file_bytes_end_with_exactly_one_lf(self):
        produced = canonical_file({"a": 1})
        self.assertTrue(produced.endswith(b"\n"), produced)
        self.assertFalse(produced.endswith(b"\n\n"), produced)

    def test_digest_covers_the_canonical_bytes_without_the_trailing_lf(self):
        self.assertEqual(digest({"a": 1}), hashlib.sha256(canonical({"a": 1})).hexdigest())
        self.assertNotEqual(canonical_file({"a": 1}), canonical({"a": 1}))

    def test_missing_versus_single_trailing_lf_parse_identically(self):
        self.assertEqual(digest(parse_yaml(b"a: 1")), digest(parse_yaml(b"a: 1\n")))


class RestrictedYamlTests(unittest.TestCase):
    def test_structure_outside_the_subset_is_refused_not_guessed(self):
        cases = {
            "tab indentation": b"a:\n\tb: 1\n",
            "anchor": b"a: &x 1\n",
            "alias": b"a: *x\n",
            "tag": b"a: !!str 1\n",
            "unterminated_quote": b'a: "oops\n',
        }
        for label, source in cases.items():
            with self.subTest(case=label):
                with self.assertRaises(InvalidContract):
                    parse_yaml(source)

    def test_empty_quoted_scalars_are_complete_not_unterminated(self):
        # plain_scalar's refusal advises "use null or quoted empty string", so a
        # quoted empty string must parse in block position exactly as `{a: ""}`
        # already does in the flow reader.
        self.assertEqual(parse_yaml(b'key: ""\n'), {"key": ""})
        self.assertEqual(parse_yaml(b"key: ''\n"), {"key": ""})
        self.assertEqual(parse_yaml(b'- ""\n'), [""])
        self.assertEqual(parse_yaml(b"- ''\n"), [""])
        for refused in (b'key: "oops\n', b'key: ""x\n', b"key: ''x\n"):
            with self.subTest(source=refused):
                with self.assertRaises(InvalidContract):
                    parse_yaml(refused)

    def test_pinned_examples_all_parse(self):
        if not SOURCE:
            self.skipTest("no byte-verified pinned source available")
        pin = authority.load_pin(PIN_PATH)
        for relative in pin.contract_digests:
            with self.subTest(path=relative):
                self.assertIsInstance(parse_yaml(authority.resolve(pin, relative, root=SOURCE)), dict)


class ConstTypeDiscriminationTests(unittest.TestCase):
    def test_boolean_never_satisfies_an_integer_const_or_enum(self):
        # draft 2020-12 treats booleans and numbers as type-distinct, so Python's
        # `True == 1` must not leak into const/enum comparison.
        self.assertTrue(validate(True, {"const": 1}))
        self.assertTrue(validate(1, {"const": True}))
        self.assertTrue(validate(True, {"enum": [1, 2]}))
        self.assertFalse(validate(1, {"const": 1}))
        self.assertFalse(validate(True, {"const": True}))
        self.assertFalse(validate(False, {"enum": [False, 0]}))
        self.assertFalse(validate("x", {"const": "x"}))
        self.assertFalse(validate("1", {"enum": [1, "1"]}))


class AuthorityBoundaryTests(unittest.TestCase):
    def _scratch(self, mutator=None) -> Path:
        scratch = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(scratch, ignore_errors=True))
        source = SOURCE or REFERENCE
        for row in PIN_RECORD["artifacts"]:
            target = scratch / row["path"]
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil_copy = Path(source, row["path"])
            target.write_bytes(shutil_copy.read_bytes() if shutil_copy.is_file() else b"missing")
        if mutator:
            mutator(scratch)
        return scratch

    def test_digest_mismatch_raises_rather_than_returning_unverified_bytes(self):
        pin = authority.load_pin(PIN_PATH)
        scratch = self._scratch()
        victim = PIN_RECORD["artifacts"][0]["path"]
        (scratch / victim).write_bytes(b"not the pinned bytes")
        with self.assertRaises(authority.DigestMismatch):
            authority.resolve(pin, victim, root=scratch)

    def test_size_change_alone_is_caught(self):
        pin = authority.load_pin(PIN_PATH)
        scratch = self._scratch()
        victim = next(p for p in pin.artifacts if p.endswith("specification/core.md"))
        (scratch / victim).write_bytes((scratch / victim).read_bytes() + b"\n# appended\n")
        with self.assertRaises(authority.DigestMismatch):
            authority.resolve(pin, victim, root=scratch)

    def test_a_candidate_tree_lacking_the_artifact_reports_unresolved(self):
        pin = authority.load_pin(PIN_PATH)
        empty = Path(tempfile.mkdtemp())
        with self.assertRaises(authority.Unresolved) as caught:
            authority.resolve_from(pin, PIN_RECORD["artifacts"][0]["path"], empty, source="empty root")
        self.assertIn("empty root", str(caught.exception))

    def test_absent_everywhere_reports_unresolved_with_the_sources_it_tried(self):
        pin = authority.load_pin(PIN_PATH)
        missing = Path(tempfile.mkdtemp()) / "definitely-absent"
        alien = PIN_RECORD["artifacts"][0]["path"]
        # The real ../OAIF sibling holds most pinned bytes, so "absent everywhere" is only
        # reachable by pointing the sibling list away from it. Patching the list, not the
        # assertion, keeps this deterministic while still exercising the full candidate walk.
        saved = os.environ.pop("OAIF2_ROOT", None)
        try:
            with mock.patch.object(authority, "SIBLING_ROOTS", ("no-such-sibling-dir",)):
                with self.assertRaises(authority.Unresolved) as caught:
                    authority.resolve(pin, alien, root=missing, cache=missing)
        finally:
            if saved is not None:
                os.environ["OAIF2_ROOT"] = saved
        report = str(caught.exception)
        self.assertIn(alien, report)
        for label in ("explicit root", "revision cache", "sibling no-such-sibling-dir"):
            self.assertIn(label, report, label)

    def test_a_sibling_that_holds_different_bytes_is_refused_not_served(self):
        # The sibling checkout is a moving target that other sessions advance, so this
        # asserts the invariant rather than a fixed outcome: an unrooted resolve may
        # succeed only with pinned bytes, and must fail closed otherwise.
        pin = authority.load_pin(PIN_PATH)
        mismatched = [rel for rel, artifact in pin.artifacts.items()
                      if any((Path(authority.WORKTREE, sib, rel).is_file()
                              and hashlib.sha256(Path(authority.WORKTREE, sib, rel).read_bytes()).hexdigest()
                              != artifact.sha256) for sib in authority.SIBLING_ROOTS)]
        saved = os.environ.pop("OAIF2_ROOT", None)
        try:
            for rel in mismatched:
                with self.subTest(path=rel):
                    with self.assertRaises(authority.DigestMismatch):
                        authority.resolve(pin, rel)
            for rel, artifact in pin.artifacts.items():
                if rel in mismatched:
                    continue
                try:
                    found = authority.resolve_path(pin, rel)
                except authority.AuthorityError:
                    continue
                self.assertEqual(found.sha256, artifact.sha256, rel)
        finally:
            if saved is not None:
                os.environ["OAIF2_ROOT"] = saved

    def test_resolver_does_not_fetch_from_the_network_unprompted(self):
        for name in ("resolve", "resolve_path"):
            signature = inspect.signature(getattr(authority, name))
            self.assertIs(signature.parameters["fetch"].default, False, name)

    def test_fetch_actually_fetches_the_pinned_revision_through_the_runner(self):
        pin = authority.load_pin(PIN_PATH)
        victim = PIN_RECORD["artifacts"][0]["path"]
        # Hermetic: no sibling checkout or environment root may satisfy the pin,
        # so the only fetch under test is the one resolve_path itself performs.
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(authority, "SIBLING_ROOTS", ()), \
                mock.patch.dict(os.environ):
            os.environ.pop(authority.ROOT_ENVIRONMENT, None)
            calls: list[list[str]] = []

            def runner(args, cwd=None, timeout=None):
                calls.append([str(arg) for arg in args])
                return mock.Mock(returncode=0, stderr="")

            try:
                authority.resolve_path(pin, victim, cache=tmp, fetch=True, runner=runner)
                self.fail("a fake runner writes no tree; resolution must stay refused")
            except authority.Unresolved:
                pass
        self.assertTrue(any("fetch" in call and REVISION in call for call in calls),
                        f"fetch=True never fetched {REVISION[:8]}: {calls}")

    def test_a_failed_fetch_is_never_an_acceptance(self):
        pin = authority.load_pin(PIN_PATH)
        victim = PIN_RECORD["artifacts"][0]["path"]
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(authority, "SIBLING_ROOTS", ()), \
                mock.patch.dict(os.environ):
            os.environ.pop(authority.ROOT_ENVIRONMENT, None)

            def runner(args, cwd=None, timeout=None):
                return mock.Mock(returncode=1, stderr="offline")

            try:
                resolved = authority.resolve_path(pin, victim, cache=tmp, fetch=True, runner=runner)
            except authority.Unresolved as exc:
                resolved = None
                self.assertTrue(any("git fetch" in attempt for attempt in exc.attempts),
                                exc.attempts)
            self.assertIsNone(resolved, "a failed fetch must not resolve the pin")

    def test_fallback_to_a_sibling_checkout_never_yields_unverified_bytes(self):
        # C:/workspace/OAIF sits on a detached HEAD at a non-tip revision, so an
        # unrooted resolve must either refuse or return digest-matching content.
        pin = authority.load_pin(PIN_PATH)
        victim = PIN_RECORD["artifacts"][0]["path"]
        saved = os.environ.pop("OAIF2_ROOT", None)
        try:
            try:
                resolved = authority.resolve_path(pin, victim)
            except authority.AuthorityError:
                return
        finally:
            if saved is not None:
                os.environ["OAIF2_ROOT"] = saved
        self.assertEqual(resolved.sha256, pin.artifacts[victim].sha256)

    def test_no_candidate_is_trusted_without_digest_verification(self):
        # Pre-migration, contracts.py returned whatever a sibling ../OAIF checkout
        # happened to contain. Now every candidate label must still be verified, so a
        # corrupted tree is refused whichever source label it resolves under.
        pin = authority.load_pin(PIN_PATH)
        scratch = self._scratch()
        victim = PIN_RECORD["artifacts"][0]["path"]
        (scratch / victim).write_bytes(b"corrupted under a trusted label")
        for label in ("explicit root", "$OAIF2_ROOT"):
            with self.subTest(source=label):
                # Record presence, restore unconditionally: when the variable was
                # originally unset, the scratch dir must not leak into os.environ.
                present = "OAIF2_ROOT" in os.environ
                saved = os.environ.pop("OAIF2_ROOT", None)
                try:
                    if label == "$OAIF2_ROOT":
                        os.environ["OAIF2_ROOT"] = str(scratch)
                        with self.assertRaises(authority.DigestMismatch):
                            authority.resolve(pin, victim)
                    else:
                        with self.assertRaises(authority.DigestMismatch):
                            authority.resolve(pin, victim, root=scratch)
                finally:
                    os.environ.pop("OAIF2_ROOT", None)
                    if present:
                        os.environ["OAIF2_ROOT"] = saved


if __name__ == "__main__":
    unittest.main()
