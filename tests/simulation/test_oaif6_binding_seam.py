# SPDX-License-Identifier: Apache-2.0
"""Tests for the Edition 6 binding seam that both forward families resolve their tuple through.

:mod:`engineering.simulation.oaif6_binding_seam` is the single place ``engineering.simulation`` asks the
pinned Edition 6 register which tuple it is allowed to bind. The seam reaches the ledger as a *bound
authority* rather than a static ``simulation -> integration`` import, because
``docs/architecture/package-layering.json`` documents exactly eight such statements and a lane may not
republish a generated register. Every expectation below is written from what the register states for the
tuple, not from what this file remembers about it: the pinned rows are read with the ledger's own
``load_ledger`` / ``catalogue_rows`` at test time.

What a pass here does not establish. No AMQP server, broker, FMI toolchain or co-simulation host is
contacted: the seam reads metadata, and the two family entrypoints run their legs over a
``socket.socketpair()`` inside this process. LANGUAGE.md:46 states that mapping acceptance confers no
native protocol support and README.md:19 that serialization and transport need separate evidence; neither
statement is discharged by anything in this file, and :data:`seam.NOT_RUN` is asserted as present rather
than as a claim.
"""
import types
import unittest

from engineering.integration.oaif import edition6_interop_ledger as ledger_module
from engineering.integration.oaif.edition6_interop_ledger import (InteropRefusal, catalogue_rows,
                                                                load_ledger)
from engineering.simulation import oaif6_amqp_session as amqp_session
from engineering.simulation import oaif6_binding_seam as seam
from engineering.simulation import oaif6_fmi_description as fmi
from engineering.simulation.oaif6_amqp_session import AmqpRefusal
from engineering.simulation.oaif6_amqp_session import edition6_exchange_for_tuple
from engineering.simulation.oaif6_fmi_description import FmiRefusal, edition6_projection_for_tuple

#: Bound at import so the family modules' register reads reach the real register rather than refusing
#: ``LEDGER_SEAM_UNBOUND``: the same shape ``tests/simulation/test_oaif6_xcdr_codec.py`` uses.
seam.bind_ledger_authority(ledger_module)

AMQP_TUPLE = ("AMQP", "1.0", "vehicle/speed")
FMI_TUPLE = ("FMI", "3.0.2", "Speed")
#: A triple no Edition 6 bundle states, so the refusal path is about the register and not about spelling.
ABSENT_TUPLE = ("AMQP", "1.0", "vehicle/not_in_any_register")
#: The tier from which the shared admission gate stops refusing, read from the ledger's own vocabulary.
ADMISSION_FLOOR = "METADATA_PROJECTION"


def register_admission(key):
    """What the committed register implies about a tuple: its rows, the strongest one, and the floor answer.

    Rewritten 2026-12-30 (interoperability wave E integration). This file asserted "the tuple refuses
    today" as a constant. That was true the day the lane wrote it and false the moment the
    orchestrator's ledger edit moved the row: interoperability wave D promoted nine tuples and wave E
    promotes five more, and the nine red consolidated legs on `pre-main` were this staleness, not nine
    lost bindings. The answer is now derived from the rows the register carries and compared in both
    directions, so a promotion and a silent demotion both surface here. Nothing was removed: the derived
    form also pins the winning row id and tier, which the constant could not speak about at all.
    """
    rows = [row for row in load_ledger()["rows"]
            if (row["target"], row["edition"], row["selector"]) == key]
    best = max(rows, key=lambda row: ledger_module.tier_rank(row["evidence_tier"])) if rows else None
    admits = best is not None and ledger_module.tier_rank(best["evidence_tier"]) >= \
        ledger_module.tier_rank(ADMISSION_FLOOR)
    return rows, best, admits


def amqp_guard(condition, reason, detail):
    """The session guard shape, so the seam can be checked without importing its caller's exception."""
    if not condition:
        raise AmqpRefusal(reason, detail)


def refusal(call, *args, **kwargs):
    """Run a call that must refuse and hand back the reason token it named."""
    try:
        call(*args, **kwargs)
    except (seam.SeamRefusal, AmqpRefusal, FmiRefusal, InteropRefusal) as caught:
        return caught
    raise AssertionError(f"{call!r} returned instead of refusing")


