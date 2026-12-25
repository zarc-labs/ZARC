# SPDX-License-Identifier: Apache-2.0
"""Re-derive every identity pin in the zero-legacy migration inventory from the objects it cites.

Register row LEAD-049 (PRD-408) measured that this record pins ``docs/standards/terminology.json``
at a blob that is neither the audit base nor the tip, and that no tracked test compares any pin in
the file. Both halves were reproduced, and the second is the durable one: the record's own
measurement is quoted from ``build/inv-verify/verify_inventory.py``, which is not tracked, so an
identity in a governance artifact that readers cite as evidence had no gate able to tell a
re-derived value from a fabricated one.

What this suite binds, and why that is the honest target rather than "make the pins equal HEAD":

* The record is revision-bound by its own schema. ``revision_binding.zarc.commit`` names the ZARC
  revision every identity below was measured at, every ZARC endpoint of every leg carries that same
  commit, and ``limitations`` states that a leg must be re-measured before it is cited at a later
  revision. So the gate reads the bound revision OUT of the record instead of restating it: a
  legitimate re-bind moves this test automatically, while a pin that no longer matches the revision
  its own record names turns it red. Rewriting the pins to today's tip without rebinding would
  convert a dated snapshot into a false currency claim; control test
  ``test_a_pin_refreshed_to_the_current_tip_without_a_rebind_is_refused`` proves the gate refuses
  exactly that edit.
* Nothing in the tree consumes these identities as a gate.
  ``engineering.tooling.verification.migration_references`` reports its own scope as "Leg from/to
  path and subtree references only; recorded content identities and consumer prose are not verified",
  which is why this file exists: it is the first tracked reader of those fields.
* No skip site is declared here on purpose. ``tests/test_skip_budget.py`` asserts the committed skip
  census EQUALS the live census of ``tests/``, so a new skip in a new suite would require raising a
  budget, which this lane may not do. A checkout that cannot see the bound revision therefore fails
  with a named reason instead of skipping, the same way the aggregate campaign that runs this suite
  checks out with ``fetch-depth: 0`` (native-review.yml) and can resolve it.
"""
from pathlib import Path
import json
import re
import subprocess
import unittest

from engineering.local_exchange.serialization import git_blob_sha1, sha256_bytes
from engineering.tooling.verification.source_quality import strict_object

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "docs" / "governance" / "zero-legacy-migration-inventory.json"
ZARC = "zarc-labs/ZARC"
HEX40 = re.compile(r"\A[0-9a-f]{40}\Z")
# An `artifact`/`path` annotated "(zarc-labs/<repo>)" belongs to that repository, not to this tree.
ANNOTATION = re.compile(r"\A(?P<path>[^\s()][^()]*?)\s*\((?P<repo>zarc-labs/[A-Za-z0-9._-]+)\)\Z")
# The record defines two identity forms that carry a git blob id; a node naming another form
# (`sha256`, `commit-sha1`) does not claim a blob identity, and a node with no declared form at all
# is quoted context inside prose, not a pin.
BLOB_FORMS = ("both", "git-blob-sha1")
LIST_CLAIM = re.compile(r"(\d+) (?:entries in )?([a-z][a-z_]*)")
SCHEMA_CLAIM = re.compile(r"schema (\d+)")
# The two present-tense "at head" summaries the record carries. The scope test refuses a third one
# silently appearing, which would otherwise land outside every assertion below.
HEAD_SUMMARIES = {
    "/1/revision_pins/0/measured_at_zarc_head": "the contract-pin set recorded for ZL-LEG-02",
    "/10/revision_pins/1/measured_at_head": "the assessment pin-drift ledger recorded for ZL-LEG-11",
}
# Measured at b8fdd7b3c: 43 declared blob pins resolve in this tree, 16 contract pins at head,
# 3 declared pins name another repository. A floor guards against the scope hollowing out until the
# suite compares nothing; it is not a ceiling and a legitimate re-bind that adds pins passes it.
MINIMUM_DECLARED_PINS = 40


def git(*arguments, stdin=b""):
    completed = subprocess.run(("git", "-C", str(ROOT), *arguments), input=stdin, capture_output=True)
    return completed.returncode, completed.stdout, completed.stderr


