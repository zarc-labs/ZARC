# SPDX-License-Identifier: Apache-2.0
"""One named instrument per rule id that the candidate contract validator enforces.

Why this file exists
--------------------
``src/engineering/integration/oaif_candidate/contract.py`` refuses with fifteen
distinct rule ids, and its module docstring told the reader that
``tests/test_oaif200_reference_parity.py`` "cross-checks the verdicts against the
pinned reference tool". No such file exists, and no test named any id except
``OAIF2-004`` -- and even that mention belongs to the bounded *source* reader in
``tests/test_oaif200_source_rules.py``, not to this validator. So fourteen of the
fifteen refusals could be rewritten, reordered or deleted without a single test
noticing, while the docstring claimed an external cross-check covered them.
Coverage is not transitive: a reader who sees ``OAIF2-010`` in a refusal log and a
docstring promise will believe something proves it.

What each row has to show
-------------------------
For every id this module asserts three things together, following the house rule
in ``test_oaif200_source_rules.py`` -- a refusal is asserted by message *and*
rule, never by "an exception happened":

1. the baseline contract passes ``validate_contract`` (without this the refusal is
   vacuous: a document refused for an unrelated reason makes every later assertion
   in the row meaningless);
2. exactly one field differs from that baseline, and the differing path is
   measured by ``_changed_paths`` rather than asserted by eye, so "single minimal
   perturbation" is a result and not a claim;
3. the refusal carries the expected id in ``.rule``, the expected prose in
   ``.reason``, the expected location in ``.where``, and renders the id inside
   ``str(exc)`` -- so a log line that keeps only the message still attributes it.

``InstrumentFailsAsIntendedTests`` is the section proving the instruments can
fail: it runs deliberately wrong expectations -- one id's message against another
perturbation, the wrong location, a two-field change, no change at all -- and
requires the assertion itself to raise. Without that section this file would be a
list of things that happen to pass.

Scope, and what is not claimed
------------------------------
Nothing here runs the pinned reference tool, needs an OAIF checkout, or reads any
sibling tree: every baseline is a committed byte under
``src/engineering/integration/oaif_candidate/vectors/oaif200-candidate/``. A pass
proves that ZARC's consumer-side validator accepts a declaration; a refusal proves
it rejects one. Neither proves conformance, qualification, certification,
approval or consumer cutover -- ``inspect_candidate`` carries those as
``BLOCKED``/``NOT_ASSESSED`` fields and the last class asserts they stay that way.
No reviewer, approver or review date is recorded here; none was supplied.
"""
from __future__ import annotations

import ast
import copy
import inspect
from pathlib import Path
import re
import unittest

from engineering.integration.oaif_candidate.checkout import VENDORED_ROOT
from engineering.integration.oaif_candidate.contract import (
    DELEGATED_RULES,
    FORMAT_DIALECT,
    MEMBER_KINDS,
    NAMED_TYPE_KINDS,
    PRIMITIVES,
    PROFILES,
    ContractRefusal,
    inspect_candidate,
    load_candidate_contract,
    validate_contract,
)
from engineering.integration.oaif_candidate.source import SourceError

CONTRACT_MODULE = (Path(__file__).resolve().parents[1] / "src" / "engineering" /
                   "integration" / "oaif_candidate" / "contract.py")

#: The fifteen ids this matrix instruments. Fourteen appear as a third
#: ``ContractRefusal(where, message, rule)`` argument in the module; ``OAIF2-029``
#: has no call site at all -- it is the module's claim that ``external`` types are
#: reported and never resolved -- so it gets a behavioural row rather than a
#: refusal row, and ``test_oaif2_029_and_the_prose_delegations_raise_no_rule_id_anywhere``
#: keeps that distinction from being quietly upgraded.
COVERED_RULES = ("OAIF2-004", "OAIF2-005", "OAIF2-006", "OAIF2-007", "OAIF2-008",
                 "OAIF2-009", "OAIF2-010", "OAIF2-011", "OAIF2-012", "OAIF2-014",
                 "OAIF2-015", "OAIF2-016", "OAIF2-029", "OAIF2-033", "OAIF2-034")

#: Baseline contracts, chosen because the candidate ships them and ZARC accepts
#: them: inventing a document that fails for an unrelated reason is the usual way
#: a refusal test ends up proving nothing.
BASELINES = {
    "temperature": "examples/temperature.json",       # one property, unit and range
    "stateful": "examples/stateful_config.yaml",      # enum type, trust facet, state facet
    "embedded": "examples/embedded_speed.yaml",       # resource/timing/delivery, stream
    "simulator": "examples/simulator.yaml",           # action member, no trust facet
    "safety": "examples/safety_observation.yaml",     # safety facet with assumptions
    "external": "examples/external_observation.yaml",  # the only external-kind declaration
    "agent": "examples/agent_catalog.yaml",           # stateless profile, agent facet
}

_LOADED: dict = {}


def baseline(name: str) -> dict:
    """A private deep copy of one committed candidate contract.

    Copied on every call so a perturbation cannot leak into the next test, which
    would turn a passing suite into an ordering accident.
    """
    if name not in _LOADED:
        _LOADED[name] = load_candidate_contract(VENDORED_ROOT / BASELINES[name])
    return copy.deepcopy(_LOADED[name])


def _set(document: dict, path: str, value) -> dict:
    """Replace one dotted path inside ``document`` and return it."""
    parts = path.split(".")
    cursor = document
    for key in parts[:-1]:
        cursor = cursor[key]
    cursor[parts[-1]] = value
    return document