class AuthorityBindingTests(unittest.TestCase):
    def test_the_bound_authority_is_the_real_ledger_module(self):
        state = seam.authority_state()
        self.assertEqual(state["authority"], ledger_module.__name__)
        self.assertEqual(state["corpus"], ledger_module.CATALOGUE)
        self.assertEqual(state["ledger_path"], ledger_module.LEDGER_RELPATH)
        for name in seam.CAPABILITIES:
            self.assertIn(name, state["capabilities"])
        self.assertTrue(callable(getattr(ledger_module, "catalogue_rows")))

    def test_an_unbound_seam_refuses_before_it_reads_anything(self):
        # The refusal has to be the seam's own, not a NameError from a missing global: an unbound seam
        # that fell back to a remembered row would be worse than one that stops.
        previous = seam.unbind_ledger_authority()
        self.addCleanup(seam.bind_ledger_authority, previous)
        caught = refusal(seam.catalogue_rows)
        self.assertEqual(caught.reason, "LEDGER_SEAM_UNBOUND")
        self.assertIn("edition6_interop_ledger", str(caught))
        self.assertEqual(refusal(seam.amqp_row_for, *AMQP_TUPLE).reason, "LEDGER_SEAM_UNBOUND")
        self.assertEqual(refusal(seam.fmi_row_for, *FMI_TUPLE).reason, "LEDGER_SEAM_UNBOUND")
        self.assertEqual(refusal(seam.catalogue_row_for, *ABSENT_TUPLE).reason, "LEDGER_SEAM_UNBOUND")

    def test_a_stand_in_that_cannot_answer_the_register_is_not_boundable(self):
        short = types.SimpleNamespace(catalogue_rows=ledger_module.catalogue_rows,
                                      load_ledger=ledger_module.load_ledger)
        self.assertEqual(refusal(seam.bind_ledger_authority, short).reason, "AUTHORITY_CAPABILITY_ABSENT")
        # The rejected binding left the real authority in place, so the register still reads.
        self.assertIn(AMQP_TUPLE, seam.catalogue_rows())


class RegisterReadTests(unittest.TestCase):
    def test_the_seam_returns_the_register_own_rows(self):
        rows = seam.catalogue_rows()
        self.assertEqual(sorted(rows), sorted(catalogue_rows()))
        for key in (AMQP_TUPLE, FMI_TUPLE):
            with self.subTest(tuple=key):
                self.assertEqual(rows[key], seam.catalogue_row_for(*key))

    def test_an_unregistered_tuple_refuses_by_name(self):
        caught = refusal(seam.catalogue_row_for, *ABSENT_TUPLE)
        self.assertEqual(caught.reason, "MAPPING_ROW_ABSENT")
        for text in ("mappings.json", repr(ABSENT_TUPLE)):
            self.assertIn(text, str(caught))
        self.assertEqual(refusal(seam.amqp_row_for, *ABSENT_TUPLE).reason, "MAPPING_ROW_ABSENT")
        self.assertEqual(refusal(seam.fmi_row_for, "FMI", "3.0.2", "NotAProperty").reason,
                         "MAPPING_ROW_ABSENT")

    def test_the_refusal_tracks_the_register_rather_than_the_argument(self):
        # Positive control for the fixture above: the same call that succeeds for a registered tuple
        # refuses when the authority is handed a register with that row removed, so the refusal is not
        # a constant the absent triple happens to hit.
        full = ledger_module.catalogue_rows()
        shim = types.SimpleNamespace(
            catalogue_rows=lambda: {key: row for key, row in full.items() if key != AMQP_TUPLE},
            bundle_mapping_rows=ledger_module.bundle_mapping_rows,
            load_ledger=ledger_module.load_ledger, require_admitted=ledger_module.require_admitted,
            assert_no_mandatory_loss=ledger_module.assert_no_mandatory_loss,
            conversion_factor=ledger_module.conversion_factor,
            InteropRefusal=ledger_module.InteropRefusal)
        seam.bind_ledger_authority(shim)
        self.addCleanup(seam.bind_ledger_authority, ledger_module)
        self.assertNotIn(AMQP_TUPLE, seam.catalogue_rows())
        self.assertEqual(refusal(seam.catalogue_row_for, *AMQP_TUPLE).reason, "MAPPING_ROW_ABSENT")
        # The FMI row is still in the same reduced register, so the same code path still resolves it.
        self.assertEqual(seam.catalogue_row_for(*FMI_TUPLE)["member"], "property")

    def test_a_ledger_refusal_surfaces_as_the_seam_own_typed_refusal(self):
        def broken_call(*_args, **_kwargs):
            raise ledger_module.InteropRefusal("DUPLICATE_TUPLE", "this register states the tuple twice")

        broken = types.SimpleNamespace(
            **{name: broken_call for name in seam.CAPABILITIES if name != "InteropRefusal"},
            InteropRefusal=ledger_module.InteropRefusal)
        seam.bind_ledger_authority(broken)
        self.addCleanup(seam.bind_ledger_authority, ledger_module)
        self.assertEqual(refusal(seam.catalogue_rows).reason, "REGISTER_UNREADABLE")
        self.assertEqual(refusal(seam.bundle_rows, "edition6/other.json").reason, "BUNDLE_UNREADABLE")