def blobs_at(revision, paths):
    """Map each path to (git blob id, bytes) at `revision`; unresolvable paths are simply absent.

    One `git cat-file --batch` call for the whole set, so the suite stays cheap inside the aggregate
    campaign. The ids returned here are git's own, which is what makes the recomputation in
    `identity_findings` a cross-check rather than a restatement.
    """
    request = "".join("{}:{}\n".format(revision, path) for path in paths).encode("utf-8")
    _, raw, _ = git("cat-file", "--batch", stdin=request)
    found = {}
    index = 0
    for path in paths:
        newline = raw.find(b"\n", index)
        if newline < 0:
            break
        header = raw[index:newline].decode("utf-8", "replace").split(" ")
        if len(header) != 3 or header[1] != "blob":
            index = newline + 1
            continue
        size = int(header[2])
        found[path] = (header[0], raw[newline + 1:newline + 1 + size])
        index = newline + 1 + size + (1 if size else 0)
    return found


def walk_nodes(node, pointer=""):
    if isinstance(node, dict):
        yield pointer, node
        for key, value in node.items():
            yield from walk_nodes(value, pointer + "/" + str(key))
    elif isinstance(node, list):
        for position, value in enumerate(node):
            yield from walk_nodes(value, pointer + "/" + str(position))


def resolve_path(entry):
    """Return (repository, path) for a node's cited artifact, or None when it cites no single path."""
    path = entry.get("artifact") or entry.get("path")
    if not isinstance(path, str):
        return None
    annotation = ANNOTATION.match(path)
    if annotation:
        return annotation.group("repo"), annotation.group("path")
    if not re.match(r"\A[\w./\-]+\Z", path) or not path:
        return None
    return ZARC, path


def collect_identity_pins(legs):
    """Split every node carrying a 40-hex `git_blob_sha1` into gated pins and reasoned exclusions."""
    pins, excluded = [], []
    for pointer, node in walk_nodes(legs):
        blob = node.get("git_blob_sha1")
        if not isinstance(blob, str) or not HEX40.match(blob):
            continue
        resolved = resolve_path(node)
        if resolved is None:
            excluded.append((pointer, "the node cites no single repository path (it is a container or "
                                      "a vocabulary definition, not a pin)"))
            continue
        repository, path = resolved
        if repository != ZARC:
            excluded.append((pointer, "the artifact names " + repository + ", which this clone cannot "
                                      "resolve"))
            continue
        if node.get("identity_form") not in BLOB_FORMS:
            excluded.append((pointer, "identity_form is " + repr(node.get("identity_form"))
                                      + ", so the record does not claim a git blob identity here"))
            continue
        pins.append((pointer, path, node))
    return pins, excluded


def collect_contract_pins(legs):
    """The `contract_pins_at_zarc_head` maps: the JSON key is the path, so `collect` cannot see them."""
    collected = {}
    for leg in legs:
        ident = leg.get("id")
        for path, entry in (leg.get("contract_pins_at_zarc_head") or {}).items():
            if isinstance(entry, dict) and isinstance(entry.get("git_blob_sha1"), str):
                collected[ident + "/" + path] = (path, entry)
    return collected


def identity_findings(path, entry, blob):
    """Every recorded identity field of `entry` that the bytes at the bound revision do not reproduce."""
    if blob is None:
        return [path + ": the bound revision holds no blob at this path"]
    oid, data = blob
    findings = []
    if git_blob_sha1(data) != entry["git_blob_sha1"]:
        findings.append(path + ": pinned git_blob_sha1 " + entry["git_blob_sha1"]
                        + " but these bytes are " + git_blob_sha1(data))
    if oid != entry["git_blob_sha1"]:
        findings.append(path + ": the tree at the bound revision holds " + oid
                        + ", not the pinned " + entry["git_blob_sha1"])
    if "sha256" in entry and sha256_bytes(data) != entry["sha256"]:
        findings.append(path + ": pinned sha256 " + entry["sha256"] + " but these bytes hash to "
                        + sha256_bytes(data))
    if "bytes" in entry and len(data) != entry["bytes"]:
        findings.append(path + ": pinned " + str(entry["bytes"]) + " bytes but the blob is "
                        + str(len(data)))
    return findings


def measured_findings(document, measured):
    """Refuse a `measured` string whose numbers are not the numbers in the cited JSON document."""
    findings, matched = [], 0
    if not isinstance(document, dict):
        return ["the cited artifact is not a JSON object, so no count can be re-derived"], 0
    for count, key in LIST_CLAIM.findall(measured):
        value = document.get(key)
        if not isinstance(value, (list, dict)):
            continue
        matched += 1
        if len(value) != int(count):
            findings.append("claims " + count + " for '" + key + "', the blob holds " + str(len(value)))
    for claim in SCHEMA_CLAIM.findall(measured):
        if "schema" not in document:
            continue
        matched += 1
        if document["schema"] != int(claim):
            findings.append("claims schema " + claim + ", the blob declares " + str(document["schema"]))
    if not matched:
        findings.append("no numeric claim in this record names a key of the cited blob, so the count "
                        "gate has stopped comparing anything")
    return findings, matched