def with_field(name: str, path: str, value) -> dict:
    return _set(baseline(name), path, value)


def without_field(name: str, path: str) -> dict:
    document = baseline(name)
    parts = path.split(".")
    cursor = document
    for key in parts[:-1]:
        cursor = cursor[key]
    del cursor[parts[-1]]
    return document


def _changed_paths(before, after, prefix: str = "") -> list:
    """Dotted paths where two documents diverge, at the shallowest point only.

    This is what makes "single minimal perturbation" checkable: the row compares a
    measured list against a declared one instead of trusting its author to have
    changed exactly one thing.
    """
    if before == after:
        return []
    if isinstance(before, dict) and isinstance(after, dict):
        found = []
        for key in dict.fromkeys(list(before) + list(after)):
            spot = f"{prefix}.{key}" if prefix else str(key)
            if key not in before or key not in after:
                found.append(spot)
            else:
                found.extend(_changed_paths(before[key], after[key], spot))
        return found
    return [prefix]


def raised_rule_ids() -> set:
    """Rule ids that the module passes as a third ``ContractRefusal`` argument.

    Read with ``ast`` from this repository's own committed source, so shorthand in
    the module docstring -- which once cited rule ids that exist nowhere in the
    code -- cannot be mistaken for enforcement.
    """
    tree = ast.parse(CONTRACT_MODULE.read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and getattr(node.func, "id", "") == "ContractRefusal"
                and len(node.args) >= 3 and isinstance(node.args[2], ast.Constant)
                and isinstance(node.args[2].value, str)):
            found.add(node.args[2].value)
    return found


class RefusalAssertions:
    """Shared helpers; deliberately not a ``TestCase`` so nothing runs twice."""

    def assert_conforms(self, document, *, label):
        result = validate_contract(copy.deepcopy(document))
        self.assertEqual(result, document, f"{label}: a conforming document was refused")
        return result

    def assert_refused(self, document, *, rule: str, fragment: str, where: str, label: str,
                       baseline_name: str = "", path: str = ""):
        if baseline_name:
            base = baseline(baseline_name)
            self.assert_conforms(base, label=f"{label} baseline {baseline_name}")
            self.assertEqual(_changed_paths(base, document), [path],
                             f"{label}: expected one changed field at {path!r}, measured "
                             f"{_changed_paths(base, document)} -- a multi-field change makes "
                             f"the refusal unattributable to {rule}")
        with self.assertRaises(ContractRefusal) as caught:
            validate_contract(copy.deepcopy(document))
        refusal = caught.exception
        self.assertEqual(refusal.rule, rule,
                         f"{label}: refused with {refusal.rule!r}, expected {rule!r} "
                         f"({refusal.reason})")
        self.assertIn(fragment, refusal.reason,
                      f"{label}: refusal prose moved away from {fragment!r}: "
                      f"{refusal.reason!r}")
        self.assertEqual(refusal.where, where,
                         f"{label}: refusal blames {refusal.where!r}, expected {where!r}")
        self.assertIn(rule, str(refusal),
                      f"{label}: the rendered refusal must carry the id, since a report "
                      f"that keeps only the message still attributes the breach: {refusal}")
        return refusal