class TupleResolutionTests(unittest.TestCase):
    def assert_resolves(self, binding, key, member):
        row, authority = binding["row"], binding["authority_row"]
        self.assertEqual(binding["family"], row["target"])
        self.assertEqual(binding["tuple"], list(key))
        for name in ("target", "edition", "selector", "member", "datatype", "unit", "meaning"):
            self.assertEqual(row[name], authority[name])
        self.assertEqual(row["member"], member)
        self.assertEqual(row["permitted_loss"], list(authority["loss"]))
        self.assertEqual(sorted(row["required_preservation"]), sorted(authority["mandatory"]))
        ledger_row = [entry for entry in load_ledger()["rows"] if entry.get("id") == row["id"]]
        self.assertEqual(len(ledger_row), 1)
        self.assertEqual(ledger_row[0]["id"], row["id"])
        self.assertEqual(binding["acceptance"], seam.NOT_RUN)
        self.assertEqual(binding["native_protocol_support"], "NOT_CONFERRED")
        self.assertEqual(binding["scope"], "REGISTER_ROW_RESOLUTION_ONLY_NO_TARGET_CONTACTED")
        # LANGUAGE.md:46: resolving the row is not admitting the tuple, so the ledger's own answer is
        # carried through rather than being upgraded to a pass by this seam -- and the answer is read out
        # of the rows instead of remembered here, which is what register_admission is for.
        rows, best, admits = register_admission(key)
        self.assertTrue(rows, f"no ledger row carries {key}: the derivation below would be vacuous")
        self.assertEqual(binding["admission"]["admitted"], admits)
        if admits:
            self.assertIsNone(binding["admission"]["reason"])
            self.assertEqual(binding["admission"]["row_id"], best["id"])
            self.assertEqual(binding["admission"]["evidence_tier"], best["evidence_tier"])
        else:
            self.assertEqual(binding["admission"]["reason"], "INTEROP_UNSUPPORTED")

    def test_the_amqp_tuple_resolves_to_the_register_row(self):
        binding = seam.amqp_row_for(*AMQP_TUPLE)
        self.assert_resolves(binding, AMQP_TUPLE, "event")
        self.assertEqual(binding["row"]["id"], "E6I-22-AMQP")
        self.assertEqual(binding["declared_loss"], ["delivery"])

    def test_the_fmi_tuple_resolves_to_the_register_row(self):
        binding = seam.fmi_row_for(*FMI_TUPLE)
        self.assert_resolves(binding, FMI_TUPLE, "property")
        self.assertEqual(binding["row"]["id"], "E6I-15-FMI")
        self.assertEqual(binding["declared_loss"], ["clock"])

    def test_an_inbound_leg_and_another_family_refuse(self):
        self.assertEqual(refusal(seam.register_row, *AMQP_TUPLE, family="AMQP", direction="in").reason,
                         "DIRECTION_UNSUPPORTED")
        self.assertEqual(refusal(seam.register_row, *AMQP_TUPLE, family="DDS").reason,
                         "FAMILY_UNSUPPORTED")
        # The register declares this AMQP leg as an event; a family that can only bind a property has to
        # say so rather than reinterpreting the catalogue.
        self.assertEqual(refusal(seam.fmi_row_for, *AMQP_TUPLE).reason, "MEMBER_UNSUPPORTED")
        self.assertEqual(refusal(seam.amqp_row_for, *FMI_TUPLE).reason, "MEMBER_UNSUPPORTED")

    def test_the_drift_law_names_the_fields_two_copies_disagree_on(self):
        authority = seam.catalogue_row_for(*AMQP_TUPLE)
        bent = dict(authority, unit="km/h", datatype="float128")
        self.assertEqual(sorted(seam.row_drift_from_register(bent, authority)), ["datatype", "unit"])
        self.assertEqual(seam.row_drift_from_register(dict(authority), authority), ())
        caught = refusal(seam.assert_row_agrees_with_register, bent, authority, amqp_guard)
        self.assertEqual(caught.reason, "ROW_DISAGREES_WITH_CATALOGUE")
        for text in ("datatype", "unit"):
            self.assertIn(text, str(caught))


