# SPDX-License-Identifier: Apache-2.0
"""Ledger the hand-written duplicate-key rejector population in `src/` [Z2-007].

The register row is right that the duplication is invisible to the existing gate, and the blind
spot is narrower than the row records. `tests/test_duplication_baseline_gate.py` ratchets
`^def \\w+\\(pairs\\):` bodies, anchored at column zero, so it sees the 25 module-level copies and
nothing else; the rejectors written *inside* a reader -- `def unique(pairs):` on an indented line,
or a lambda passed straight to `json.loads` -- are invisible there, and
`.github/scripts/check_duplication_baseline.py:7-9` says of itself that "Function-level duplication
candidates remain under semantic review and are not gated by this baseline". This ledger counts
those bodies: every `object_pairs_hook=` in `src/`, at any nesting depth, attributed to the module
where the refusing body is written.

Three numbers are pinned in the exact-equality style of `tests/test_module_size_ledger.py`, which
is the form that can only shrink: a conversion lowers `LEDGER` and raises `SHARED_USERS`, so the
diff is deliberate in both directions and a stale excuse cannot survive its own fix.

* `LEDGER` -- hand-written rejector bodies per module. A new hand-written hook, anywhere in `src/`,
  breaks the equality; the fix is the canonical helper, not a new ledger line.
* `SHARED_USERS` -- modules that route a refusal through the canonical
  `engineering.local_exchange.serialization.duplicate_key_rejector`. A floor, so reverting a
  conversion fails too.
* `LITERAL_BASELINE` -- the distinct duplicate-key refusal wordings in `src/`. A refusal text is a
  contract that module tests assert, so converting a body keeps its wording; this number moves only
  when a whole wording leaves the tree, which is what makes it worth pinning separately.

Why survivors remain: the helper lives in `engineering.local_exchange`, and
`tests/test_package_layering.py` compares the import tree against the exact per-edge counts in
`docs/architecture/package-layering.json`, so a fresh cross-package import statement is count drift
that only a layering re-publication may admit -- and that file is outside this lane. Each survivor
is therefore class **B** (it would open a new cross-package import edge), class **C** (its refusal
contract is not "raise on the first repeat": `local_exchange/studio_protocol.py` collects a report
list because a raise inside a hook is rewritten by the decoder), or class **Y** (it parses a
non-JSON grammar whose taxonomy of refusals the helper does not own). Class B is the queue a
layering re-publication converts next; `tests/test_duplication_baseline_gate.py` records the same
constraint at module level.
"""
from pathlib import Path
import ast
import importlib
import re
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
HELPER = "duplicate_key_rejector"
HELPER_MODULE = "engineering.local_exchange.serialization"
INDENTED_REJECTOR = re.compile(r"^\s+def \w+\((pairs|items)\w*\):\s*$")