class RuleMatrixTests(RefusalAssertions, unittest.TestCase):
    """One conforming control plus one single-field refusal per enforced rule id."""

    # -- OAIF2-004: closed objects -------------------------------------------
    def test_oaif2_004_closed_object_rejects_an_unknown_top_level_field(self):
        """A field the shape does not declare is a refusal, not something to ignore.

        Skipping unknown keys is how a consumer ends up reading meaning into a
        contract its author never wrote.
        """
        self.assert_refused(with_field("temperature", "status", "ok"), rule="OAIF2-004",
                            where="$", fragment="unknown field(s) 'status'",
                            label="unknown top-level field", baseline_name="temperature",
                            path="status")

    def test_oaif2_004_also_covers_missing_fields_enums_and_the_type_kind_set(self):
        # The same id has thirteen call sites. A row that tests one leaves the
        # others free to drift, so the four shapes that matter most are pinned here.
        self.assert_refused(without_field("temperature", "description"), rule="OAIF2-004",
                            where="$", fragment="missing required field(s) description",
                            label="missing required field")
        self.assert_refused(with_field("temperature", "members.temperature.access", "rw"),
                            rule="OAIF2-004", where="members.temperature.access",
                            fragment="access must be one of", label="access outside its enum")
        self.assert_refused(with_field("stateful", "types.Mode.kind", "struct"),
                            rule="OAIF2-004", where="types.Mode",
                            fragment="named-type kind 'struct' is outside the closed set",
                            label="named type outside its set")
        self.assert_refused(with_field("temperature", "members.temperature.direction", "in"),
                            rule="OAIF2-004", where="members.temperature",
                            fragment="unknown field(s) 'direction'", label="invented member field")

    def test_oaif2_004_stays_closed_except_under_extensions(self):
        """Positive control in the opposite direction: ``extensions.*`` payloads are
        the one place OAIF leaves an object open. A validator that closed that too
        would refuse legal contracts, which is the other way to be wrong."""
        document = baseline("temperature")
        document["extensions"] = {"org.example.synthetic.payload": {"anything": [1, {"deep": True}]}}
        self.assert_conforms(document, label="open extension payload")

    # -- OAIF2-005: format dialect, identity and naming ----------------------
    def test_oaif2_005_refuses_every_format_dialect_other_than_the_candidate(self):
        self.assert_refused(with_field("temperature", "format", "oaif/2.0.1"),
                            rule="OAIF2-005", where="format", fragment="must be the constant",
                            label="format dialect", baseline_name="temperature", path="format")
        for spelling in ("oaif/2.0", "oaif/2.0.0.0", "OAIF/2.0.0", "oaif-2.0.0", "2.0.0",
                         "oaif/1.4.0", "", FORMAT_DIALECT + " ", "oaif/2.0.0-rc1"):
            with self.subTest(format=spelling):
                with self.assertRaises(ContractRefusal) as caught:
                    validate_contract(with_field("temperature", "format", spelling))
                self.assertEqual(caught.exception.rule, "OAIF2-005")
                self.assertIn("must be the constant", caught.exception.reason)
        self.assertEqual(FORMAT_DIALECT, "oaif/2.0.0",
                         "the one accepted dialect is a constant, and this row is its pin")

    def test_oaif2_005_also_governs_the_identifier_and_the_padded_version(self):
        self.assert_refused(with_field("temperature", "version", "01.0.0"), rule="OAIF2-005",
                            where="version", fragment="MAJOR.MINOR.PATCH without leading zeros",
                            label="padded version", baseline_name="temperature", path="version")
        self.assert_refused(with_field("temperature", "id", "org.Example.cabin_temperature"),
                            rule="OAIF2-005", where="id",
                            fragment="reverse-domain identifier", label="non-lowercase id",
                            baseline_name="temperature", path="id")
        self.assert_refused(with_field("temperature", "id", "org.example"), rule="OAIF2-005",
                            where="id", fragment="reverse-domain identifier",
                            label="two-segment id")
        self.assert_refused(with_field("temperature", "description", ""), rule="OAIF2-005",
                            where="description", fragment="expected text of 1..4096 characters",
                            label="empty description")
        # Extension keys are namespaced too, so the naming half of the id reaches them.
        document = baseline("temperature")
        document["extensions"] = {"bad_key": {}}
        self.assert_refused(document, rule="OAIF2-005", where="extensions",
                            fragment="namespaced extension key", label="non-domain extension key")

    # -- OAIF2-006: the closed type graph ------------------------------------
    def test_oaif2_006_refuses_an_unresolved_member_type(self):
        self.assert_refused(with_field("stateful", "members.current.type", "Modes"),
                            rule="OAIF2-006", where="members.current.type",
                            fragment="unresolved type Modes", label="unresolved reference",
                            baseline_name="stateful", path="members.current.type")

    def test_oaif2_006_also_refuses_a_cycle_and_a_reserved_primitive_name(self):
        loop = baseline("stateful")
        loop["types"] = {"Mode": {"kind": "nullable", "value": "Mode"}}
        self.assert_refused(loop, rule="OAIF2-006", where="types.Mode.value",
                            fragment="recursive type Mode", label="self-referential type")
        reserved = baseline("stateful")
        reserved["types"] = {"uint8": {"kind": "scalar", "base": "uint8"}}
        self.assert_refused(reserved, rule="OAIF2-006", where="types.uint8",
                            fragment="primitive name reserved", label="primitive shadowed")
        # The closed sets the id protects, measured rather than restated in prose.
        self.assertEqual(len(PRIMITIVES), 16)
        self.assertEqual(len(NAMED_TYPE_KINDS), 12)
        self.assertNotIn("string", PRIMITIVES, "an invented primitive spelling is not admitted")

    # -- OAIF2-007: bounded integers, counts and depth -----------------------
    def test_oaif2_007_refuses_an_out_of_range_integer_bound(self):
        self.assert_refused(with_field("simulator", "types.Scenario.max_bytes", 0),
                            rule="OAIF2-007", where="types.Scenario.max_bytes",
                            fragment="expected a bounded integer of at least 1",
                            label="zero bound", baseline_name="simulator",
                            path="types.Scenario.max_bytes")
        for value in (True, -1, "8", None, 2 ** 53):
            with self.subTest(value=repr(value)):
                document = _set(baseline("simulator"), "types.Scenario.max_bytes", value)
                if value == 2 ** 53:
                    # Honest seam: an integer past 2^53-1 never reaches the contract
                    # layer, because the bounded source reader refuses it first. Both
                    # guards exist; only one of them is this id's.
                    with self.assertRaises(SourceError) as caught:
                        validate_contract(document)
                    self.assertIn("exceeds +/- (2^53-1)", str(caught.exception))
                    continue
                with self.assertRaises(ContractRefusal) as caught:
                    validate_contract(document)
                self.assertEqual(caught.exception.rule, "OAIF2-007")
                self.assertIn("bounded integer of at least 1", caught.exception.reason)

    def test_oaif2_007_bounds_entry_counts_and_duplicate_enum_codes(self):
        # An absent ``members`` is OAIF2-004's business (the field is required); the
        # count bound only speaks when the object is there and empty.
        self.assert_refused(with_field("temperature", "members", {}), rule="OAIF2-007",
                            where="members", fragment="members must hold 1..128 entries",
                            label="no members")
        crowd = baseline("temperature")
        crowd["members"] = {f"sensor{i}": {"kind": "property", "type": "bool", "access": "read"}
                            for i in range(129)}
        self.assert_refused(crowd, rule="OAIF2-007", where="members",
                            fragment="members must hold 1..128 entries", label="129 members")
        self.assert_refused(with_field("stateful", "types.Mode.values",
                                      {"standard": 0, "demo": 0}),
                            rule="OAIF2-007", where="types.Mode.values",
                            fragment="duplicate enum code", label="duplicate enum code",
                            baseline_name="stateful", path="types.Mode.values.demo")

    def test_oaif2_007_type_graph_depth_is_bounded_at_exactly_sixty_four(self):
        """A boundary pair. A ceiling tested on one side only can be wrong in either
        direction: too small refuses legal contracts, too large lets a consumer walk
        an unbounded graph."""

        def chain(length: int) -> dict:
            types = {}
            for index in range(length):
                types[f"T{index}"] = ({"kind": "nullable", "value": f"T{index + 1}"}
                                      if index + 1 < length
                                      else {"kind": "scalar", "base": "uint8"})
            document = baseline("simulator")
            document["types"] = types
            document["members"] = {"leaf": {"kind": "property", "type": "T0", "access": "read"}}
            document["profiles"] = []
            document["facets"] = {}
            return document

        self.assert_conforms(chain(64), label="chain of 64 named types")
        with self.assertRaises(ContractRefusal) as caught:
            validate_contract(chain(65))
        self.assertEqual(caught.exception.rule, "OAIF2-007")
        self.assertIn("type graph depth exceeds 64", caught.exception.reason)

    # -- OAIF2-008: exact quantities -----------------------------------------
    def test_oaif2_008_refuses_reversed_range_endpoints(self):
        self.assert_refused(with_field("temperature", "members.temperature.range",
                                       ["85", "-40"]),
                            rule="OAIF2-008", where="members.temperature.range",
                            fragment="range endpoints reversed", label="reversed range",
                            baseline_name="temperature", path="members.temperature.range")

    def test_oaif2_008_refuses_noncanonical_and_inexact_quantity_spellings(self):
        for endpoints, index, fragment in (
                (["-0", "85"], 0, "canonical exact decimal or reduced rational"),
                (["-40", "85.0"], 1, "canonical exact decimal or reduced rational"),
                (["-40", "160/100"], 1, "rational must be reduced"),
        ):
            with self.subTest(endpoints=endpoints):
                self.assert_refused(
                    with_field("temperature", "members.temperature.range", endpoints),
                    rule="OAIF2-008", where=f"members.temperature.range[{index}]",
                    fragment=fragment, label="quantity spelling",
                    baseline_name="temperature", path="members.temperature.range")
        # An unquoted number is a different breach: the reader would have to guess
        # whether 85 meant 85 or 85.0, and the digest depends on the answer.
        self.assert_refused(with_field("temperature", "members.temperature.range", [-40, 85]),
                            rule="OAIF2-008", where="members.temperature.range",
                            fragment="exactly two quoted exact endpoint strings",
                            label="unquoted endpoints", baseline_name="temperature",
                            path="members.temperature.range")
        self.assert_conforms(with_field("temperature", "members.temperature.range",
                                        ["-40", "3/2"]),
                             label="reduced rational upper bound")

    def test_oaif2_008_refuses_a_range_the_base_cannot_hold(self):
        document = baseline("stateful")
        document["members"]["pressure"] = {"kind": "property", "type": "uint8", "access": "read",
                                           "range": ["0", "300"]}
        self.assert_refused(document, rule="OAIF2-008", where="members.pressure.range",
                            fragment="range not representable by uint8", label="uint8 overflow")

    def test_oaif2_008_refuses_a_unit_or_range_on_a_non_numeric_type(self):
        self.assert_refused(with_field("temperature", "members.temperature.type", "bool"),
                            rule="OAIF2-008", where="members.temperature",
                            fragment="unit/range requires numeric scalar",
                            label="range on a non-numeric type", baseline_name="temperature",
                            path="members.temperature.type")

    # -- OAIF2-009: the five member kinds ------------------------------------
    def test_oaif2_009_refuses_a_member_kind_outside_the_five(self):
        self.assert_refused(with_field("temperature", "members.temperature.kind", "signal"),
                            rule="OAIF2-009", where="members.temperature",
                            fragment="member kind 'signal' is outside the closed set",
                            label="invented member kind", baseline_name="temperature",
                            path="members.temperature.kind")

    def test_oaif2_009_names_state_and_direction_as_the_two_inventions_it_refuses(self):
        """The prose is load-bearing: 1.x readers arrive with ``state`` members and
        ``direction`` fields, and a refusal that does not say so reads as a bug."""
        for kind in ("state", "stateful", "direction"):
            with self.subTest(kind=kind):
                with self.assertRaises(ContractRefusal) as caught:
                    validate_contract(with_field("temperature", "members.temperature.kind", kind))
                self.assertEqual(caught.exception.rule, "OAIF2-009")
                self.assertIn("no direction field", caught.exception.reason)
                self.assertIn("state is a facet", caught.exception.reason)
        self.assertEqual(set(MEMBER_KINDS),
                         {"property", "operation", "action", "event", "stream"})
        declared = {member["kind"] for name in BASELINES
                    for member in baseline(name)["members"].values()}
        self.assertEqual(declared, set(MEMBER_KINDS),
                         "the baselines must exercise all five kinds, or the accepting side "
                         "of this id is untested and the refusal proves nothing")

    # -- OAIF2-010: asynchronous members need a delivery facet ---------------
    def test_oaif2_010_refuses_an_asynchronous_member_without_a_delivery_facet(self):
        self.assert_refused(with_field("stateful", "members.set_mode.execution", "async"),
                            rule="OAIF2-010", where="members.set_mode",
                            fragment="asynchronous member requires delivery facet",
                            label="async without delivery", baseline_name="stateful",
                            path="members.set_mode.execution")

    def test_oaif2_010_is_about_the_facet_and_not_about_asynchrony(self):
        """The separating control: the candidate ships an action and can carry an
        async operation *with* a delivery facet, and both pass. Without this row a
        refusal from some other rule could be quoted as evidence for this one."""
        simulator = baseline("simulator")
        self.assertEqual(simulator["members"]["run"]["kind"], "action")
        self.assertIn("delivery", simulator["facets"])
        self.assert_conforms(simulator, label="action member with delivery facet")
        document = _set(baseline("stateful"), "members.set_mode.execution", "async")
        document["facets"]["delivery"] = {"reliability": "reliable", "ordering": "per_source",
                                         "queue_depth": 8, "history": 0, "overflow": "reject",
                                         "deduplication": "none"}
        self.assert_conforms(document, label="async operation with delivery facet")

    # -- OAIF2-011: profile obligations --------------------------------------
    def test_oaif2_011_refuses_a_profile_outside_the_closed_registry(self):
        document = _set(baseline("embedded"), "profiles",
                        list(baseline("embedded")["profiles"]) + ["quantum"])
        self.assert_refused(document, rule="OAIF2-011", where="profiles",
                            fragment="is outside the closed registry", label="invented profile",
                            baseline_name="embedded", path="profiles")
        self.assertEqual(len(PROFILES), 19, "the id's own message cites a 19-profile ceiling")

    def test_oaif2_011_also_refuses_duplicates_and_an_unmet_facet_obligation(self):
        self.assert_refused(_set(baseline("embedded"), "profiles",
                                 ["embedded", "embedded", "realtime", "streaming"]),
                            rule="OAIF2-011", where="profiles",
                            fragment="expected a unique list of at most 19 profiles",
                            label="duplicated profile", baseline_name="embedded",
                            path="profiles")
        document = baseline("agent")
        document["profiles"] = list(document["profiles"]) + ["stateful"]
        self.assert_refused(document, rule="OAIF2-011", where="profiles",
                            fragment="stateful and stateless conflict", label="state conflict",
                            baseline_name="agent", path="profiles")
        # "streaming" obliges a stream member: changing the member kind is the one
        # field that separates this branch from the baseline pass.
        self.assert_refused(with_field("embedded", "members.speed.kind", "event"),
                            rule="OAIF2-011", where="profiles.streaming",
                            fragment="requires a stream member",
                            label="streaming without a stream member",
                            baseline_name="embedded", path="members.speed.kind")

    def test_oaif2_011_refuses_a_state_profile_that_disagrees_with_the_state_facet(self):
        """A profile is a claim about the facets, so the two have to agree in both
        directions. The conforming half is asserted first: a stateless profile with a
        stateless facet is legal, which is what makes the refusal specific."""
        document = baseline("stateful")
        document["profiles"] = ["stateless"]
        document["facets"]["state"] = {"mode": "stateless"}
        self.assert_conforms(document, label="stateless profile with a stateless facet")
        document["profiles"] = ["stateful"]
        with self.assertRaises(ContractRefusal) as caught:
            validate_contract(document)
        self.assertEqual(caught.exception.rule, "OAIF2-011")
        self.assertEqual(caught.exception.where, "facets.state.mode")
        self.assertIn("must be stateful", caught.exception.reason)

    # -- OAIF2-012: embedded allocation --------------------------------------
    def test_oaif2_012_refuses_dynamic_allocation_under_the_embedded_profile(self):
        self.assert_refused(with_field("embedded", "facets.resource.allocation", "dynamic"),
                            rule="OAIF2-012", where="facets.resource.allocation",
                            fragment="embedded requires static or bounded allocation",
                            label="dynamic allocation", baseline_name="embedded",
                            path="facets.resource.allocation")

    def test_oaif2_012_accepts_both_allocations_it_names(self):
        """Without this, the row above could be refusing "embedded" or "resource",
        not the allocation value it claims to refuse."""
        for allocation in ("static", "bounded"):
            with self.subTest(allocation=allocation):
                self.assert_conforms(with_field("embedded", "facets.resource.allocation",
                                                allocation),
                                     label=f"{allocation} allocation under embedded")

    # -- OAIF2-014: state machine integrity ----------------------------------
    def test_oaif2_014_refuses_an_initial_state_that_was_never_declared(self):
        self.assert_refused(with_field("stateful", "facets.state.initial", "standby"),
                            rule="OAIF2-014", where="facets.state.initial",
                            fragment="unknown initial state", label="unknown initial state",
                            baseline_name="stateful", path="facets.state.initial")

    def test_oaif2_014_also_refuses_shadowing_ambiguity_and_unknown_triggers(self):
        self.assert_refused(with_field("stateful", "facets.state.system_events", ["set_mode"]),
                            rule="OAIF2-014", where="facets.state.system_events",
                            fragment="system event shadows a member", label="shadowed member",
                            baseline_name="stateful", path="facets.state.system_events")
        ambiguous = baseline("stateful")
        ambiguous["facets"]["state"]["transitions"].append(
            {"from": "ready", "trigger": "set_mode", "to": "ready"})
        self.assert_refused(ambiguous, rule="OAIF2-014", where="facets.state.transitions[2]",
                            fragment="ambiguous transition", label="two outcomes for one trigger")
        unknown = baseline("stateful")
        unknown["facets"]["state"]["transitions"] = [
            {"from": "ready", "trigger": "never_declared", "to": "configured"}]
        self.assert_refused(unknown, rule="OAIF2-014", where="facets.state.transitions[0]",
                            fragment="unknown state or trigger", label="unknown trigger")
        # Conforming control for the transition shape itself: one more legal
        # transition over the declared states is accepted.
        legal = baseline("stateful")
        legal["facets"]["state"]["transitions"].append(
            {"from": "ready", "trigger": "reset", "to": "ready"})
        self.assert_conforms(legal, label="an additional unambiguous transition")

    # -- OAIF2-015: effect and trust coherence -------------------------------
    def test_oaif2_015_refuses_a_read_only_property_that_declares_a_write_effect(self):
        self.assert_refused(with_field("temperature", "members.temperature.effect",
                                       "logical_write"),
                            rule="OAIF2-015", where="members.temperature",
                            fragment="read-only property cannot declare write effect",
                            label="read-only with write effect", baseline_name="temperature",
                            path="members.temperature.effect")

    def test_oaif2_015_also_refuses_the_converse_and_the_trust_consequences(self):
        self.assert_refused(with_field("temperature", "members.temperature.access", "readwrite"),
                            rule="OAIF2-015", where="members.temperature",
                            fragment="writable property requires logical_write or physical effect",
                            label="writable without an effect", baseline_name="temperature",
                            path="members.temperature.access")
        self.assert_refused(with_field("stateful", "facets.trust.integrity", False),
                            rule="OAIF2-015", where="facets.trust",
                            fragment="secure profile requires integrity and revocation",
                            label="secure profile without integrity", baseline_name="stateful",
                            path="facets.trust.integrity")
        # A truthy string is not a boolean: reading "no" as false is a silent widening.
        self.assert_refused(with_field("stateful", "facets.trust.integrity", "yes"),
                            rule="OAIF2-015", where="facets.trust.integrity",
                            fragment="expected a boolean", label="string as integrity",
                            baseline_name="stateful", path="facets.trust.integrity")
        self.assert_refused(with_field("simulator", "members.run.effect", "physical"),
                            rule="OAIF2-015", where="members.run",
                            fragment="effectful member requires explicit trust facet",
                            label="effect without a trust facet", baseline_name="simulator",
                            path="members.run.effect")

    # -- OAIF2-016: safety obligations ---------------------------------------
    def test_oaif2_016_refuses_a_safety_facet_without_assumptions(self):
        """A safety facet with no stated assumptions is the most over-readable
        declaration in the set: it looks like assurance and carries none."""
        self.assert_refused(with_field("safety", "facets.safety.assumptions", []),
                            rule="OAIF2-016", where="facets.safety.assumptions",
                            fragment="expected 1..128 unique assumption strings",
                            label="empty assumptions", baseline_name="safety",
                            path="facets.safety.assumptions")

    def test_oaif2_016_refuses_a_physical_effect_without_safety_and_timing(self):
        self.assert_refused(with_field("stateful", "members.set_mode.effect", "physical"),
                            rule="OAIF2-016", where="members.set_mode",
                            fragment="physical effect requires safety and timing facets",
                            label="physical without facets", baseline_name="stateful",
                            path="members.set_mode.effect")

    def test_oaif2_016_refuses_best_effort_timing_under_a_physical_effect(self):
        """Two conditions have to hold at once for this branch, so the control is the
        composed document and the perturbation is the single timing-class token."""
        composed = baseline("safety")
        composed["members"]["valve"] = {"kind": "operation", "input": "bool", "output": "bool",
                                        "execution": "sync", "effect": "physical", "errors": {}}
        self.assert_conforms(composed, label="physical operation with safety and hard timing")
        document = _set(copy.deepcopy(composed), "facets.timing.class", "best_effort")
        self.assertEqual(_changed_paths(composed, document), ["facets.timing.class"])
        self.assert_refused(document, rule="OAIF2-016", where="facets.timing.class",
                            fragment="cannot be best effort for a physical effect",
                            label="best effort under a physical effect")

    # -- OAIF2-033: extensions -----------------------------------------------
    def test_oaif2_033_refuses_the_contract_that_demands_an_unadmitted_extension(self):
        """The refusal is whole-contract, never a downgrade of the requirement to a
        wish: a consumer that skipped the extension instead would be advertising an
        interface that cannot satisfy it."""
        self.assert_conforms(baseline("temperature"), label="no extensions declared")
        document = baseline("temperature")
        document["required_extensions"] = {
            "org.example.synthetic.extension": {
                "specification": {"uri": "urn:example:synthetic-extension-schema",
                                  "version": "1.0.0", "sha256": "1" * 64},
                "scope": "declares one additional member"}}
        self.assert_refused(document, rule="OAIF2-033", where="required_extensions",
                            fragment="no extension is admitted at this revision",
                            label="required extension")
        # Reporting mode enumerates instead of admitting, and the verdict still refuses.
        record = inspect_candidate(document)
        self.assertEqual(record["status"], "UNSUPPORTED_REQUIRED_EXTENSION")
        self.assertEqual(record["unadmitted_required_extensions"],
                         ["org.example.synthetic.extension"])
        self.assertEqual(record["release_eligibility"], "BLOCKED")
        self.assertIs(record["normative_admission"], False)

    def test_oaif2_033_also_refuses_an_extension_table_that_is_not_a_namespaced_object(self):
        for value in (5, "org.example.single", [{"a": 1}]):
            with self.subTest(value=repr(value)):
                document = baseline("temperature")
                document["extensions"] = value
                with self.assertRaises(ContractRefusal) as caught:
                    validate_contract(document)
                self.assertEqual(caught.exception.rule, "OAIF2-033")
                self.assertIn("expected an object holding 0..32 namespaced entries",
                              caught.exception.reason)
        crowded = baseline("temperature")
        crowded["extensions"] = {f"org.example.synthetic.p{index}": {} for index in range(33)}
        self.assert_refused(crowded, rule="OAIF2-033", where="extensions",
                            fragment="expected an object holding 0..32 namespaced entries",
                            label="33 extension keys")
        conforming = baseline("temperature")
        conforming["extensions"] = {f"org.example.synthetic.p{index}": {}
                                    for index in range(32)}
        self.assert_conforms(conforming, label="32 namespaced extension keys")

    # -- OAIF2-034: availability ---------------------------------------------
    def test_oaif2_034_refuses_an_optional_member_that_triggers_a_required_transition(self):
        self.assert_refused(with_field("stateful", "members.set_mode.availability", "optional"),
                            rule="OAIF2-034", where="facets.state.transitions[0]",
                            fragment="optional member cannot trigger a required state transition",
                            label="optional trigger", baseline_name="stateful",
                            path="members.set_mode.availability")

    def test_oaif2_034_is_why_availability_defaults_to_required(self):
        """Absence means required. If a consumer read a missing availability as
        optional, the refusal above would fire on the candidate's own example, and a
        silently optional member would be the more likely outcome instead."""
        self.assert_conforms(with_field("stateful", "members.set_mode.availability", "required"),
                             label="explicitly required trigger")
        document = baseline("stateful")
        self.assertNotIn("availability", document["members"]["set_mode"])
        self.assertIn("set_mode", [transition["trigger"]
                                   for transition in document["facets"]["state"]["transitions"]])
        self.assert_conforms(document, label="availability omitted, so required")

    # -- OAIF2-029: external types are reported, never resolved --------------
    def test_oaif2_029_is_declared_as_reporting_and_not_as_a_refusal(self):
        """The id the module docstring listed among the enforced rules but which has
        no call site. Nothing here pretends otherwise: the validator neither resolves
        nor executes an ``external`` type, it lists it and leaves the semantics
        NOT_ASSESSED, which is the honest content of the claim."""
        record = inspect_candidate(baseline("external"))
        self.assertEqual(record["external_types"], ["ExternalObservation"])
        self.assertEqual(record["external_semantics"], "NOT_ASSESSED")
        self.assertEqual(record["status"], "VALID_CANDIDATE")
        self.assertEqual(record["qualification"], "NOT_ASSESSED_BY_REFERENCE_TOOL")
        self.assertEqual(record["runtime_conformance"], "NOT_ASSESSED")
        self.assertEqual(record["consumer_cutover"], "NOT_AUTHORIZED")
        without = inspect_candidate(baseline("temperature"))
        self.assertEqual(without["external_types"], [])
        self.assertEqual(without["external_semantics"], "NOT_DECLARED",
                         "an undeclared external type must not read as an assessed one")

    def test_oaif2_029_and_the_prose_delegations_raise_no_rule_id_anywhere(self):
        """Measured from the module's own bytes, so an upgrade cannot be silent."""
        raised = raised_rule_ids()
        self.assertNotIn("OAIF2-029", raised,
                         "OAIF2-029 has a behavioural row, not a refusal row; if a call site "
                         "appeared, this matrix owes it a perturbation")
        for undeclared in ("OAIF2-013", "OAIF2-028"):
            self.assertNotIn(undeclared, raised,
                             f"{undeclared} is neither raised here nor named by the delegation "
                             f"record, so it must not be listed as enforced")
        # DELEGATED_RULES is one prose string that carries no rule ids at all, which is
        # why the corrected module docstring describes it as prose rather than as a
        # register a reader could map verdicts against.
        self.assertIsInstance(DELEGATED_RULES, str)
        self.assertFalse(re.search(r"OAIF2-\d{3}", DELEGATED_RULES),
                         "the delegation record names no rule id; the docstring may not imply "
                         "that a reader can resolve a delegation to an id from it")
        self.assertIn("reference checker", DELEGATED_RULES)

    def test_every_rule_id_the_module_raises_is_named_by_this_matrix(self):
        """The anti-drift gate: a refusal id added to, or dropped from, the module
        breaks this row instead of quietly joining the fourteen that had no test."""
        raised = raised_rule_ids()
        self.assertEqual(raised, set(COVERED_RULES) - {"OAIF2-029"},
                         f"raised but uncovered: {sorted(raised - set(COVERED_RULES))}; "
                         f"covered but unraised: {sorted(set(COVERED_RULES) - {'OAIF2-029'} - raised)}")
        named = set()
        for attribute in dir(type(self)):
            if attribute.startswith("test_"):
                named.update(re.findall(r"OAIF2-\d{3}",
                                         inspect.getsource(getattr(type(self), attribute))))
        self.assertEqual(set(COVERED_RULES) - named, set(),
                         "every id in COVERED_RULES has to appear in a test body, so a grep "
                         "for the id finds its instrument")
        self.assertEqual(named - set(COVERED_RULES), {"OAIF2-013", "OAIF2-028"},
                         "the only other ids this file may name are the two it measures as "
                         "neither raised nor delegated; naming a third means the enforced set "
                         "moved and COVERED_RULES did not")