def contract_summary_findings(summary, recorded):
    """Re-derive the `measured_at_zarc_head` arithmetic of ZL-LEG-02 from the contract-pin set."""
    findings = []
    if summary.get("files_pinned") != len(recorded):
        findings.append("files_pinned claims " + str(summary.get("files_pinned"))
                        + " but " + str(len(recorded)) + " contract pins are recorded")
    in_sync, drifted = summary.get("in_sync", 0), summary.get("drifted", 0)
    if in_sync + drifted != len(recorded):
        findings.append("in_sync + drifted is " + str(in_sync + drifted) + ", not the "
                        + str(len(recorded)) + " recorded pins")
    if summary.get("absent_at_head") != 0:
        findings.append("absent_at_head claims " + str(summary.get("absent_at_head"))
                        + ", so the summary already admits a missing pin")
    return findings


def ledger_findings(claim, path, blob):
    """Compare the copied pin-drift summary of ZL-LEG-11 against the ledger at the bound revision."""
    if blob is None:
        return [path + ": the bound revision holds no blob"]
    document = json.loads(blob[1].decode("utf-8"))
    # `drift_by_record`, `meaning`, `not_evidence_of` and `schema` are the ledger's own detail and
    # framing fields; the inventory copies the scalar summary only, so they are not claimed here.
    summary_fields = set(document) - {"drift_by_record", "meaning", "not_evidence_of", "schema"}
    findings = []
    for key, value in claim.items():
        if key not in document:
            findings.append("the ledger at the bound revision has no field '" + key + "'")
        elif document[key] != value:
            findings.append(key + " claims " + repr(value) + ", the ledger holds " + repr(document[key]))
    missing = sorted(summary_fields - set(claim))
    if missing:
        findings.append("the copied summary omits ledger summary fields " + repr(missing))
    return findings