class UnitLawTests(unittest.TestCase):
    def test_the_probe_set_is_read_from_the_authority_not_copied(self):
        units = seam.conversion_probe_units("1")
        self.assertIn("km/h", units)
        self.assertIn("m/s", units)
        self.assertNotIn("1", units)
        declared = {row["unit"] for row in catalogue_rows().values()}
        endpoints = {edge for pair in ledger_module.PERMITTED_CONVERSIONS for edge in pair}
        self.assertEqual(units, tuple(sorted((declared | endpoints) - {"1"})))

    def test_the_register_unit_admits_no_conversion(self):
        row = seam.catalogue_row_for(*AMQP_TUPLE)
        self.assertEqual(row["unit"], "1")

        def accepting_guard(condition, reason, detail):
            if not condition:
                raise AssertionError(f"the unit law refused with {reason}: {detail}")

        factor = seam.unscaled_unit_factor(row["unit"], ledger_module.conversion_factor, accepting_guard)
        self.assertEqual(str(factor), "1")

    def test_a_lying_conversion_authority_refuses_through_the_caller_guard(self):
        # The seam hands the guard back to the caller, so the refusal the caller raises is its own type;
        # the tokens below are the ones ``bind_edition6_row`` is pinned to in the AMQP fixtures.
        seen: list[tuple[str, str]] = []

        def recording_guard(condition, reason, detail):
            if not condition:
                seen.append((reason, detail))
                raise AmqpRefusal(reason, detail)

        def liar(from_unit, to_unit):
            return 1 if from_unit == to_unit else 2

        def mute(from_unit, to_unit):
            raise InteropRefusal("NO_AUTHORITY", "this conversion authority refuses everything")

        with self.assertRaises(AmqpRefusal):
            seam.unscaled_unit_factor("1", liar, recording_guard)
        self.assertEqual(seen[0][0], "UNIT_CONVERSION_REFUSED")
        self.assertIn("km/h", seen[0][1])
        seen.clear()
        with self.assertRaises(AmqpRefusal):
            seam.unscaled_unit_factor("1", mute, recording_guard)
        self.assertEqual(seen[0][0], "UNIT_CONVERSION_REFUSED")
        self.assertIn("refuses even", seen[0][1])
        seen.clear()
        with self.assertRaises(AmqpRefusal):
            seam.unscaled_unit_factor("1", "not callable", recording_guard)
        self.assertEqual(seen, [("ARG_TYPE", "factor_for must be a callable unit-conversion authority")])
        seen.clear()
        self.assertIsNone(seam.unscaled_unit_factor("1", None, recording_guard))
        self.assertEqual(seen, [])