class InstrumentFailsAsIntendedTests(RefusalAssertions, unittest.TestCase):
    """Known-answer controls: these instruments have to be able to fail.

    Each row feeds the shared assertion helper a deliberately wrong expectation --
    the wrong id, the wrong message, the wrong location, no perturbation at all --
    and requires an ``AssertionError``. If any row here stops failing, the
    per-id rows above have become decoration.
    """

    def test_unperturbed_candidate_contracts_pass_the_validator(self):
        for name in BASELINES:
            with self.subTest(baseline=name):
                self.assert_conforms(baseline(name), label=name)

    def test_a_refusal_instrument_with_no_perturbation_fails(self):
        """Vacuity control: an unbreached document must not satisfy ``assert_refused``."""
        with self.assertRaises(AssertionError):
            self.assert_refused(baseline("temperature"), rule="OAIF2-006",
                                fragment="unresolved type", where="members.current.type",
                                label="vacuous instrument")

    def test_asserting_another_rules_message_against_a_refusal_fails(self):
        """The premise check the audit asked for: OAIF2-006's prose against the
        OAIF2-010 perturbation, and OAIF2-006's id against OAIF2-010's prose."""
        document = with_field("stateful", "members.set_mode.execution", "async")
        with self.assertRaises(AssertionError):
            self.assert_refused(document, rule="OAIF2-010", fragment="unresolved type",
                                where="members.set_mode", label="wrong fragment")
        with self.assertRaises(AssertionError):
            self.assert_refused(document, rule="OAIF2-006",
                                fragment="asynchronous member requires delivery facet",
                                where="members.set_mode", label="wrong rule id")
        with self.assertRaises(AssertionError):
            self.assert_refused(document, rule="OAIF2-010",
                                fragment="asynchronous member requires delivery facet",
                                where="members.current.type", label="wrong location")

    def test_asserting_the_wrong_rule_id_against_a_second_perturbation_fails(self):
        document = with_field("embedded", "facets.resource.allocation", "dynamic")
        with self.assertRaises(AssertionError):
            self.assert_refused(document, rule="OAIF2-011",
                                fragment="embedded requires static or bounded allocation",
                                where="facets.resource.allocation", label="wrong id, 011")
        with self.assertRaises(AssertionError):
            self.assert_refused(document, rule="OAIF2-012",
                                fragment="stateful and stateless conflict",
                                where="facets.resource.allocation", label="wrong prose, 012")
        # And the right expectation on the same document does pass, so the failures
        # above are attributed to the wrongness of the expectation and not to the row.
        self.assert_refused(document, rule="OAIF2-012",
                            fragment="embedded requires static or bounded allocation",
                            where="facets.resource.allocation", label="correct expectation")

    def test_a_multi_field_perturbation_is_rejected_as_not_minimal(self):
        document = baseline("temperature")
        document["format"] = "oaif/2.0.1"
        document["version"] = "01.0.0"
        self.assertEqual(_changed_paths(baseline("temperature"), document),
                         ["format", "version"])
        with self.assertRaises(AssertionError):
            self.assert_refused(document, rule="OAIF2-005", fragment="must be the constant",
                                where="format", label="two-field perturbation",
                                baseline_name="temperature", path="format")

    def test_a_prose_fragment_from_a_different_call_site_of_the_same_id_fails(self):
        """Same id, different branch: matching only the id would let any OAIF2-004
        refusal stand in for the closed-shape assertion."""
        document = with_field("temperature", "members.temperature.access", "rw")
        with self.assertRaises(AssertionError):
            self.assert_refused(document, rule="OAIF2-004", fragment="unknown field(s)",
                                where="members.temperature.access", label="wrong 004 branch")
        self.assert_refused(document, rule="OAIF2-004", fragment="access must be one of",
                            where="members.temperature.access", label="right 004 branch")

    def test_the_record_never_reads_as_an_acceptance(self):
        """A green row is a candidate status, not a grant. Asserted because fifteen
        passing ids would otherwise be quotable as conformance.

        The fields below are the refusal of that reading, and they fail closed if a
        future edit turns any of them into a positive claim.
        """
        record = inspect_candidate(baseline("temperature"))
        self.assertEqual(record["status"], "VALID_CANDIDATE")
        self.assertEqual(record["release_eligibility"], "BLOCKED")
        self.assertEqual(record["qualification"], "NOT_ASSESSED_BY_REFERENCE_TOOL")
        self.assertEqual(record["runtime_conformance"], "NOT_ASSESSED")
        self.assertEqual(record["consumer_cutover"], "NOT_AUTHORIZED")
        self.assertIs(record["normative_admission"], False)
        self.assertIn("reference tool remains the authority", record["enforced_rule_scope"])
        self.assertEqual(record.get("reviewer"), None, "no reviewer may be recorded")
        self.assertEqual(record.get("review_date"), None, "no review date may be recorded")


if __name__ == "__main__":
    unittest.main()