# Hand-written duplicate-key rejector bodies, keyed by the module that writes the body.
# Each entry is a survivor of the conversion, in class B (needs a new cross-package import edge,
# which `docs/architecture/package-layering.json` pins), class C (a refusal contract the helper
# does not express) or class Y (a non-JSON grammar with its own refusal taxonomy).
LEDGER = {
    "src/engineering/integration/oaif/canonical.py": 1,                  # Y, class B
    "src/engineering/local_exchange/studio_protocol.py": 1,             # C, same-package and free
    "src/engineering/platform/memory_linker_evidence.py": 1,            # B
    "src/engineering/platform/memory_runtime_evidence.py": 1,           # B
    "src/engineering/platform/mobility_formats.py": 1,                  # B
    "src/engineering/platform/native_inventory_evidence.py": 1,         # B
    "src/engineering/platform/oci_layout.py": 1,                        # B
    "src/engineering/platform/physical_artifacts.py": 1,                # B
    "src/engineering/platform/runtime_contexts.py": 1,                  # B
    "src/engineering/simulation/interchange.py": 1,                     # B
    "src/engineering/simulation/p01_project.py": 1,                     # B
    "src/engineering/simulation/p01_retained.py": 1,                    # B
    "src/engineering/simulation/p01_vehicle_view.py": 1,                # B
    "src/engineering/simulation/portable_topology_build.py": 1,         # B
    "src/engineering/simulation/qemu_native_evidence.py": 1,            # B
    "src/engineering/simulation/reference_view_context.py": 1,          # B
    "src/engineering/simulation/scenario_interchange.py": 1,            # B
    "src/engineering/simulation/service_ipc.py": 1,                     # B
    "src/engineering/simulation/studio_provider_inputs.py": 1,          # B
    "src/engineering/simulation/studio_transport_recording.py": 1,      # B
    "src/engineering/simulation/synchronized_campaign.py": 1,           # B
    "src/engineering/simulation/transport_budget.py": 1,                # B
    "src/engineering/simulation/typed_observation.py": 1,               # B
    "src/engineering/simulation/vss_release_pair.py": 1,                # B
    "src/engineering/tooling/dependencies/dependency_review.py": 1,     # B
    "src/engineering/tooling/evidence/configuration_snapshot.py": 1,    # B
    "src/engineering/tooling/evidence/quality_measurements.py": 1,      # B
    "src/engineering/tooling/governance/governance_review.py": 1,       # B
    "src/engineering/tooling/governance/project_work_plan.py": 1,       # B
    "src/engineering/tooling/governance/wp_closure.py": 1,              # B
    "src/engineering/tooling/pipeline/reconcile_assessment_identities.py": 1,  # B
    "src/engineering/tooling/publication/check_terminology.py": 1,             # B
    "src/engineering/tooling/studio/exchange_recipient_verifier.py": 1,        # B
    # The four `duplicate JSON field: ` copies in `tooling/pipeline` (merge_assessment_batches,
    # reconcile_assessment_pins, review_context_findings) and `tooling/verification`
    # (migration_references) were converted by wave-8 lane `zarc.errmsg` to import the hook below.
    # Their bodies are attributed here because `census()` attributes an imported hook name to the
    # module that writes the body -- one implementation now serves all four call sites, and the
    # route cost no cross-package import statement (`tooling` -> `tooling` is same-package).
    # Nine hand-written hooks joined `src/` between the wave-8 conversion and this revision and
    # were never recorded here; the ledger went red on the integration branch before any CI act,
    # which is what `test_the_survivor_ledger_is_exact_and_can_only_shrink` exists to catch.
    # Re-measured 2026-12-28 with `census()` rather than typed: `python -m unittest
    # tests.test_duplicate_key_rejector_ledger` reproduces this set. All nine are class B -- the
    # edge they would need to import the helper from (`integration->local_exchange` 4 statements,
    # `simulation->local_exchange` 40) is already admitted in
    # `docs/architecture/package-layering.json`, so converting one is count drift a layering
    # re-publication must admit, not a new direction. None was converted by this change, and no
    # refusal wording below was reworded.
    # A tenth hook joined with the same wave -- `src/engineering/simulation/genesis_journey.py`
    # `unique(pairs)`, added by c906e4ac -- and it is deliberately NOT a line here: the equality this
    # test states refuses a new module, and the remedy it names is the canonical helper, which
    # `tests/test_duplication_baseline_gate.py::IntraRepoRejectorPopulationTests` had also just begun
    # to exceed (26 over a ceiling of 25). 2026-12-28 routed it through
    # `duplicate_key_rejector(lambda key: "duplicate JSON member: " + key, guard=require)`, keeping
    # both the wording and the ``JourneyRefusal`` type, so the hand-body census fell back to this
    # ledger and the module-level population fell back to its ceiling with no ratchet moved. The
    # route cost one `simulation->local_exchange` import statement (39 -> 40 against the count
    # `docs/architecture/package-layering.json` admits), which only a layering re-publication may
    # record; that regeneration is not this lane's to run.
    "src/engineering/integration/oaif/edition6_candidate.py": 1,                # C: counts members
    #   then refuses with the domain code DUPLICATE_KEY, so it is not raise-on-first-repeat.
    "src/engineering/integration/oaif/edition6_data_projection.py": 1,           # B
    "src/engineering/integration/oaif/edition6_peer_session.py": 1,              # B
    "src/engineering/simulation/genesis_diagnostics.py": 1,                      # B
    "src/engineering/simulation/genesis_live_provider.py": 1,                    # B
    "src/engineering/simulation/genesis_scenario.py": 1,                         # B
    "src/engineering/simulation/oaif6_can_binding.py": 1,                        # B
    "src/engineering/simulation/p01_interactive.py": 1,                          # B
    "src/engineering/simulation/p01_interactive_cli.py": 1,                      # B
    "src/engineering/tooling/verification/source_quality.py": 1,               # shared body
    "src/engineering/tooling/verification/oaif_governed_history.py": 1,        # B
    # Measured 2026-12-29 in lane rel6-l2-ledger with this module's own `census()` -- `python -m
    # unittest tests.test_duplicate_key_rejector_ledger` reproduces the set -- after the interop
    # wave landed two hand-written hooks this ledger had never seen:
    # `src/engineering/local_exchange/studio_mdf_peer.py` `_unique_pairs(pairs)` (added by fb8fca02
    # "WP10: validate scoped MDF export with separately pinned independent reader") and
    # `src/engineering/simulation/tsn_linux.py` `unique(pairs)` (added by 67811bbf "Verify selected
    # native Linux TAPRIO configuration in an isolated namespace"). The first was CONVERTED rather
    # than recorded: the helper lives in `engineering.local_exchange`, so routing the body through
    # `duplicate_key_rejector("Duplicate MDF manifest key", guard=rec.require)` costs a same-package
    # import statement, moves no count in `docs/architecture/package-layering.json`, and is the
    # remedy this test names. Its wording is unchanged, which is why `LITERAL_BASELINE` below does
    # not move for it. The second was recorded as a class-B survivor on the same day for one named
    # reason: `simulation -> local_exchange` measured 40 statements in this tree against the 40 that
    # `docs/architecture/package-layering.json` admitted, so converting it would be count drift only a
    # layering re-publication may record. That precondition is now satisfied rather than waived --
    # the row was removed HERE, in the same commit as the conversion of
    # `src/engineering/simulation/tsn_linux.py` to
    # `duplicate_key_rejector('duplicate TAPRIO JSON field')` and the
    # `python -m engineering architecture package-layering --update` that moved the admitted
    # `simulation -> local_exchange` count from 40 to 41. Nothing else in the class-B queue above was
    # touched, and the conversion kept the refusal wording as the helper's `message`, so
    # `LITERAL_BASELINE` below does not move for it either.
}