class ZeroLegacyInventoryPins(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not INVENTORY.is_file():
            raise AssertionError("required record missing: " + str(INVENTORY.relative_to(ROOT)))
        cls.document = json.loads(INVENTORY.read_text(encoding="utf-8"), object_pairs_hook=strict_object)
        cls.legs = cls.document["legs"]
        cls.binding = cls.document.get("revision_binding", {}).get("zarc", {}).get("commit")
        cls.pins, cls.excluded = collect_identity_pins(cls.legs)
        cls.contract = collect_contract_pins(cls.legs)
        if not isinstance(cls.binding, str) or not HEX40.match(cls.binding):
            raise AssertionError("revision_binding.zarc.commit is not a 40-hex revision: "
                                 + repr(cls.binding))
        rc, out, _ = git("cat-file", "-t", cls.binding)
        if rc != 0 or out.decode().strip() != "commit":
            raise AssertionError("the revision this record binds (" + cls.binding + ") is not a commit "
                                 "object in this checkout: either the clone is shallow, in which case "
                                 "re-run against a full one (the aggregate campaign job checks out with "
                                 "fetch-depth: 0), or the binding is not a real commit at all, which is "
                                 "the failure this gate exists to report")
        wanted = sorted({path for _, path, _ in cls.pins} | {path for path, _ in cls.contract.values()})
        cls.blobs = blobs_at(cls.binding, wanted)
        cls.counted = []
        for pointer, path, entry in cls.pins:
            measured = entry.get("measured")
            blob = cls.blobs.get(path)
            if isinstance(measured, str) and blob is not None:
                try:
                    cls.counted.append((pointer, path, json.loads(blob[1].decode("utf-8")), measured))
                except ValueError:
                    pass

    def test_the_record_names_a_bound_revision_that_this_clone_resolves(self):
        self.assertTrue(isinstance(self.binding, str) and HEX40.match(self.binding),
                        "revision_binding.zarc.commit is not a 40-hex revision")
        rc, _, _ = git("merge-base", "--is-ancestor", self.binding, "HEAD")
        self.assertEqual(rc, 0, "the revision this record binds is not an ancestor of HEAD, so the "
                                "snapshot it publishes is not on this lineage: " + self.binding)
        for text in ("measured", "measured_timestamp_utc", "rebound_at"):
            self.assertTrue(self.document.get(text), "the record no longer declares " + text)
        self.assertTrue(any("re-measured" in item for item in self.document.get("limitations", [])),
                        "the record no longer warns that a leg must be re-measured before being cited "
                        "at a later revision, which is what keeps a dated snapshot honest")

    def test_every_zarc_endpoint_revision_equals_the_declared_binding(self):
        # A leg citing a different ZARC commit than the binding would put its pins outside the revision
        # this gate resolves, silently leaving them unchecked. Measured at b8fdd7b3c: none does.
        for leg in self.legs:
            for side in ("from", "to"):
                endpoint = leg.get(side) or {}
                revision = endpoint.get("revision")
                if endpoint.get("repository") != ZARC or not isinstance(revision, str):
                    continue
                if HEX40.match(revision):
                    self.assertEqual(
                        revision, self.binding,
                        leg["id"] + " " + side + " binds a ZARC revision other than the record's own "
                        "binding; its pins are then not re-derivable by this gate")

    def test_declared_blob_identity_pins_rederive_at_the_bound_revision(self):
        self.assertGreaterEqual(len(self.pins), MINIMUM_DECLARED_PINS,
                                "only " + str(len(self.pins)) + " pins are in scope, so the comparison "
                                "surface has collapsed and this suite would pass on almost nothing")
        findings = []
        for pointer, path, entry in self.pins:
            findings += ["{}: {}".format(pointer, item) for item in
                         identity_findings(path, entry, self.blobs.get(path))]
        self.assertEqual(findings, [], "identity pins do not re-derive at " + self.binding + ":\n  "
                                       + "\n  ".join(findings))

    def test_recorded_measured_claims_rederive_from_the_cited_blob(self):
        self.assertEqual(len(self.counted), 3, "expected the three JSON registers carrying a `measured` "
                                               "count claim, found " + repr([p for p, _, _, _ in self.counted]))
        for pointer, path, document, measured in self.counted:
            with self.subTest(pointer=pointer):
                findings, matched = measured_findings(document, measured)
                self.assertEqual(findings, [], path + " measured claim does not re-derive at " +
                                 self.binding + ": " + "; ".join(findings))
                self.assertGreaterEqual(matched, 1)

    def test_the_head_contract_pin_set_matches_its_recorded_summary(self):
        summary = self.legs[1]["revision_pins"][0]["measured_at_zarc_head"]
        findings = contract_summary_findings(summary, self.contract)
        self.assertEqual(findings, [], "the ZL-LEG-02 head summary no longer describes the pin set: "
                                       + "; ".join(findings))
        unresolved = [name for name, (path, _) in self.contract.items() if path not in self.blobs]
        self.assertEqual(unresolved, [], "contract pins absent at the bound revision: " + repr(unresolved))
        findings = []
        for name, (path, entry) in sorted(self.contract.items()):
            findings += ["{}: {}".format(name, item) for item in
                         identity_findings(path, entry, self.blobs.get(path))]
        self.assertEqual(findings, [], "contract pins recorded at ZARC head do not re-derive at " +
                         self.binding + ":\n  " + "\n  ".join(findings))
        tampered = dict(sorted(self.contract.values())[0][1], git_blob_sha1="e" * 40)
        tampered_path = sorted(self.contract.values())[0][0]
        self.assertTrue(identity_findings(tampered_path, tampered, self.blobs.get(tampered_path)),
                        "a zeroed contract pin was accepted")

    def test_the_head_drift_ledger_summary_rederives_at_the_bound_revision(self):
        entry = self.legs[10]["revision_pins"][1]
        path = entry["artifact"]
        self.assertEqual(path, "docs/design/engineering-services/implementation-assessment-pin-drift.json")
        blob = blobs_at(self.binding, [path]).get(path)
        findings = ledger_findings(entry["measured_at_head"], path, blob)
        self.assertEqual(findings, [], path + " summary does not re-derive at " + self.binding +
                         ":\n  " + "\n  ".join(findings))
        claim = dict(entry["measured_at_head"], drifted_pins=0)
        self.assertTrue(any("drifted_pins" in item for item in ledger_findings(claim, path, blob)),
                        "a zeroed drifted_pins claim was accepted")

    def test_every_excluded_identity_node_is_excluded_for_a_stated_reason(self):
        # The blind spot is bounded: an identity is skipped only when the record itself declines to
        # declare a blob form, when the artifact names another repository, or when it cites no path.
        for pointer, reason in self.excluded:
            self.assertTrue(reason, pointer + " was excluded without a reason")
        declared_elsewhere = []
        for pointer, node in walk_nodes(self.legs):
            resolved = resolve_path(node)
            if (isinstance(node.get("git_blob_sha1"), str) and HEX40.match(node["git_blob_sha1"])
                    and node.get("identity_form") in BLOB_FORMS and resolved and resolved[0] == ZARC):
                declared_elsewhere.append(pointer)
        self.assertEqual(sorted(declared_elsewhere), sorted(p for p, _, _ in self.pins))
        summaries = sorted(pointer + "/" + key for pointer, node in walk_nodes(self.legs)
                           for key in node if key in ("measured_at_head", "measured_at_zarc_head"))
        self.assertEqual(summaries, sorted(HEAD_SUMMARIES),
                         "a present-tense head summary appeared outside the gated set")

    # ---- positive controls: each repository claim above is exercised against a broken record ----

    def test_a_tampered_pin_is_refused(self):
        pointer, path, entry = self.pins[0]
        tampered = dict(entry, git_blob_sha1=("0" if entry["git_blob_sha1"][0] != "0" else "1")
                        + entry["git_blob_sha1"][1:])
        findings = identity_findings(path, tampered, self.blobs.get(path))
        self.assertTrue(findings, "flipping one hex digit of " + path + " did not fail the gate: "
                                  + pointer)
        self.assertIn(path, findings[0])

    def test_a_tampered_sha256_or_byte_count_is_refused(self):
        candidates = [(p, e) for _, p, e in self.pins if "sha256" in e and "bytes" in e]
        self.assertTrue(candidates, "no pin carries both sha256 and bytes, so those fields are untested")
        path, entry = candidates[0]
        for field, replacement in (("sha256", "f" * 64), ("bytes", entry["bytes"] + 1)):
            with self.subTest(field=field):
                findings = identity_findings(path, dict(entry, **{field: replacement}),
                                             self.blobs.get(path))
                self.assertTrue(findings, field + " of " + path + " was changed without a refusal")
                self.assertIn(field, " ".join(findings))

    def test_the_terminology_word_count_claim_is_refused_when_it_moves(self):
        pointer = "/8/revision_pins/2"
        entry = next(node for pointer_, _path, node in self.pins if pointer_ == pointer)
        self.assertEqual(entry["artifact"], "docs/standards/terminology.json")
        document = json.loads(self.blobs[entry["artifact"]][1].decode("utf-8"))
        moved = entry["measured"].replace("14 review_words", "22 review_words")
        self.assertNotEqual(moved, entry["measured"], "the record no longer carries the 14-word claim "
                                                      "this control was written against")
        findings, matched = measured_findings(document, moved)
        self.assertEqual(matched, 3)
        self.assertTrue(any("review_words" in item for item in findings),
                        "raising the review-word count without re-measuring slipped through: "
                        + repr(findings))
        renamed, matched = measured_findings(document, "99 widgets, 88 sprockets")
        self.assertEqual(matched, 0, "an unknown key still matched, so the grammar is not the record's")
        self.assertTrue(any("stopped comparing" in item for item in renamed), renamed)

    def test_a_pin_refreshed_to_the_current_tip_without_a_rebind_is_refused(self):
        # The tempting wrong fix for "the pin is not HEAD" is to rewrite it to HEAD. This proves the
        # gate refuses that while the record still binds 7ab94793, i.e. it protects the snapshot in
        # both directions instead of rewarding a hand edit.
        pointer = "/8/revision_pins/2"
        path, entry = next((p, e) for pointer_, p, e in self.pins if pointer_ == pointer)
        rc, out, _ = git("rev-parse", "HEAD:" + path)
        self.assertEqual(rc, 0)
        current = out.decode().strip()
        self.assertNotEqual(current, entry["git_blob_sha1"],
                            "the record already matches HEAD, so this control cannot discriminate")
        findings = identity_findings(path, dict(entry, git_blob_sha1=current), self.blobs.get(path))
        self.assertTrue(findings, "pinning " + path + " to the HEAD blob " + current +
                                  " was accepted while the record still binds " + self.binding)

    def test_a_rebound_record_is_followed_instead_of_a_hard_coded_revision(self):
        # The gate reads its revision from the record, so a re-bind keeps working: recompute the same
        # terminology pin at the audit base and demand the gate notice the two are different objects.
        rc, out, _ = git("rev-parse", "HEAD:docs/standards/terminology.json")
        self.assertEqual(rc, 0)
        _, head_blob = next(iter(blobs_at("HEAD", ["docs/standards/terminology.json"]).values()))
        self.assertEqual(git_blob_sha1(head_blob), out.decode().strip(),
                         "the identity form this suite recomputes is not the one git reports")
        self.assertNotEqual(head_blob, self.blobs["docs/standards/terminology.json"][1],
                            "the bound revision and HEAD hold the same bytes, so this suite would pass "
                            "for the wrong reason on a rebinding")


if __name__ == "__main__":
    unittest.main()