class AmqpEntrypointTests(unittest.TestCase):
    def test_a_registered_tuple_projects_without_the_caller_supplying_a_row(self):
        report = edition6_exchange_for_tuple(*AMQP_TUPLE, 513, sample_ns=7)
        self.assertEqual(report["row_id"], "E6I-22-AMQP")
        self.assertEqual(report["target"], AMQP_TUPLE[0])
        self.assertEqual(report["selector"], AMQP_TUPLE[2])
        self.assertEqual(report["projected_value"], 513)
        self.assertEqual(report["decoded_value"], 513)
        self.assertTrue(all(report["preserved"].values()))
        self.assertEqual(report["declared_loss"], ["delivery"])
        self.assertEqual(report["delivery_evidence"], amqp_session.NOT_RUN)
        self.assertEqual(report["transport"]["kind"], "socket.socketpair")
        self.assertEqual(report["transport"]["external_peer"], "NONE")
        self.assertEqual(report["native_protocol_support"], "NOT_CONFERRED")

    def test_an_unregistered_tuple_refuses_before_the_codec_is_reached(self):
        caught = refusal(edition6_exchange_for_tuple, *ABSENT_TUPLE, 1)
        self.assertEqual(caught.reason, "MAPPING_ROW_ABSENT")
        # The refusal is the seam's register read, so the row never reaches the framing layer at all.
        self.assertIn("mappings.json", str(caught))


class FmiEntrypointTests(unittest.TestCase):
    def test_a_registered_tuple_projects_onto_a_declared_variable(self):
        report = edition6_projection_for_tuple(*FMI_TUPLE)
        self.assertEqual(report["row_id"], "E6I-15-FMI")
        self.assertEqual(report["variable"]["fmi_type"], "Integer")
        self.assertEqual(report["variable"]["name"], FMI_TUPLE[2])
        self.assertEqual(report["unit"], "1")
        self.assertEqual(report["register_mandatory"], ["meaning"])
        self.assertEqual(report["declared_loss"], ["clock"])
        self.assertEqual(report["projection_losses"], ["signedness"])
        self.assertTrue(report["meaning_preserved"])
        self.assertEqual(report["tuple_acceptance"], seam.NOT_RUN)
        self.assertEqual(report["instantiation"], "NOT RUN")
        self.assertEqual(report["solver_execution"], "NOT RUN")
        self.assertEqual(report["native_protocol_support"], "NOT_CONFERRED")
        # Rewritten 2026-12-30 (interoperability wave E integration): the lane pinned a refusal this FMI
        # tuple no longer earns, because wave D's E6I-S-FMI-FWD row tiered it. The report's admission half
        # must equal the register's own answer in either state, so the derivation replaces the constant.
        rows, best, admits = register_admission(FMI_TUPLE)
        self.assertTrue(rows, f"no ledger row carries {FMI_TUPLE}, so the check below is vacuous")
        self.assertEqual(report["admission"]["admitted"], admits)
        self.assertEqual(report["admission"]["reason"], None if admits else "INTEROP_UNSUPPORTED")
        if admits:
            self.assertEqual(report["admission"]["row_id"], best["id"])
            self.assertEqual(report["admission"]["evidence_tier"], best["evidence_tier"])

    def test_an_unregistered_tuple_refuses_before_the_descriptor_is_built(self):
        caught = refusal(edition6_projection_for_tuple, "FMI", "3.0.2", "Absent")
        self.assertEqual(caught.reason, "MAPPING_ROW_ABSENT")
        self.assertEqual(refusal(edition6_projection_for_tuple, *AMQP_TUPLE).reason, "MEMBER_UNSUPPORTED")


class NoLocalRowTests(unittest.TestCase):
    def test_the_families_carry_no_copy_of_the_tuple_they_bind(self):
        # The seam is the only place the register is consulted, so a tuple restated in a family module
        # would be a table this lane failed to delete rather than a projection of a row.
        self.assertFalse(hasattr(amqp_session, "ROW_FIELDS"))
        for module in (amqp_session, fmi, seam):
            with self.subTest(module=module.__name__):
                self.assertNotIn("REQUIRED_ROW_LOSS", dir(module))
                self.assertNotIn("REQUIRED_ROW_PRESERVATION", dir(module))
        self.assertEqual(seam.SHARED_FIELDS, ("target", "edition", "selector", "member", "datatype",
                                              "unit", "meaning"))
        row = [entry for entry in load_ledger()["rows"] if entry.get("id") == "E6I-22-AMQP"][0]
        for name in seam.ROW_FIELDS:
            self.assertIn(name, row, f"the ledger row states no {name} this seam requires")
        stripped = {key: value for key, value in row.items() if key != "direction"}
        self.assertEqual(refusal(amqp_session.bind_edition6_row, stripped).reason, "ROW_FIELD_MISSING")


if __name__ == "__main__":
    unittest.main()