# Modules that route a duplicate-key refusal through the canonical helper. Floor, not a ceiling.
# 14 until 2026-12-25, when the wave-8 integration measured it against this census rather than
# carrying the older reading: `census()` returns 15 helper-routing modules over the tracked `src/`
# tree at this revision. `zarc.errmsg` added none of its own -- it routed four byte-identical bodies
# through the already-helper-backed `tooling.verification.source_quality.strict_object`, same-package,
# which is why the hand-body ledger fell 41 -> 38 while this figure held at 15 on both sides of that
# lane. Raising a floor is the direction this constant only travels.
# Re-measured 2026-12-29 in lane rel6-l2-ledger with `census()` rather than typed: the floor had gone
# stale by two on its own side (15 recorded, 17 measured at e0ddc3b2) because the interop wave added
# helper-routing modules without a re-record, and the conversion of
# `src/engineering/local_exchange/studio_mdf_peer.py` above makes it 18. The floor is now the measured
# population, so reverting any of those eighteen conversions fails here.
# Re-measured again the same day after the conversion recorded in the ledger comment above: routing
# `src/engineering/simulation/tsn_linux.py` through `duplicate_key_rejector` makes the measured
# population nineteen, so the floor rises with it and reverting that conversion also fails here.
SHARED_USERS = 19

