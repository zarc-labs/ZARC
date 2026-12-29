# SPDX-License-Identifier: Apache-2.0
"""Round-trip and refusal cases for the versioned Studio project/configuration exchange.

Authored for hosted CI, not executed locally (campaign execution order). Cases cover the exchange
itself rather than the happy path of one version:

* a document at an **unadmitted major** is refused with `unsupported_major`, and a document whose
  version string is unreadable is refused with `unknown_version` — two different answers, because
  "we have never seen 3" and "that is not a version" need different repairs;
* an **unknown record type** is refused rather than loaded leniently;
* **every migration this module offers is reversible**, and a migration whose inverse would not
  reproduce the original bytes is refused instead of applied one way;
* authored / observed-deployed / synthetic-example classes cannot be mixed in one batch;
* **no record can state a deployment**: `deployed` and `production_update` are false in every
  emitted record, asserted rather than assumed from the module's prose.

Expected values come from the module's own declared registry and from the Studio behaviour recorded
in `docs/governance/oaif6-studio-operation-matrix-2026-12-28.json`, not from regenerating whatever
the implementation currently emits.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import unittest

from engineering.local_exchange import studio_operations as operations
from engineering.local_exchange import studio_project_exchange as exchange

ROOT = Path(__file__).resolve().parents[2]
COMMIT = "a" * 40


def project(major=2, **overrides):
    base = {
        "schema": "zarc.project/%d.0.0" % major,
        "exchange_profile": exchange.MODULE_IDENTITY,
        "provenance_class": "authored",
        "project_id": "PROJ-DEMO-01",
        "name": "demo virtual lab project",
        "source_commit": COMMIT,
        "provider_profile": "native-core",
        "capabilities": (["run-batch", "observe", "cancel"] if major == 1 else
                         [{"capability": "run-batch", "asserted_by": "provider advertisement"},
                          {"capability": "observe", "asserted_by": "provider advertisement"},
                          {"capability": "cancel", "asserted_by": "provider advertisement"}]),
        "configuration_refs": ["CFG-DEMO-01"],
        "created_utc": "2026-12-28T00:00:00Z",
        "authoring": {"actor": "engineer", "tool": "zarc", "tool_version": "4.0.0"},
    }
    base.update(overrides)
    return base


def configuration(major=2, **overrides):
    base = {
        "schema": "zarc.configuration/%d.0.0" % major,
        "exchange_profile": exchange.MODULE_IDENTITY,
        "provenance_class": "authored",
        "configuration_id": "CFG-DEMO-01",
        "project_id": "PROJ-DEMO-01",
        "parameters": {"step_ms": 10, "target_speed": 12.5} if major == 2 else
                      {"step_ms": 10, "target_speed": None},
        "declared_units": {"step_ms": "ms", "target_speed": "m/s"},
        "source_commit": COMMIT,
        "created_utc": "2026-12-28T00:00:00Z",
    }
    base.update(overrides)
    return base


class VersionNegotiationTests(unittest.TestCase):
    def test_declared_registry_shape_follows_the_estate_convention(self):
        registry = json.loads((ROOT / "interfaces" / "schemas" / "local-engineering"
                               / "registry.json").read_text(encoding="utf-8"))
        self.assertEqual(registry["schema"], "zarc.schema-registry/1.0.0")
        for name, bounds in exchange.REGISTRY.items():
            self.assertIn("current", bounds, name + " lacks a current version")
            self.assertIn("supported_major", bounds, name + " lacks an admitted major set")
            major = int(bounds["current"].split(".")[0])
            self.assertIn(major, bounds["supported_major"],
                          name + " current version is outside its own admitted majors")
            self.assertIsInstance(bounds["supported_major"], list)
            self.assertTrue(bounds["supported_major"], name + " admits no major at all")
        # the legacy record types keep their registry entries untouched by this lane
        for legacy in ("workspace", "case", "exchange-package"):
            self.assertIn(legacy, registry["schemas"])

    def test_resolve_separates_unadmitted_from_unreadable_from_unknown(self):
        self.assertTrue(exchange.resolve("project", "2.0.0")["admitted"])
        unadmitted = exchange.resolve("project", "3.0.0")
        self.assertFalse(unadmitted["admitted"])
        self.assertEqual(unadmitted["cause"], "unsupported_major")
        self.assertTrue(unadmitted["implemented_here"],
                        "project is a known type; only its major is out of range")
        unreadable = exchange.resolve("project", "01.0.0")
        self.assertEqual(unreadable["cause"], "unknown_version")
        unknown = exchange.resolve("teleport-plan", "1.0.0")
        self.assertEqual(unknown["cause"], "unknown_record_type")
        self.assertFalse(unknown["implemented_here"])
        causes = {unadmitted["cause"], unreadable["cause"], unknown["cause"]}
        self.assertEqual(len(causes), 3, "the three refusal causes collapsed into each other")

    def test_a_v1_project_still_loads_and_reports_its_major(self):
        made = exchange.validate_project(project(major=1))
        self.assertEqual(made["major"], 1)
        self.assertEqual(made["version"], "1.0.0")
        self.assertEqual(made["capabilities"], ["run-batch", "observe", "cancel"])
        self.assertEqual(made["provenance_class"], "authored")
        self.assertEqual(len(made["document_sha256"]), 64)

    def test_a_v2_project_loads(self):
        made = exchange.validate_project(project(major=2))
        self.assertEqual(made["major"], 2)
        self.assertEqual(made["capabilities"], ["run-batch", "observe", "cancel"])

    def test_unsupported_major_is_refused_as_a_version_statement(self):
        with self.assertRaises(exchange.ExchangeRefusal) as caught:
            exchange.validate_project(project(major=3))
        self.assertEqual(caught.exception.cause, "unsupported_major")

    def test_unreadable_version_is_not_reported_as_unsupported_major(self):
        broken = project(major=2)
        broken["schema"] = "zarc.project/two"
        with self.assertRaises(exchange.ExchangeRefusal) as caught:
            exchange.validate_project(broken)
        self.assertEqual(caught.exception.cause, "unknown_version")

    def test_a_different_record_type_in_a_project_slot_is_refused(self):
        swapped = project(major=2)
        swapped["schema"] = "zarc.configuration/2.0.0"
        with self.assertRaises(exchange.ExchangeRefusal) as caught:
            exchange.validate_project(swapped)
        self.assertEqual(caught.exception.cause, "unknown_record_type")

    def test_undeclared_field_is_a_refusal_not_something_ignored(self):
        extra = project(major=2)
        extra["auto_deploy"] = True
        with self.assertRaises(exchange.ExchangeRefusal) as caught:
            exchange.validate_project(extra)
        self.assertEqual(caught.exception.cause, "incompatible_configuration")
        self.assertIn("auto_deploy", caught.exception.details["fields"])

    def test_unknown_provider_profile_is_incompatible_not_ignored(self):
        with self.assertRaises(exchange.ExchangeRefusal) as caught:
            exchange.validate_project(project(major=2, provider_profile="qemu-magic"))
        self.assertEqual(caught.exception.cause, "incompatible_configuration")
        self.assertEqual(sorted(caught.exception.details["admitted"]),
                         sorted(operations.PROFILES))

    def test_only_advertised_profiles_are_admitted(self):
        for profile in sorted(operations.PROFILES):
            self.assertEqual(exchange.validate_project(project(major=2,
                                                               provider_profile=profile))
                             ["provider_profile"], profile)

    def test_asserting_interactive_control_is_refused(self):
        """The bridge refuses interactive control unconditionally; an exchange document that claims
        it anyway must be refused rather than downgraded to a warning."""
        for capability in operations.INTERACTIVE:
            for document in (
                    project(major=1, capabilities=["run-batch", capability]),
                    project(major=2, capabilities=[{"capability": capability,
                                                    "asserted_by": "engineer assumption"}])):
                with self.assertRaises(exchange.ExchangeRefusal) as caught:
                    exchange.validate_project(document)
                self.assertEqual(caught.exception.cause, "incompatible_configuration", capability)
                self.assertIn(capability, caught.exception.details["asserted"])
                self.assertEqual(caught.exception.details["provider_refusal"],
                                 operations.INTERACTIVE_REFUSAL)

    def test_capability_outside_the_bridge_vocabulary_is_refused(self):
        for document in (project(major=1, capabilities=["teleport"]),
                         project(major=2, capabilities=[{"capability": "teleport",
                                                         "asserted_by": "x"}])):
            with self.assertRaises(exchange.ExchangeRefusal):
                exchange.validate_project(document)

    def test_shape_rules(self):
        for mutate in (lambda d: d.pop("authoring"),
                       lambda d: d.update(source_commit="abc"),
                       lambda d: d.update(project_id="demo-1"),
                       lambda d: d.update(created_utc="28/12/2026"),
                       lambda d: d.update(capabilities=["run-batch"] * 2),
                       lambda d: d.update(configuration_refs=["not-an-id"]),
                       lambda d: d.update(exchange_profile="zarc.something-else/9"),
                       lambda d: d.update(provenance_class="guessed"),
                       lambda d: d["authoring"].update(extra=1)):
            document = project(major=2)
            mutate(document)
            with self.assertRaises(exchange.ExchangeRefusal):
                exchange.validate_project(document)

    def test_validate_rejects_a_non_object(self):
        for bad in (None, [], "zarc.project/1.0.0", 7):
            with self.assertRaises(exchange.ExchangeRefusal):
                exchange.validate_project(bad)


class ConfigurationExchangeTests(unittest.TestCase):
    def test_a_v1_and_a_v2_configuration_both_load(self):
        self.assertEqual(exchange.validate_configuration(configuration(major=1))["major"], 1)
        self.assertEqual(exchange.validate_configuration(configuration(major=2))["major"], 2)

    def test_a_parameter_without_a_unit_is_refused(self):
        document = configuration(major=2, declared_units={"step_ms": "ms"})
        with self.assertRaises(exchange.ExchangeRefusal) as caught:
            exchange.validate_configuration(document)
        self.assertEqual(caught.exception.cause, "incompatible_configuration")
        self.assertEqual(caught.exception.details["parameter"], "target_speed")

    def test_an_unrecognised_unit_is_refused_not_carried_through(self):
        document = configuration(major=2, declared_units={"step_ms": "furlongs",
                                                         "target_speed": "m/s"})
        with self.assertRaises(exchange.ExchangeRefusal) as caught:
            exchange.validate_configuration(document)
        self.assertEqual(caught.exception.cause, "incompatible_configuration")
        self.assertIn("furlongs", caught.exception.message)

    def test_the_clock_scales_the_estate_actually_uses_are_all_admissible(self):
        """Studio mixes ns / us / ms / s across its own contracts, so the exchange vocabulary has to
        name all four rather than force one label on the others."""
        for unit in ("ns", "us", "ms", "s"):
            document = configuration(major=2, parameters={"tick": 1},
                                    declared_units={"tick": unit})
            self.assertEqual(exchange.validate_configuration(document)["parameter_count"], 1, unit)

    def test_nested_configuration_is_refused(self):
        document = configuration(major=2, parameters={"a": {"b": 1}},
                                declared_units={"a": "count"})
        with self.assertRaises(exchange.ExchangeRefusal):
            exchange.validate_configuration(document)

    def test_a_v2_null_parameter_is_refused(self):
        document = configuration(major=2, parameters={"step_ms": None},
                                declared_units={"step_ms": "ms"})
        with self.assertRaises(exchange.ExchangeRefusal) as caught:
            exchange.validate_configuration(document)
        self.assertEqual(caught.exception.cause, "malformed")

    def test_orphan_configuration_is_refused_when_projects_are_named(self):
        with self.assertRaises(exchange.ExchangeRefusal) as caught:
            exchange.validate_configuration(configuration(major=2), known_projects={"PROJ-OTHER"})
        self.assertEqual(caught.exception.cause, "incompatible_configuration")
        self.assertTrue(exchange.validate_configuration(configuration(major=2),
                                                        known_projects={"PROJ-DEMO-01"}))

    def test_configuration_records_never_claim_deployment(self):
        made = exchange.validate_configuration(configuration(major=2))
        self.assertIs(made["deployed"], False)
        self.assertIs(made["production_update"], False)
        self.assertIs(made["applied"], False)
        self.assertEqual(made["execution_domain"], "virtual-only")
        self.assertEqual(made["physical_actuation"], "NOT_IN_SCOPE")
        self.assertEqual(made["acceptance"], "NOT RUN")


class MigrationTests(unittest.TestCase):
    def test_project_v1_to_v2_round_trips_byte_for_byte(self):
        original = project(major=1)
        planned = exchange.migrate_project(original, 2)
        self.assertTrue(planned["reversible"])
        self.assertEqual(planned["migration_id"], "MIG-PROJECT-1-2")
        self.assertEqual(planned["forward"]["schema"], "zarc.project/2.0.0")
        self.assertEqual(planned["original_sha256"], planned["restored_sha256"],
                         "the declared inverse did not reproduce the original document")
        self.assertEqual(planned["reverse"], original)
        # the forward document really is a valid v2 document
        self.assertEqual(exchange.validate_project(planned["forward"])["major"], 2)
        self.assertEqual(exchange.validate_project(planned["reverse"])["major"], 1)

    def test_configuration_v1_to_v2_round_trips_preserving_nulls(self):
        original = configuration(major=1)
        self.assertIsNone(original["parameters"]["target_speed"])
        planned = exchange.migrate_project(original, 2)
        self.assertEqual(planned["forward"]["_v1_nulls"], ["target_speed"])
        self.assertNotIn("target_speed", planned["forward"]["parameters"],
                         "the forward document still states a null the v2 shape forbids")
        self.assertEqual(exchange.validate_configuration(planned["forward"])["major"], 2)
        self.assertEqual(planned["original_sha256"], planned["restored_sha256"])
        self.assertEqual(planned["reverse"], original)

    def test_apply_migration_verifies_both_directions(self):
        original = project(major=1)
        planned = exchange.migrate_project(original, 2)
        forward = exchange.apply_migration(planned, "forward")
        self.assertEqual(forward["record_type"], "project")
        self.assertIs(forward["applied_to_system"], False)
        back = exchange.apply_migration(planned, "reverse")
        self.assertEqual(back["document_sha256"], exchange.document_sha256(original))
        with self.assertRaises(exchange.ExchangeRefusal):
            exchange.apply_migration(planned, "sideways")

    def test_a_migration_with_no_inverse_is_refused(self):
        """Reversibility is proven, not asserted: an inverse that no longer lands on the original is
        a refusal, so the caller cannot end up with a one-way conversion."""
        planned = exchange.migrate_project(project(major=1), 2)
        tampered = copy.deepcopy(planned)
        # the reverse still *parses*; only its identity no longer matches the original document
        tampered["original_sha256"] = hashlib.sha256(b"a different project").hexdigest()
        with self.assertRaises(exchange.ExchangeRefusal) as caught:
            exchange.apply_migration(tampered, "reverse")
        self.assertEqual(caught.exception.cause, "irreversible_migration")
        # and a structurally invalid inverse is caught by validation before identity is ever reached
        broken = copy.deepcopy(planned)
        broken["reverse"] = dict(broken["reverse"], schema="zarc.project/9.0.0")
        with self.assertRaises(exchange.ExchangeRefusal):
            exchange.apply_migration(broken, "reverse")

    def test_v2_project_with_real_attribution_is_not_reversibly_demotable(self):
        """A v2 capability asserted by a named owner carries information v1 cannot hold, so the
        inverse refuses instead of dropping the attribution quietly."""
        document = project(major=2, capabilities=[{"capability": "run-batch",
                                                   "asserted_by": "provider advertisement"}])
        with self.assertRaises(exchange.ExchangeRefusal) as caught:
            exchange.migrate_project(document, 1)
        self.assertEqual(caught.exception.cause, "irreversible_migration")

    def test_an_undeclared_migration_is_refused(self):
        for major, target in ((2, 4), (1, 3), (2, 3)):
            with self.assertRaises(exchange.ExchangeRefusal) as caught:
                exchange.migrate_project(project(major=major), target)
            self.assertEqual(caught.exception.cause, "irreversible_migration")

    def test_plan_migration_states_the_refusal_rather_than_raising_it(self):
        offered = exchange.plan_migration("project", 1, 2)
        self.assertTrue(offered["available"])
        self.assertTrue(offered["reversible"])
        self.assertEqual(offered["migration_id"], "MIG-PROJECT-1-2")
        refused = exchange.plan_migration("project", 2, 9)
        self.assertFalse(refused["available"])
        self.assertIsNone(refused["migration_id"])
        self.assertIn("no migration is declared", refused["reason"])

    def test_every_offered_migration_is_declared_reversible(self):
        for key, spec in exchange.MIGRATIONS.items():
            self.assertIn("reverse", spec, str(key) + " offers no inverse")
            self.assertIn("forward", spec, str(key) + " offers no forward path")
            self.assertTrue(spec["migration_id"].startswith("MIG-"))
            self.assertTrue(len(spec["description"]) > 20)
            planned = exchange.plan_migration(*key)
            self.assertTrue(planned["available"] and planned["reversible"])

    def test_record_types_without_a_migration_say_so(self):
        self.assertEqual(exchange.plan_migration("build-record", 1, 2)["available"], False)


class BuildAndResultRecordTests(unittest.TestCase):
    def setUp(self):
        self.validated = exchange.validate_project(project(major=2))
        self.build = exchange.build_record(
            self.validated, "native-core", COMMIT,
            {"cmake": "3.31.0", "cc": "gcc 14.2"},
            artifacts={"build/out.bin": "b" * 64, "build/out.map": "c" * 64})

    def test_build_record_is_bound_to_project_identity(self):
        self.assertEqual(self.build["project_id"], "PROJ-DEMO-01")
        self.assertEqual(self.build["project_sha256"], self.validated["document_sha256"])
        self.assertEqual(len(self.build["build_sha256"]), 64)
        self.assertEqual(self.build["artifact_count"], 2)
        self.assertIs(self.build["compiled"], False,
                      "the record binds identity; it does not claim a compilation happened")

    def test_a_different_project_yields_a_different_build_identity(self):
        other = exchange.validate_project(project(major=2, project_id="PROJ-OTHER-1"))
        rebuilt = exchange.build_record(other, "native-core", COMMIT, {"cmake": "3.31.0",
                                                                       "cc": "gcc 14.2"})
        self.assertNotEqual(rebuilt["build_sha256"], self.build["build_sha256"])

    def test_build_identity_changes_when_the_artifact_inventory_changes(self):
        grown = exchange.build_record(exchange.validate_project(project(major=2)), "native-core",
                                     COMMIT, {"cmake": "3.31.0", "cc": "gcc 14.2"},
                                     artifacts={"build/out.bin": "d" * 64})
        self.assertNotEqual(grown["artifact_identity"], self.build["artifact_identity"])

    def test_build_refuses_a_profile_the_project_was_not_authored_for(self):
        with self.assertRaises(exchange.ExchangeRefusal) as caught:
            exchange.build_record(self.validated, "host-guests", COMMIT, {"cmake": "3.31"})
        self.assertEqual(caught.exception.cause, "incompatible_configuration")

    def test_build_refuses_an_unbound_artifact_digest(self):
        for artifacts in ({"x": "not-a-digest"}, {"x": "e" * 40}, {"/abs": "b" * 64},
                          {"a/../b": "b" * 64}):
            with self.assertRaises(exchange.ExchangeRefusal):
                exchange.build_record(self.validated, "native-core", COMMIT, {"cc": "gcc"},
                                     artifacts=artifacts)

    def test_result_record_cites_its_build_and_keeps_the_axes_separate(self):
        result = exchange.result_record(self.build, "COMPLETED", {"clock": {"last_ns": 5}})
        self.assertEqual(result["build_sha256"], self.build["build_sha256"])
        self.assertEqual(result["project_sha256"], self.build["project_sha256"])
        self.assertEqual(result["axis_terminal"], "COMPLETED")
        self.assertEqual(result["axis_display"], "STOPPED")
        self.assertEqual(result["axis_operation"], "accepted")
        self.assertIs(result["executed"], False)
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_every_terminal_result_projects_its_own_display_state(self):
        for outcome in operations.AXIS_TERMINAL:
            reason = None if outcome in ("COMPLETED", "NOT_STARTED") else "observed"
            result = exchange.result_record(self.build, outcome, failure_reason=reason)
            self.assertEqual(result["axis_display"], operations.project_display(outcome), outcome)
            self.assertNotEqual(result["axis_display"], "RUNNING")

    def test_a_cancelled_result_is_not_reported_as_a_failure_or_a_success(self):
        cancelled = exchange.result_record(self.build, "CANCELLED", failure_reason="operator cancel")
        self.assertEqual(cancelled["axis_terminal"], "CANCELLED")
        self.assertEqual(cancelled["axis_display"], "STOPPED")
        self.assertNotEqual(cancelled["axis_terminal"], "FAILED")
        self.assertNotEqual(cancelled["axis_terminal"], "COMPLETED")

    def test_a_completed_result_may_not_carry_a_failure_reason(self):
        with self.assertRaises(exchange.ExchangeRefusal):
            exchange.result_record(self.build, "COMPLETED", failure_reason="oops")
        with self.assertRaises(exchange.ExchangeRefusal):
            exchange.result_record(self.build, "FAILED")

    def test_result_refuses_a_health_word_as_a_terminal_outcome(self):
        """`unavailable` is a provider health value, not a run result. Accepting it would be the
        exact collapse the mandate forbids."""
        for not_an_outcome in ("unavailable", "available", "degraded", "unknown", "SUCCESS", "ok"):
            with self.assertRaises(exchange.ExchangeRefusal) as caught:
                exchange.result_record(self.build, not_an_outcome, failure_reason="x")
            self.assertEqual(caught.exception.cause, "malformed")
            self.assertNotIn(not_an_outcome, operations.AXIS_TERMINAL)

    def test_result_refuses_a_build_that_is_not_a_record(self):
        for bad in ({}, {"build_sha256": "x"}, None, "build"):
            with self.assertRaises(exchange.ExchangeRefusal):
                exchange.result_record(bad, "COMPLETED")

    def test_artifact_descriptor_carries_source_metadata(self):
        made = exchange.artifact_descriptor("build/out.bin", "b" * 64, self.build,
                                           source="native-core-scenario build output")
        self.assertEqual(made["build_sha256"], self.build["build_sha256"])
        self.assertEqual(made["source_commit"], COMMIT)
        self.assertEqual(made["source_kind"], "retained-virtual-lab-evidence")
        self.assertEqual(made["units"], "bytes")
        self.assertIs(made["deployed"], False)
        self.assertIs(made["production_update"], False)
        self.assertEqual(len(made["descriptor_id"]), 64)
        again = exchange.artifact_descriptor("build/out.bin", "b" * 64, self.build,
                                            source="native-core-scenario build output")
        self.assertEqual(again["descriptor_id"], made["descriptor_id"],
                         "descriptor identity is not deterministic")
        self.assertNotEqual(exchange.artifact_descriptor("build/other.bin", "b" * 64, self.build,
                                                        source="x")["descriptor_id"],
                            made["descriptor_id"])

    def test_artifact_descriptor_refuses_a_foreign_unit(self):
        with self.assertRaises(exchange.ExchangeRefusal) as caught:
            exchange.artifact_descriptor("build/out.bin", "b" * 64, self.build, source="x",
                                        units="furlongs")
        self.assertEqual(caught.exception.cause, "incompatible_configuration")

    def test_artifact_descriptor_requires_a_build_citation(self):
        with self.assertRaises(exchange.ExchangeRefusal):
            exchange.artifact_descriptor("build/out.bin", "b" * 64, {"no": "identity"}, source="x")


class ExchangeClaimTests(unittest.TestCase):
    """`implemented_here`, the project-record shortcut and the citation fields state what they hold."""

    def setUp(self):
        self.record = exchange.validate_project(project())
        self.build = exchange.build_record(project(), "native-core", COMMIT, {"gcc": "13.2"},
                                          artifacts={"build/out.bin": "c" * 64})

    def test_resolve_names_only_the_types_with_a_validator(self):
        # Four of the six registry types are declared for the exchange and have no reader here.
        # `implemented_here` used to be `record_type in tuple(sorted(REGISTRY))`, i.e. true for all
        # six, which is the constant the key exists to avoid.
        for record_type in ("build-record", "result-record", "artifact-descriptor", "change-impact"):
            decision = exchange.resolve(record_type, "1.0.0")
            self.assertTrue(decision["admitted"], decision)
            self.assertFalse(decision["implemented_here"], record_type)
        for record_type in ("project", "configuration"):
            self.assertTrue(exchange.resolve(record_type, "2.0.0")["implemented_here"], record_type)
        self.assertEqual(sorted(exchange.IMPLEMENTED_TYPES), sorted(exchange.VALIDATORS))

    def test_the_claim_and_the_dispatch_cannot_drift(self):
        for record_type in exchange.VALIDATORS:
            document = project() if record_type == "project" else configuration()
            with self.subTest(record_type=record_type):
                exchange._validate_at(record_type, document)
        with self.assertRaises(exchange.ExchangeRefusal):
            exchange._validate_at("build-record", {})

    def test_a_digest_shaped_key_does_not_bypass_project_validation(self):
        forged = {"document_sha256": "b" * 64, "project_id": "PROJ-FORGED-1",
                  "provider_profile": "no-such-profile", "provenance_class": "observed-deployed"}
        with self.assertRaises(exchange.ExchangeRefusal):
            exchange.build_record(forged, "no-such-profile", COMMIT, {"gcc": "13.2"})
        # A record `validate_project` really emitted still takes the shortcut it names.
        built = exchange.build_record(self.record, "native-core", COMMIT, {"gcc": "13.2"})
        self.assertEqual(built["project_sha256"], self.record["document_sha256"])

    def test_a_citation_may_not_drop_the_artifact_identity(self):
        unbound = {key: value for key, value in self.build.items() if key != "artifact_identity"}
        for caller in (lambda build: exchange.result_record(build, "COMPLETED"),
                       lambda build: exchange.artifact_descriptor("build/out.bin", "c" * 64, build,
                                                                  source="build host")):
            with self.assertRaises(exchange.ExchangeRefusal):
                caller(unbound)
        self.assertEqual(exchange.result_record(self.build, "COMPLETED")["artifact_identity"],
                         self.build["artifact_identity"])

    def test_a_health_axis_outside_the_vocabulary_is_refused_not_defaulted(self):
        with self.assertRaises(exchange.ExchangeRefusal):
            exchange.result_record({**self.build, "axis_health": "green"}, "COMPLETED")
        # Stating none is the ordinary case, and it is reported as the vocabulary's not-stated
        # value rather than being invented as a reading.
        self.assertEqual(exchange.result_record(self.build, "COMPLETED")["axis_health"], "unknown")
        self.assertEqual(exchange.result_record({**self.build, "axis_health": "degraded"},
                                                "COMPLETED")["axis_health"], "degraded")


class ProvenanceClassTests(unittest.TestCase):
    def test_the_three_classes_are_declared_and_differ(self):
        self.assertEqual(len(exchange.PROVENANCE_CLASSES), 3)
        self.assertEqual(sorted(exchange.PROVENANCE_CLASSES),
                         ["authored", "observed-deployed", "synthetic-lifecycle-example"])
        self.assertEqual(sorted(exchange.PROVENANCE_CLASS_MEANING),
                         sorted(exchange.PROVENANCE_CLASSES))
        self.assertEqual(len(set(exchange.PROVENANCE_CLASS_MEANING.values())), 3)

    def test_a_batch_mixing_classes_is_refused(self):
        authored = exchange.validate_project(project(major=2))
        synthetic = exchange.validate_project(project(major=2, provenance_class=
                                                      "synthetic-lifecycle-example",
                                                      project_id="PROJ-DEMO-02"))
        observed = exchange.validate_project(project(major=2, provenance_class="observed-deployed",
                                                    project_id="PROJ-DEMO-03"))
        with self.assertRaises(exchange.ExchangeRefusal) as caught:
            exchange.assert_single_class([authored, synthetic])
        self.assertEqual(caught.exception.cause, "incompatible_configuration")
        self.assertEqual(len(caught.exception.details["classes"]), 2)
        with self.assertRaises(exchange.ExchangeRefusal):
            exchange.assert_single_class([authored, observed])
        # and the pure batches are admitted, proving the refusal came from the mixture
        self.assertEqual(exchange.assert_single_class([authored])["provenance_class"], "authored")
        self.assertEqual(exchange.assert_single_class([synthetic])["provenance_class"],
                         "synthetic-lifecycle-example")

    def test_an_unlabelled_batch_entry_is_refused(self):
        for bad in ([{}], [project(major=2)], []):
            with self.assertRaises(exchange.ExchangeRefusal):
                exchange.assert_single_class(bad)
        with self.assertRaises(exchange.ExchangeRefusal):
            exchange.assert_single_class("authored")

    def test_every_emitted_record_carries_its_class(self):
        validated = exchange.validate_project(project(major=2,
                                                      provenance_class="synthetic-lifecycle-example"))
        build = exchange.build_record(validated, "native-core", COMMIT, {"cc": "gcc 14.2"})
        result = exchange.result_record(build, "COMPLETED")
        descriptor = exchange.artifact_descriptor("build/x", "b" * 64, build, source="x")
        for record in (validated, build, result, descriptor):
            self.assertEqual(record["provenance_class"], "synthetic-lifecycle-example")
            self.assertIs(record["deployed"], False)
            self.assertIs(record["production_update"], False)


class DescriptorTests(unittest.TestCase):
    def test_exchange_descriptor_lists_only_real_capacities(self):
        document = exchange.exchange_descriptor()
        self.assertEqual(document["profile"], exchange.MODULE_IDENTITY)
        self.assertEqual(sorted(document["record_types"]), sorted(exchange.REGISTRY))
        self.assertEqual(document["implemented_types"], list(exchange.IMPLEMENTED_TYPES))
        self.assertEqual(sorted(document["refusal_causes"]), sorted(exchange.REFUSAL_CAUSES))
        self.assertEqual(len(exchange.exchange_descriptor()["provenance_classes"]), 3)
        self.assertEqual(len(document["migrations"]), len(exchange.MIGRATIONS))
        for migration in document["migrations"]:
            self.assertTrue(migration["reversible"])
        self.assertEqual(document["deployment_posture"]["physical_actuation"], "NOT_IN_SCOPE")
        self.assertEqual(document["acceptance"], "NOT RUN")

    def test_descriptor_unit_vocabulary_is_a_superset_of_the_clock_scales(self):
        units = set(exchange.exchange_descriptor()["allowed_units"])
        self.assertTrue({"ns", "us", "ms", "s"} <= units)
        self.assertTrue({"m/s", "rad", "bytes"} <= units)
        self.assertNotIn("", units)
        self.assertNotIn(None, units)

    def test_refusal_causes_are_disjoint_from_terminal_outcomes(self):
        """A refusal cause is a reason for not running; it is never one of the results a run can have."""
        self.assertFalse(set(exchange.REFUSAL_CAUSES) & set(operations.AXIS_TERMINAL))
        self.assertFalse(set(exchange.REFUSAL_CAUSES) & set(operations.AXIS_HEALTH))

    def test_exchange_refusal_is_a_value_error_so_callers_keep_one_except_path(self):
        self.assertTrue(issubclass(exchange.ExchangeRefusal, ValueError))
        with self.assertRaises(ValueError):
            exchange.validate_project("nope")

    def test_document_digest_is_canonical(self):
        first = {"b": 1, "a": 2}
        second = {"a": 2, "b": 1}
        self.assertEqual(exchange.document_sha256(first), exchange.document_sha256(second))
        self.assertNotEqual(exchange.document_sha256(first), exchange.document_sha256({"a": 3}))
        self.assertEqual(len(exchange.document_sha256(first)), 64)

    def test_oversized_document_is_refused(self):
        document = project(major=2)
        document["name"] = "x" * (exchange.MAX_DOCUMENT_BYTES // 2)
        with self.assertRaises(exchange.ExchangeRefusal):
            exchange.validate_project(document)




class ReqifImportTests(unittest.TestCase):
    def test_string_object_inventory(self):
        raw = b'''<REQ-IF xmlns="http://www.omg.org/spec/ReqIF/20110401/reqif.xsd">
        <CORE-CONTENT><REQ-IF-CONTENT>
        <DATATYPES><DATATYPE-DEFINITION-STRING IDENTIFIER="D" MAX-LENGTH="20"/></DATATYPES>
        <SPEC-TYPES><SPEC-OBJECT-TYPE IDENTIFIER="T"><SPEC-ATTRIBUTES>
        <ATTRIBUTE-DEFINITION-STRING IDENTIFIER="A"><TYPE><DATATYPE-DEFINITION-STRING-REF>D</DATATYPE-DEFINITION-STRING-REF></TYPE></ATTRIBUTE-DEFINITION-STRING>
        </SPEC-ATTRIBUTES></SPEC-OBJECT-TYPE></SPEC-TYPES>
        <SPEC-OBJECTS><SPEC-OBJECT IDENTIFIER="R1" LONG-NAME="Bench">
        <VALUES><ATTRIBUTE-VALUE-STRING THE-VALUE="Read only"><DEFINITION><ATTRIBUTE-DEFINITION-STRING-REF>A</ATTRIBUTE-DEFINITION-STRING-REF></DEFINITION></ATTRIBUTE-VALUE-STRING></VALUES>
        <TYPE><SPEC-OBJECT-TYPE-REF>T</SPEC-OBJECT-TYPE-REF></TYPE></SPEC-OBJECT>
        </SPEC-OBJECTS></REQ-IF-CONTENT></CORE-CONTENT></REQ-IF>'''
        def parse(data):
            return exchange.import_reqif_strings(data, expected_sha256=hashlib.sha256(data).hexdigest())
        report = parse(raw)
        self.assertEqual(report['objects'], [{'id':'R1', 'type':'T', 'long_name':'Bench', 'attributes': {'A':'Read only'}}])
        self.assertEqual(report['approval'], 'NOT IMPORTED')
        for invalid in (raw.replace(b'>D<', b'>Z<'), raw.replace(b'MAX-LENGTH="20"', b'MAX-LENGTH="2"'),
                        raw.replace(b'IDENTIFIER="R1"', b'IDENTIFIER="T"'),
                        b'<!DOCTYPE REQ-IF>' + raw):
            with self.assertRaises(ValueError):
                parse(invalid)


if __name__ == "__main__":
    unittest.main()