# Distinct duplicate-key refusal wordings left in `src/`. Exact, in both directions.
# 45 -> 47 on 2026-12-29, measured with `census()` rather than typed in lane rel6-l2-ledger
# (`python -m unittest tests.test_duplicate_key_rejector_ledger` reproduces the set). Diffing the
# wording set between this file's previous measurement revision 1d5d6c768 (44 wordings there) and this
# tree adds exactly three, and one of them -- "duplicate register key" in
# `src/engineering/tooling/evidence/wp14_register_binding.py:90` -- is already recorded in the
# paragraph below, so the number held at 45 and the two remaining additions are the whole rise:
# "Duplicate MDF manifest key", carried only by `src/engineering/local_exchange/studio_mdf_peer.py`,
# and "duplicate TAPRIO JSON field", carried only by `src/engineering/simulation/tsn_linux.py`. Both
# entered the tree with the hooks the interop wave added (fb8fca02 and 67811bbf) and no pass
# re-measured this number -- the same drift the paragraph above describes, read from the other side.
# Converting `studio_mdf_peer` to the canonical helper kept its wording as the helper's `message`, so
# the conversion moved this number by nothing; nothing was reworded or absorbed. Note the direction:
# this constant travels with the tree in both directions, and the 41 -> 36 fall below is kept as the
# measurement of its own revision.
# 44 -> 45 on 2026-12-28, measured with `census()` rather than typed (this module's own command:
# `python -m unittest tests.test_duplicate_key_rejector_ledger` reproduces the set and names the
# one wording the record was missing). The addition is "duplicate register key", carried only by
# `src/engineering/tooling/evidence/wp14_register_binding.py:90`, which the wave-3 implementation
# routed through the canonical helper: the module gave its register reads a refusal text of their
# own instead of inheriting the helper's default, so a whole wording ENTERED the tree -- the same
# drift the paragraph below describes, read from the other side. Nothing was reworded or absorbed
# into the helper, and the `genesis_journey` body this lane converted kept its wording
# ("duplicate JSON member: "), which `simulation/p01_interactive.py` also still carries, so the
# conversion moved this number by nothing. Note the direction: this constant has only ever travelled
# with the tree, and the 41 -> 36 fall below is kept as the measurement of its own revision.
# 36 -> 44 on 2026-12-28, measured rather than typed. The eight additions are each carried ONLY by
# one of the nine modules the ledger comment above records, which is the same drift seen from the
# other side -- they entered the tree with those hooks and no pass re-measured this number:
# "); expected a single object, no NaN/Infinity, no duplicate member",
# ": duplicate JSON member; expected each key once per object",
# ": duplicate mailbox field; expected each key once per message",
# ": duplicate request field; expected each key once per request",
# "DUPLICATE_KEY",
# "JSON object member name: duplicate JSON member; expected each key exactly once per object",
# "duplicate JSON member: " and "duplicate native response key".
# No wording was reworded or absorbed; the two `tooling/verification` bodies this change converted
# (check_release_evidence, declaration_conformance_fixtures) both carried the plain
# "duplicate JSON key" literal, which twelve other tracked modules still carry, so the count does
# not move for them. Note the direction: this constant has only ever travelled with the tree, and the
# 41 -> 36 fall above is kept as the measurement of its own revision.
# 41 -> 36 on 2026-12-27, measured rather than typed: diffing census() between 4499ea7f and
# 97434d9fd leaves exactly five wordings that left the tree, and every file that carried one is a
# module this branch deleted -- ": duplicate member " and "duplicate member" from
# integration/oaif_candidate/source.py, "a duplicate member name is refused on the read path of "
# from tooling/verification/oaif_format_tokens.py, "duplicate member names are refused" from
# tooling/verification/oaif_candidate_vectors.py, and the remaining "duplicate member" carriers
# tooling/verification/oaif_candidate_authority.py and tooling/verification/oaif_read_dialect_readers.py.
# No wording was reworded or absorbed into the helper, and none was added, so the number falls for
# the one reason the comment above allows: the refusal text left with the module that stated it.
# 47 -> 50 on 2026-12-30 (Edition 6 interoperability wave A), measured rather than typed. Three wordings
# entered the tree and none left unaccounted: "MEMBER_DUPLICATE"
# (src/engineering/simulation/oaif6_xcdr_codec.py:364, a CDR struct member-name check over a parsed
# sequence, so not the object_pairs_hook idiom the helper owns), "TABLE_KEY_DUPLICATE"
# (src/engineering/simulation/oaif6_amqp_frames.py:336, the same accumulate-and-refuse shape but over a
# byte cursor with a per-entry offset and a `where` prefix, which the pairs-shaped helper cannot take
# without changing when the offset advances), and "DUPLICATE_MEMBER"
# (src/engineering/integration/oaif/edition6_document_schema.py, whose hand-written hook *was* the
# helper's idiom and was routed through it in this same commit -- the token survives the conversion
# because the module still raises its own typed refusal through the guard, while its former docstring
# "JSON parse hook that refuses a duplicate member..." left with the body it described and is now a
# comment, which the census does not read). The body ledger is unchanged by all three: census() bodies
# equal LEDGER exactly, and the helper now reaches 20 modules against a floor of 19. Re-measure with
# `python -c "import tests.test_duplicate_key_rejector_ledger as m; print(len(m.census()[2]))"`.
# OAIF 7.0.0 introduces the normative SEM_DUPLICATE_FIELD refusal identifier.
# Native JSON decoding now uses the shared hook and its existing wording; the
# one remaining increase is the externally specified semantic refusal code,
# which must not be rewritten to satisfy a local diagnostic-wording ratchet.
LITERAL_BASELINE = 51


def tracked_sources():
    out = subprocess.run(["git", "ls-files", "src"], capture_output=True, text=True, check=True,
                         cwd=ROOT).stdout.split()
    return sorted(rel for rel in out if rel.endswith(".py"))


def hook_keywords(tree):
    return [n for n in ast.walk(tree) if isinstance(n, ast.keyword) and n.arg == "object_pairs_hook"]


def bound_to_helper(tree):
    """Names this module resolves to the canonical helper, by import or by factory assignment."""
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or "") == HELPER_MODULE:
            names.update(alias.asname or alias.name for alias in node.names)
        elif isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            func = node.value.func
            if getattr(func, "id", getattr(func, "attr", None)) == HELPER:
                names.update(t.id for t in node.targets if isinstance(t, ast.Name))
    return names


def imported_from(tree, name):
    """The tracked `src/` module a bare imported name was taken from, or None."""
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and not node.level:
            for alias in node.names:
                if (alias.asname or alias.name) == name and (node.module or "").startswith("engineering."):
                    return "src/" + node.module.replace(".", "/") + ".py"
    return None


def census():
    """(hand bodies, helper-routing modules, distinct refusal wordings) over tracked `src/`."""
    trees = {}
    for rel in tracked_sources():
        try:
            trees[rel] = ast.parse((ROOT / rel).read_text(encoding="utf-8"), filename=rel)
        except SyntaxError:
            continue
    bodies, shared, wordings = set(), set(), set()
    for rel, tree in trees.items():
        helper_names = bound_to_helper(tree)
        defs = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        if HELPER in helper_names:
            shared.add(rel)
        for node in hook_keywords(tree):
            value = node.value
            if isinstance(value, ast.Lambda):
                bodies.add((rel, "lambda@%d" % node.lineno))
            elif isinstance(value, ast.Call):
                func = value.func
                if getattr(func, "id", getattr(func, "attr", None)) == HELPER:
                    shared.add(rel)
                else:
                    bodies.add((rel, "call@%d" % node.lineno))
            elif isinstance(value, ast.Name):
                if value.id in helper_names and value.id not in defs:
                    shared.add(rel)
                elif value.id in defs:
                    bodies.add((rel, value.id))
                else:
                    bodies.add((imported_from(tree, value.id) or rel, value.id))
            else:
                bodies.add((rel, "expr@%d" % node.lineno))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                text = node.value.lower()
                if (len(node.value) <= 120 and "duplicate" in text
                        and any(k in text for k in ("key", "field", "member", "property"))):
                    wordings.add(node.value)
    bodies.discard(("src/engineering/local_exchange/serialization.py", HELPER))
    return bodies, shared, wordings


CONVERTED_SUBSET = (
    "src/engineering/tooling/pipeline/merge_assessment_batches.py",
    "src/engineering/tooling/pipeline/reconcile_assessment_pins.py",
    "src/engineering/tooling/pipeline/review_context_findings.py",
    "src/engineering/tooling/verification/migration_references.py",
)


class ConvertedSubsetTests(unittest.TestCase):
    """Wave-8 `zarc.errmsg`: the first four `duplicate JSON field: ` copies are gone, not relabelled.

    Before the conversion each of these modules wrote its own seven-line hook, so the invariant had
    four independent implementations; after it, each imports the one hook that
    :func:`engineering.local_exchange.serialization.duplicate_key_rejector` builds. The refusal text,
    the exception type and the raise-on-first-repeat order are asserted unchanged, because a module
    test that pins the wording is part of the contract this consolidation may not quietly edit.
    """

    def test_no_module_in_the_subset_writes_its_own_body(self):
        for rel in CONVERTED_SUBSET:
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("(pairs):", text, f"{rel} still writes a hand-written rejector body")
            self.assertNotIn("key in result", text, f"{rel} still accumulates its own duplicate check")

    def test_the_subset_shares_one_implementation_of_the_invariant(self):
        for rel in CONVERTED_SUBSET:
            module = importlib.import_module(rel[len("src/"):].replace("/", ".")[:-3])
            hook = getattr(module, "strict_object")
            self.assertEqual(hook.__module__, "engineering.local_exchange.serialization",
                             f"{rel} does not honour the canonical helper")

    def test_the_refusal_text_and_type_are_unchanged(self):
        for rel in CONVERTED_SUBSET:
            module = importlib.import_module(rel[len("src/"):].replace("/", ".")[:-3])
            with self.subTest(module=rel):
                with self.assertRaises(ValueError) as caught:
                    module.strict_object([("a", 1), ("a", 2)])
                self.assertEqual(str(caught.exception), "duplicate JSON field: a")
                self.assertEqual(module.strict_object([("a", 1), ("b", 2)]), {"a": 1, "b": 2})

    def test_the_route_cost_no_new_cross_package_import_statement(self):
        """Why this subset was convertible by a lane: `tooling` -> `tooling` is same-package.

        A direct import of the helper from any of these four modules would move the
        `tooling->local_exchange` statement count that `docs/architecture/package-layering.json`
        pins, which only a census re-publication may do.
        """
        for rel in CONVERTED_SUBSET:
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("from engineering.local_exchange", text,
                             f"{rel} gained a cross-package import; the layering census forbids it")


class DuplicateKeyRejectorLedgerTests(unittest.TestCase):
    def test_the_census_actually_measures_the_tree(self):
        bodies, shared, wordings = census()
        self.assertGreaterEqual(len(bodies) + len(shared), 50, "the hook census measured nothing")
        self.assertTrue(all((ROOT / rel).is_file() for rel, _ in bodies),
                        "a rejector body was attributed to a module that does not exist")

    def test_the_survivor_ledger_is_exact_and_can_only_shrink(self):
        bodies, _, _ = census()
        measured = {}
        for rel, _ in bodies:
            measured[rel] = measured.get(rel, 0) + 1
        self.assertEqual(measured, LEDGER,
                         "hand-written duplicate-key rejector bodies moved. If the count fell, "
                         "tighten LEDGER in this same commit; if it rose or a new module appears, "
                         "route the hook through "
                         "engineering.local_exchange.serialization.duplicate_key_rejector instead "
                         "of adding a ledger line.")

    def test_the_canonical_helper_reaches_at_least_the_recorded_modules(self):
        _, shared, _ = census()
        self.assertGreaterEqual(len(shared), SHARED_USERS,
                                "fewer modules route a duplicate-key refusal through the canonical "
                                "helper than recorded: " + ", ".join(sorted(shared)))
        self.assertIn("def %s(" % HELPER,
                      (ROOT / "src/engineering/local_exchange/serialization.py")
                      .read_text(encoding="utf-8"))

    def test_the_distinct_wording_census_is_recorded(self):
        _, _, wordings = census()
        self.assertEqual(len(wordings), LITERAL_BASELINE,
                         "distinct duplicate-key wordings: %s" % ", ".join(sorted(wordings)))

    def test_this_ledger_sees_bodies_the_module_level_gate_cannot(self):
        """The indented `def unique(pairs):` copies are the population this row is about."""
        indented = 0
        for rel in LEDGER:
            if not (ROOT / rel).is_file():
                continue
            for line in (ROOT / rel).read_text(encoding="utf-8").splitlines():
                if line[:1].isspace() and ast_safe_match(line):
                    indented += 1
        self.assertGreater(indented, 0, "this ledger duplicates the module-level gate instead of "
                                       "extending it")

    def test_a_fresh_hand_written_hook_is_noticed(self):
        tree = ast.parse(
            "import json\n"
            "def read(raw):\n"
            "    def unique(pairs):\n"
            "        result = {}\n"
            "        for key, value in pairs:\n"
            "            if key in result:\n"
            '                raise ValueError("duplicate JSON key")\n'
            "            result[key] = value\n"
            "        return result\n"
            "    return json.loads(raw, object_pairs_hook=unique)\n")
        self.assertEqual(len(hook_keywords(tree)), 1)
        self.assertNotIn("unique", bound_to_helper(tree))


def ast_safe_match(line):
    return INDENTED_REJECTOR.match(line) is not None
