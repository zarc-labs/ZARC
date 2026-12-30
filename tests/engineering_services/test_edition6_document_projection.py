# SPDX-License-Identifier: Apache-2.0
"""Tests for the Edition 6 to OpenAPI and AsyncAPI document projection.

Every tuple used here is read from the pinned Edition 6 corpus and the committed interoperability ledger at
test time, never restated from memory. The tests cover three separate things: that the emitted documents
carry the structural members the module claims, that the validator can reject a hand-corrupted document
rather than only accept a good one, and that the projection refuses the classes of bad input it says it
refuses.

No OpenAPI or AsyncAPI validator binary ran in any of these tests, and no specification suite executed.
They exercise ZARC's own structural checks against ZARC's own output, which is precisely why the tier stays
at METADATA_PROJECTION rather than rising toward interoperability.
"""
from __future__ import annotations

import ast
import copy
import json
import pathlib
import sys
from unittest import mock
import unittest

from engineering.integration.oaif import edition6_document_projection as projection
from engineering.integration.oaif import edition6_document_schema as schema_module
from engineering.integration.oaif import edition6_interop_ledger as ledger
from engineering.integration.oaif.edition6_document_projection import (
    ASYNCAPI_ACTIONS, ASYNCAPI_TARGET, ASYNCAPI_VERSION, EXTENSION_PREFIX, INTEGER_BOUNDS,
    OPENAPI_TARGET, OPENAPI_VERSION, QUALITY_TOKEN, SCOPE_TOKEN, ProjectionRefusal, admission_state,
    asyncapi_document, canonical_type, channel_key, decode_document, document_binding, encode_json,
    extension_members, extract_tuple, is_pointer_resolvable, json_schema_for, openapi_document,
    pointer_node, project_document, provenance_block, resolve_tuple, round_trip, source_revision,
    tuples_from_asyncapi, tuples_from_openapi, validate_asyncapi, validate_openapi, yaml_support,
)

OPENAPI_ROW = ("OpenAPI", "3.1.0", "/vehicle/speed")
ASYNCAPI_ROW = ("AsyncAPI", "3.0.0", "vehicle/speed")


def register_admission(key):
    """(strongest ledger row for a tuple, does the register admit it), read from the committed register.

    Added 2026-12-30 (interoperability wave E integration). The reconciliation tests below pinned "the
    ledger refuses these two tuples today" as constants; interoperability wave D earned
    `E6I-S-OPENAPI-FWD` and `E6I-S-ASYNCAPI-FWD`, so the constants were the reason the consolidated
    engineering-services leg went red on `pre-main`, not a lost binding. Deriving the answer keeps both
    directions honest -- a promotion and a silent demotion both surface -- and names the winning row,
    which the constant could not speak about.
    """
    rows = [row for row in ledger.load_ledger()["rows"]
            if (row["target"], row["edition"], row["selector"]) == key]
    if not rows:
        return None, False
    best = max(rows, key=lambda row: ledger.tier_rank(row["evidence_tier"]))
    return best, ledger.tier_rank(best["evidence_tier"]) >= ledger.tier_rank("METADATA_PROJECTION")


def corpus_tuple(target: str) -> tuple[str, str, str]:
    """The exact (target, edition, selector) the pinned catalogue declares for a document target.

    The constants above are only a spelling of what the corpus says. A test that drifted from the corpus
    fails here instead of quietly keying on the wrong Edition 6 row.
    """
    found = sorted((key[1], key[2]) for key in ledger.catalogue_rows() if key[0] == target)
    if len(found) != 1:
        raise AssertionError(f"{target}: expected exactly one catalogue row, found {found}")
    return target, found[0][0], found[0][1]


def row_document(target: str) -> dict:
    """A resolved Edition 6 tuple for a document target, read from the corpus at call time."""
    return resolve_tuple(*corpus_tuple(target))


def mutated_row(target: str, **changes) -> dict:
    """The catalogue with one Edition 6 row's fields replaced, for refusal-path tests.

    Nothing on disk is edited: the corpus bytes stay exactly as digest-pinned and only the copy
    `ledger.catalogue_rows` hands back inside one `mock.patch` block is changed. Each test says which
    corruption it stands in for.
    """
    rows = {key: dict(row) for key, row in ledger.catalogue_rows().items()}
    rows[corpus_tuple(target)].update(changes)
    return rows


def build_openapi(**changes) -> dict:
    """The OpenAPI document for the real row, optionally rebuilt through mutated corpus rows."""
    with mock.patch.object(ledger, "catalogue_rows",
                           return_value=mutated_row(OPENAPI_TARGET, **changes)):
        return project_document(*OPENAPI_ROW)


def build_asyncapi(**changes) -> dict:
    """The AsyncAPI document for the real row, optionally rebuilt through mutated corpus rows."""
    with mock.patch.object(ledger, "catalogue_rows",
                           return_value=mutated_row(ASYNCAPI_TARGET, **changes)):
        return project_document(*ASYNCAPI_ROW)


class ProjectionKeyingTests(unittest.TestCase):
    def test_module_is_importable_and_keys_on_the_pinned_rows(self):
        self.assertEqual(corpus_tuple(OPENAPI_TARGET), OPENAPI_ROW)
        self.assertEqual(corpus_tuple(ASYNCAPI_TARGET), ASYNCAPI_ROW)
        self.assertIs(projection.ledger, ledger)
        self.assertIs(schema_module.ledger, ledger)

    def test_ledger_row_id_and_source_revision_come_from_the_register(self):
        openapi = row_document(OPENAPI_TARGET)
        asyncapi = row_document(ASYNCAPI_TARGET)
        self.assertEqual(openapi["ledger_row_id"], "E6I-27-OPEN-API")
        self.assertEqual(asyncapi["ledger_row_id"], "E6I-13-ASYNC-API")
        for tuple_row in (openapi, asyncapi):
            revision = tuple_row["source_revision"]
            self.assertEqual(revision["git_blob"], "e831faeaffb363f45c253f8ebc92268560c4136a")
            self.assertEqual(revision["document"],
                             "src/engineering/integration/oaif/contract/edition6/mappings.json")
            self.assertEqual(len(revision["sha256"]), 64)
            self.assertEqual(revision["ledger_schema"], "zarc.oaif6-interop-capability-ledger/1")

    def test_source_revision_refuses_an_unnamed_authority_document(self):
        record = {"authority": {}, "schema": "x", "recorded": "y", "provenance": "z"}
        with self.assertRaises(ProjectionRefusal) as caught:
            source_revision(record, "edition6/nothere.json")
        self.assertEqual(caught.exception.reason, "AUTHORITY_SOURCE_UNKNOWN")

    def test_source_revision_names_the_scoped_bundle_for_scoped_rows(self):
        record = {"authority": {"scoped_instance_document": "x.json", "scoped_instance_git_blob": "ab"},
                  "schema": "s", "recorded": "r", "provenance": "p"}
        revision = source_revision(record, ledger.PROJECTED_BUNDLES[0])
        self.assertEqual(revision["document"], "x.json")
        self.assertIsNone(revision["sha256"], "the register records no digest for the scoped bundle")

    def test_schema_target_vocabulary_is_what_decides_a_target(self):
        vocabulary = set(ledger.schema_target_vocabulary())
        self.assertIn(OPENAPI_TARGET, vocabulary)
        self.assertIn(ASYNCAPI_TARGET, vocabulary)
        self.assertNotIn("CoAP", vocabulary)
        with self.assertRaises(ProjectionRefusal) as caught:
            resolve_tuple("CoAP", "1.0", "/x")
        self.assertEqual(caught.exception.reason, "TARGET_NOT_DECLARED")

    def test_declared_target_without_a_document_projector_refuses_by_name(self):
        self.assertIn("gRPC", set(ledger.schema_target_vocabulary()))
        with self.assertRaises(ProjectionRefusal) as caught:
            resolve_tuple("gRPC", "1", "anything")
        self.assertEqual(caught.exception.reason, "TARGET_FORMAT_UNSUPPORTED")

    def test_selector_field_disagreeing_with_the_row_refuses(self):
        # The tuple projected and the authority row reached must be the same tuple, or the document
        # describes a row it was not keyed from.
        for build in (build_openapi, build_asyncapi):
            with self.subTest(build=build.__name__):
                with self.assertRaises(ProjectionRefusal) as caught:
                    build(selector="?")
                self.assertEqual(caught.exception.reason, "SELECTOR_NOT_IN_ROW")


class TypeVocabularyTests(unittest.TestCase):
    def test_emitted_primitive_is_one_resolve_named_type_accepts(self):
        for tuple_row in (row_document(OPENAPI_TARGET), row_document(ASYNCAPI_TARGET)):
            resolved = ledger.resolve_named_type({}, tuple_row["primitive"], where="test")
            self.assertEqual(resolved["primitive"], tuple_row["primitive"])

    def test_uint16_schema_is_the_integer_subset_with_bounds(self):
        schema = json_schema_for(row_document(ASYNCAPI_TARGET))
        low, high = INTEGER_BOUNDS["uint16"]
        self.assertEqual((schema["type"], schema["minimum"], schema["maximum"]), ("integer", low, high))
        self.assertEqual(schema[EXTENSION_PREFIX + "unit"], "1")
        self.assertEqual(schema[EXTENSION_PREFIX + "datatype"], "uint16")
        self.assertEqual(schema["description"], "oaif6:unit=1;meaning=sample;datatype=uint16;"
                                                "member=event;direction=out;edition=3.0.0")

    def test_canonical_type_covers_every_pinned_primitive_it_claims(self):
        vocabulary = ledger.schema_primitive_type_names()
        self.assertTrue(set(INTEGER_BOUNDS) <= vocabulary)
        covered = (set(INTEGER_BOUNDS) | set(projection.NUMBER_FORMATS)
                   | set(schema_module.COVERED_OTHER_TYPES))
        self.assertTrue(covered <= vocabulary)
        self.assertEqual(sorted(covered | set(projection.INEXPRESSIBLE_TYPES)), sorted(vocabulary))

    def test_inexpressible_primitive_refuses_instead_of_guessing(self):
        with self.assertRaises(ProjectionRefusal) as caught:
            canonical_type(ASYNCAPI_TARGET, "duration", where="test")
        self.assertEqual(caught.exception.reason, "TYPE_NOT_EXPRESSIONABLE")
        self.assertIn("no standard duration format", str(caught.exception))
        with self.assertRaises(ProjectionRefusal) as caught:
            canonical_type(ASYNCAPI_TARGET, "void", where="test")
        self.assertEqual(caught.exception.reason, "TYPE_NOT_EXPRESSIONABLE")

    def test_sanctioned_float_spelling_only_exists_for_vss_and_kuksa(self):
        self.assertEqual(canonical_type("VSS", "float"), ("float32", "float"))
        self.assertEqual(canonical_type("KUKSA", "float"), ("float32", "float"))
        self.assertEqual(projection.SANCTIONED_TYPE_SPELLINGS, schema_module.SANCTIONED_TYPE_SPELLINGS)
        with self.assertRaises(ledger.InteropRefusal) as caught:
            canonical_type(OPENAPI_TARGET, "float")
        # The vocabulary is the schema's, so the ledger's own refusal type surfaces unchanged instead of
        # being relabelled as this module's invention.
        self.assertEqual(caught.exception.reason, "TYPE_UNSUPPORTED")

    def test_unknown_primitive_and_contract_type_refuse_distinctly(self):
        with self.assertRaises(ledger.InteropRefusal) as caught:
            canonical_type(OPENAPI_TARGET, "quantity")
        self.assertEqual(caught.exception.reason, "TYPE_UNSUPPORTED")
        with self.assertRaises(ProjectionRefusal) as caught:
            canonical_type(OPENAPI_TARGET, "@DiagnosticReply")
        self.assertEqual(caught.exception.reason, "TYPE_NOT_PROJECTABLE")
        with self.assertRaises(ProjectionRefusal) as caught:
            canonical_type(OPENAPI_TARGET, "")
        self.assertEqual(caught.exception.reason, "DATATYPE_INVALID")

    def test_schema_names_and_operation_ids_are_deterministic(self):
        tuple_row = row_document(ASYNCAPI_TARGET)
        self.assertEqual(projection.schema_name(tuple_row), "Oaif6EventVehicleSpeed")
        self.assertEqual(projection.operation_id(tuple_row, "send"), "sendEventVehicleSpeed")
        self.assertEqual(channel_key("vehicle/speed"), "vehicle-speed")
        self.assertEqual(channel_key("/Vehicle/Speed"), "vehicle-speed")


class OpenApiDocumentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tuple_row = row_document(OPENAPI_TARGET)
        cls.document = openapi_document([cls.tuple_row])

    def test_root_members_and_version(self):
        self.assertEqual(sorted(set(self.document))[:4], ["components", "info", "openapi", "paths"])
        self.assertEqual(self.document["openapi"], OPENAPI_VERSION)
        self.assertEqual(self.document["info"]["version"], OPENAPI_VERSION)
        self.assertTrue(self.document["info"]["title"])

    def test_path_operation_and_response_body(self):
        item = self.document["paths"]["/vehicle/speed"]
        self.assertEqual(sorted(item), ["post"])
        operation = item["post"]
        self.assertEqual(operation["operationId"], "postOperationVehicleSpeed")
        # E6I-27's member is an invoke, and an invoke projects to a POST, not to a GET.
        response = operation["responses"]["200"]
        schema = response["content"]["application/json"]["schema"]
        self.assertTrue(is_pointer_resolvable(self.document, schema["$ref"]))
        self.assertEqual(pointer_node(self.document, schema["$ref"])["type"], "integer")

    def test_components_schemas_declare_the_tuple(self):
        names = sorted(self.document["components"]["schemas"])
        self.assertEqual(names, [projection.schema_name(self.tuple_row)])
        schema = self.document["components"]["schemas"][names[0]]
        self.assertEqual(schema[EXTENSION_PREFIX + "meaning"], "sample")
        self.assertEqual(schema[EXTENSION_PREFIX + "quality"], QUALITY_TOKEN)
        self.assertEqual(schema[EXTENSION_PREFIX + "ledger-row"], "E6I-27-OPEN-API")

    def test_zarc_owned_extensions_name_the_source_revision(self):
        operation = self.document["paths"]["/vehicle/speed"]["post"]
        self.assertEqual(operation[EXTENSION_PREFIX + "scope"], SCOPE_TOKEN)
        self.assertEqual(operation[EXTENSION_PREFIX + "ledger-row"], "E6I-27-OPEN-API")
        revision = operation[EXTENSION_PREFIX + "source-revision"]
        self.assertTrue(revision["git_blob"] and revision["document"])
        provenance = self.document["info"]["x-oaif-provenance"]
        self.assertEqual(provenance["ledger_rows"], ["E6I-27-OPEN-API"])
        self.assertEqual(provenance["native_protocol_support"], "NOT_CONFERRED")
        self.assertEqual(provenance["validator_executed"], "NONE_ZARC_STRUCTURAL_CHECKS_ONLY")

    def test_document_is_json_only_and_deterministic(self):
        first = encode_json(self.document)
        self.assertEqual(first, encode_json(openapi_document([row_document(OPENAPI_TARGET)])))
        self.assertEqual(json.loads(first.decode("utf-8"))["openapi"], OPENAPI_VERSION)
        self.assertNotIn("\n", first.decode("utf-8"))
        self.assertEqual(len(first), len(encode_json(self.document)))

    def test_clean_document_reports_no_findings(self):
        self.assertEqual(validate_openapi(self.document), [])

    def test_stream_member_has_no_synchronous_rest_spelling(self):
        tuple_row = dict(row_document(OPENAPI_TARGET), kind="stream")
        with self.assertRaises(ProjectionRefusal) as caught:
            openapi_document([tuple_row])
        self.assertEqual(caught.exception.reason, "MEMBER_KIND_UNMAPPED")

    def test_two_tuples_project_into_two_paths(self):
        second = dict(self.tuple_row, selector="/vehicle/other", member="event",
                      **{EXTENSION_PREFIX: None})
        second.pop(EXTENSION_PREFIX, None)
        document = openapi_document([self.tuple_row, second])
        self.assertEqual(sorted(document["paths"]), ["/vehicle/other", "/vehicle/speed"])
        self.assertEqual(validate_openapi(document), [])
        self.assertEqual(len(tuples_from_openapi(document)), 2)


class AsyncApiDocumentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tuple_row = row_document(ASYNCAPI_TARGET)
        cls.document = asyncapi_document([cls.tuple_row])

    def test_root_members_and_version(self):
        self.assertEqual(sorted(set(self.document)),
                         ["asyncapi", "channels", "components", "defaultContentType", "info",
                          "operations", "x-oaif-acceptance", "x-oaif-delivery", "x-oaif-format",
                          "x-oaif-scope"])
        self.assertEqual(self.document["asyncapi"], ASYNCAPI_VERSION)
        self.assertEqual(self.document["defaultContentType"], "application/json")

    def test_channel_key_is_the_slug_of_the_selector_address(self):
        self.assertEqual(sorted(self.document["channels"]), ["vehicle-speed"])
        channel = self.document["channels"]["vehicle-speed"]
        self.assertEqual(channel["address"], "vehicle/speed")
        self.assertEqual(sorted(channel["messages"]), ["vehicle-speedMessage"])

    def test_operation_action_matches_the_row_direction(self):
        operation = self.document["operations"]["sendEvent"]
        self.assertEqual(operation["action"], "send")
        self.assertEqual(ASYNCAPI_ACTIONS["out"], "send")
        self.assertEqual(operation[EXTENSION_PREFIX + "direction"], "out")
        self.assertEqual(operation["channel"], {"$ref": "#/channels/vehicle-speed"})
        self.assertEqual(operation["messages"], [{"$ref": "#/channels/vehicle-speed/messages/"
                                                                "vehicle-speedMessage"}])

    def test_message_payload_is_bound_to_the_tuple_schema(self):
        message = self.document["channels"]["vehicle-speed"]["messages"]["vehicle-speedMessage"]
        payload = pointer_node(self.document, message["payload"]["$ref"])
        self.assertIsInstance(payload, dict)
        self.assertEqual(payload["type"], "integer")
        self.assertEqual(payload[EXTENSION_PREFIX + "unit"], "1")
        self.assertEqual(payload[EXTENSION_PREFIX + "datatype"], "uint16")

    def test_clean_document_reports_no_findings(self):
        self.assertEqual(validate_asyncapi(self.document), [])

    def test_receive_action_is_the_inverse_leg_the_emitter_will_bind(self):
        # The inverse *admission* refusal lives in resolve_tuple; the emitter is a pure function of the
        # tuple it is handed, so a direction given to it is bound to the action the edition spells.
        tuple_row = dict(row_document(ASYNCAPI_TARGET), direction="in")
        document = asyncapi_document([tuple_row])
        self.assertEqual(document["operations"]["receiveEvent"]["action"], "receive")
        self.assertEqual(document["operations"]["receiveEvent"][EXTENSION_PREFIX + "direction"], "in")
        self.assertEqual(validate_asyncapi(document), [])


class RoundTripTests(unittest.TestCase):
    def test_openapi_round_trip_equals_the_source_tuple(self):
        report = round_trip(*OPENAPI_ROW)
        self.assertTrue(report["tuple_matches"])
        self.assertEqual(report["findings"], [])
        source, extracted = report["source"], report["extracted"]
        for field in projection.MANDATORY_TUPLE_FIELDS:
            self.assertEqual(source[field], extracted[field], field)
        self.assertEqual(extracted["meaning"], source["meaning"])
        self.assertEqual(extracted["quality"], QUALITY_TOKEN)
        self.assertEqual(extracted["ledger_row"], "E6I-27-OPEN-API")
        self.assertEqual(extracted["target"], OPENAPI_TARGET)

    def test_asyncapi_round_trip_equals_the_source_tuple(self):
        report = round_trip(*ASYNCAPI_ROW)
        self.assertTrue(report["tuple_matches"])
        self.assertEqual(report["findings"], [])
        self.assertEqual(report["structural_findings"], 0)
        self.assertEqual(report["extracted"]["selector"], "vehicle/speed")
        self.assertEqual(report["extracted"]["member"], "event")
        self.assertEqual(report["extracted"]["unit"], "1")
        self.assertEqual(len(report["document_sha256"]), 64)
        self.assertGreater(report["document_bytes"], 200)

    def test_round_trip_report_disclaims_a_third_party_validator(self):
        report = round_trip(*ASYNCAPI_ROW)
        self.assertEqual(report["validator_executed"], "NONE_NO_THIRD_PARTY_VALIDATOR_RAN")
        self.assertEqual(report["tier"], "METADATA_PROJECTION")
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["scope"], SCOPE_TOKEN)

    def test_bytes_parse_back_to_the_same_tuples(self):
        cases = ((OPENAPI_TARGET, "/vehicle/speed", tuples_from_openapi),
                 (ASYNCAPI_TARGET, "vehicle/speed", tuples_from_asyncapi))
        for target, selector, builder in cases:
            with self.subTest(target=target):
                document = project_document(*corpus_tuple(target))
                parsed = decode_document(encode_json(document))
                self.assertEqual(parsed, document)
                extracted = builder(parsed)
                self.assertEqual(len(extracted), 1)
                self.assertEqual(extracted[0]["selector"], selector)

    def test_extension_members_carry_every_read_back_field(self):
        members = extension_members(row_document(ASYNCAPI_TARGET))
        for field in projection.MANDATORY_TUPLE_FIELDS + ("meaning", "quality", "ledger-row"):
            key = EXTENSION_PREFIX + field
            self.assertIn(key, members)
            self.assertTrue(members[key], key)

    def test_assert_preserved_rejects_a_silently_dropped_unit(self):
        source = row_document(ASYNCAPI_TARGET)
        extracted = dict(tuples_from_asyncapi(asyncapi_document([source]))[0], unit=None)
        with self.assertRaises(ProjectionRefusal) as caught:
            projection.assert_preserved(source, extracted, where="test")
        self.assertEqual(caught.exception.reason, "PRESERVATION_LOST")
        self.assertIn("unit", str(caught.exception))

    def test_assert_preserved_rejects_a_quality_promotion(self):
        source = row_document(ASYNCAPI_TARGET)
        extracted = dict(tuples_from_asyncapi(asyncapi_document([source]))[0], quality="valid")
        with self.assertRaises(ProjectionRefusal) as caught:
            projection.assert_preserved(source, extracted, where="test")
        self.assertIn(caught.exception.reason,
                      ("PRESERVATION_LOST", "QUALITY_PROMOTION_REFUSED"))

    def test_pointer_helpers_refuse_non_local_and_missing_targets(self):
        self.assertIs(pointer_node(self.openapi_sample(), "external.json#/x"), None)
        self.assertFalse(is_pointer_resolvable(self.openapi_sample(), "#/nope"))
        self.assertTrue(is_pointer_resolvable(self.openapi_sample(), "#/paths/~1vehicle~1speed"))

    def openapi_sample(self) -> dict:
        return project_document(*OPENAPI_ROW)


class ValidatorRejectionTests(unittest.TestCase):
    """The validator must refuse a corrupted document, not merely accept a clean one."""

    def setUp(self):
        self.openapi = project_document(*OPENAPI_ROW)
        self.asyncapi = project_document(*ASYNCAPI_ROW)

    def corrupt(self, document, mutate):
        broken = copy.deepcopy(document)
        mutate(broken)
        return broken

    def test_dangling_component_ref_is_found(self):
        def drop(document):
            document["components"]["schemas"] = {}
        for document, validate in ((self.openapi, validate_openapi),
                                   (self.asyncapi, validate_asyncapi)):
            findings = validate(self.corrupt(document, drop))
            self.assertTrue(any("components.schemas" in line for line in findings), findings)
            self.assertTrue(any("$ref" in line and ("dangles" in line or "resolves to no node" in line)
                                for line in findings), findings)

    def test_wrong_root_version_is_found(self):
        findings = validate_openapi(self.corrupt(self.openapi, lambda d: d.update(openapi="3.0.3")))
        self.assertTrue(any("root version" in line for line in findings), findings)
        findings = validate_asyncapi(self.corrupt(self.asyncapi, lambda d: d.update(asyncapi="2.6.0")))
        self.assertTrue(any("root version" in line for line in findings), findings)

    def test_empty_paths_and_channels_are_found(self):
        findings = validate_openapi(self.corrupt(self.openapi, lambda d: d.update(paths={})))
        self.assertTrue(any("paths is empty" in line for line in findings), findings)
        findings = validate_asyncapi(self.corrupt(self.asyncapi, lambda d: d.update(channels={})))
        self.assertTrue(any("channels is empty" in line for line in findings), findings)
        findings = validate_asyncapi(self.corrupt(self.asyncapi, lambda d: d.update(operations={})))
        self.assertTrue(any("operations is empty" in line for line in findings), findings)

    def test_duplicate_operation_id_is_found(self):
        def collide(document):
            document["paths"]["/vehicle/other"] = copy.deepcopy(document["paths"]["/vehicle/speed"])
        findings = validate_openapi(self.corrupt(self.openapi, collide))
        self.assertTrue(any("declared at" in line for line in findings), findings)

    def test_duplicate_channel_key_after_slug_is_found(self):
        def collide(document):
            document["channels"]["vehicle_speed"] = dict(document["channels"]["vehicle-speed"],
                                                         address="vehicle/speed")
            document["operations"]["sendEventOther"] = dict(
                document["operations"]["sendEvent"], channel={"$ref": "#/channels/vehicle_speed"})
        findings = validate_asyncapi(self.corrupt(self.asyncapi, collide))
        self.assertTrue(any("not the slug" in line for line in findings), findings)
        self.assertTrue(any("same selector" in line or "vehicle_speed" in line for line in findings),
                        findings)

    def test_unit_stripped_from_schema_is_found(self):
        def strip(document):
            for schema in document["components"]["schemas"].values():
                schema.pop(EXTENSION_PREFIX + "unit")
        for document, validate in ((self.openapi, validate_openapi),
                                   (self.asyncapi, validate_asyncapi)):
            findings = validate(self.corrupt(document, strip))
            self.assertTrue(any("mounts no recoverable" in line for line in findings), findings)

    def test_description_and_extension_disagreement_is_found(self):
        def skew(document):
            schema = next(iter(document["components"]["schemas"].values()))
            schema["description"] = schema["description"].replace("unit=1", "unit=m/s")
        for document, validate in ((self.openapi, validate_openapi),
                                   (self.asyncapi, validate_asyncapi)):
            findings = validate(self.corrupt(document, skew))
            self.assertTrue(any("description unit" in line for line in findings), findings)

    def test_scope_member_removal_is_found(self):
        def strip(document):
            document.pop("x-oaif-scope")
        for document, validate in ((self.openapi, validate_openapi),
                                   (self.asyncapi, validate_asyncapi)):
            findings = validate(self.corrupt(document, strip))
            self.assertTrue(any("x-oaif-scope" in line for line in findings), findings)

    def test_asyncapi_action_direction_contradiction_is_found(self):
        def flip(document):
            document["operations"]["sendEvent"]["action"] = "receive"
        findings = validate_asyncapi(self.corrupt(self.asyncapi, flip))
        self.assertTrue(any("contradicts the projected" in line for line in findings), findings)

    def test_quality_promotion_in_a_document_is_found(self):
        def promote(document):
            for schema in document["components"]["schemas"].values():
                schema[EXTENSION_PREFIX + "quality"] = "valid"
        findings = validate_openapi(self.corrupt(self.openapi, promote))
        self.assertTrue(any("promotes the projection" in line for line in findings), findings)

    def test_dangling_asyncapi_channel_binding_is_found(self):
        def unbind(document):
            document["operations"]["sendEvent"]["channel"] = {"$ref": "#/channels/gone"}
        findings = validate_asyncapi(self.corrupt(self.asyncapi, unbind))
        self.assertTrue(any("dangles" in line for line in findings), findings)

    def test_missing_provenance_is_found(self):
        def unattribute(document):
            document["info"].pop("x-oaif-provenance")
        for document, validate in ((self.openapi, validate_openapi),
                                   (self.asyncapi, validate_asyncapi)):
            findings = validate(self.corrupt(document, unattribute))
            self.assertTrue(any("x-oaif-provenance" in line for line in findings), findings)

    def test_source_revision_stripped_from_an_operation_is_found(self):
        def strip(document):
            for schema in document["components"]["schemas"].values():
                schema.pop(EXTENSION_PREFIX + "source-revision")
        findings = validate_openapi(self.corrupt(self.openapi, strip))
        self.assertTrue(any("names no source revision" in line for line in findings), findings)

    def test_response_body_without_a_schema_is_found(self):
        def strip(document):
            response = document["paths"]["/vehicle/speed"]["post"]["responses"]["200"]
            response["content"]["application/json"].pop("schema")
        findings = validate_openapi(self.corrupt(self.openapi, strip))
        self.assertTrue(any("has no schema" in line or "dangles" in line for line in findings), findings)

    def test_inverted_bounds_are_found(self):
        def flip(document):
            schema = next(iter(document["components"]["schemas"].values()))
            schema["minimum"], schema["maximum"] = 9, 1
        findings = validate_openapi(self.corrupt(self.openapi, flip))
        self.assertTrue(any("bounds are inverted" in line for line in findings), findings)

    def test_extract_tuple_refuses_a_half_corrupted_document(self):
        operation = self.openapi["paths"]["/vehicle/speed"]["post"]
        self.assertEqual(extract_tuple(operation, "/vehicle/speed", self.openapi)["unit"], "1")
        broken = copy.deepcopy(operation)
        broken[EXTENSION_PREFIX + "unit"] = "mm"
        with self.assertRaises(ProjectionRefusal) as caught:
            extract_tuple(broken, "/vehicle/speed", self.openapi)
        self.assertEqual(caught.exception.reason, "TUPLE_DISAGREEMENT")
        missing = copy.deepcopy(operation)
        missing.pop(EXTENSION_PREFIX + "member")
        with self.assertRaises(ProjectionRefusal) as caught:
            extract_tuple(missing, "/vehicle/speed", self.openapi)
        self.assertEqual(caught.exception.reason, "TUPLE_INCOMPLETE")
        promoted = copy.deepcopy(operation)
        promoted[EXTENSION_PREFIX + "quality"] = "valid"
        with self.assertRaises(ProjectionRefusal) as caught:
            extract_tuple(promoted, "/vehicle/speed", self.openapi)
        self.assertEqual(caught.exception.reason, "QUALITY_TOKEN_UNEXPECTED")

    def test_decode_document_refuses_bad_bytes(self):
        cases = {b"": "DOCUMENT_BYTES_INVALID", b"not json": "DOCUMENT_NOT_JSON",
                 b"[]": "DOCUMENT_NOT_OBJECT", b"null": "DOCUMENT_NOT_OBJECT",
                 b'{"a": 1, "a": 2}': "DUPLICATE_MEMBER", b"\xff\xfe": "DOCUMENT_NOT_UTF8"}
        for raw, reason in cases.items():
            with self.subTest(raw=raw):
                with self.assertRaises(ProjectionRefusal) as caught:
                    decode_document(raw)
                self.assertEqual(caught.exception.reason, reason)
        with self.assertRaises(ProjectionRefusal) as caught:
            decode_document({"openapi": "3.1.0"})
        self.assertEqual(caught.exception.reason, "DOCUMENT_BYTES_INVALID")

    def test_validators_refuse_a_non_object_document(self):
        self.assertEqual(validate_openapi([]), ["openapi: document is not an object"])
        self.assertEqual(validate_asyncapi("nope"), ["asyncapi: document is not an object"])

    def test_external_pointer_forms_are_found(self):
        document = self.corrupt(self.openapi, lambda d: d["paths"]["/vehicle/speed"]["post"]["responses"]
                                ["200"]["content"]["application/json"].update(
                                    {"schema": {"$ref": "other.yaml#/x"}}))
        findings = validate_openapi(document)
        self.assertTrue(any("external or bare" in line for line in findings), findings)

    def test_provenance_block_names_an_external_owner_and_makes_no_claim(self):
        block = provenance_block([row_document(ASYNCAPI_TARGET)])
        self.assertEqual(block["tier"], "METADATA_PROJECTION")
        self.assertEqual(block["target_behavior"], "NOT_CLAIMED")
        self.assertIn("AsyncAPI Initiative", block["external_owner"])
        self.assertEqual(block["acceptance"], "NOT RUN")


class RefusalTests(unittest.TestCase):
    def test_selector_illegal_for_the_format_refuses(self):
        # Stands in for MAP-13-selector and MAP-27-selector, which both set the selector to "?".
        for target, edition in ((OPENAPI_TARGET, "3.1.0"), (ASYNCAPI_TARGET, "3.0.0")):
            with self.subTest(target=target):
                with self.assertRaises(ProjectionRefusal) as caught:
                    resolve_tuple(target, edition, "?")
                self.assertEqual(caught.exception.reason, "SELECTOR")

    def test_rooted_and_unrooted_selectors_are_not_interchangeable(self):
        with self.assertRaises(ProjectionRefusal) as caught:
            resolve_tuple(OPENAPI_TARGET, "3.1.0", "vehicle/speed")
        self.assertEqual(caught.exception.reason, "SELECTOR")
        with self.assertRaises(ProjectionRefusal) as caught:
            resolve_tuple(ASYNCAPI_TARGET, "3.0.0", "/vehicle/speed")
        self.assertEqual(caught.exception.reason, "SELECTOR")

    def test_selector_segment_grammar_refuses(self):
        cases = ((OPENAPI_TARGET, "/vehicle//speed"), (OPENAPI_TARGET, "/vehicle/{bad name}"),
                 (ASYNCAPI_TARGET, "vehicle/{9bad}"), (ASYNCAPI_TARGET, " vehicle/speed"),
                 (OPENAPI_TARGET, ""), (ASYNCAPI_TARGET, None))
        for target, selector in cases:
            with self.subTest(selector=selector):
                with self.assertRaises(ProjectionRefusal) as caught:
                    resolve_tuple(target, "3.1.0" if target == OPENAPI_TARGET else "3.0.0", selector)
                self.assertEqual(caught.exception.reason, "SELECTOR")

    def test_edition_disagreement_refuses_as_edition_not_as_absent_row(self):
        # Stands in for MAP-27-edition and MAP-13-edition, which both set edition to "unsupported".
        with self.assertRaises(ProjectionRefusal) as caught:
            resolve_tuple(OPENAPI_TARGET, "unsupported", "/vehicle/speed")
        self.assertEqual(caught.exception.reason, "EDITION")
        self.assertIn("3.1.0", str(caught.exception))

    def test_empty_loss_marker_refuses(self):
        # Stands in for MAP-27-loss and MAP-13-loss, which both set the loss list to empty.
        for build in (build_openapi, build_asyncapi):
            with self.subTest(build=build.__name__):
                with self.assertRaises(ProjectionRefusal) as caught:
                    build(loss=[])
                self.assertEqual(caught.exception.reason, "MISSING_LOSS")

    def test_mandatory_overlapping_loss_refuses_through_the_ledgers_own_law(self):
        for build in (build_openapi, build_asyncapi):
            with self.subTest(build=build.__name__):
                with self.assertRaises(ledger.InteropRefusal) as caught:
                    build(mandatory=["meaning", "authorization"], loss=["authorization"])
                # The law is the ledger's own, so its refusal type surfaces unchanged rather than being
                # relabelled as this module's invention.
                self.assertEqual(caught.exception.reason, "MANDATORY_LOSS")

    def test_mandatory_obligation_with_no_document_home_refuses(self):
        for build in (build_openapi, build_asyncapi):
            with self.subTest(build=build.__name__):
                with self.assertRaises(ProjectionRefusal) as caught:
                    build(mandatory=["meaning", "timestamp"])
                self.assertEqual(caught.exception.reason, "MANDATORY_UNMOUNTABLE")

    def test_unit_with_no_schema_home_is_refused_not_dropped(self):
        # A unit carrying a space or a `;` would collide with the description-pair grammar, so the only
        # alternatives are "refuse" and "invent an escaping nobody asked for".
        for build, unit in ((build_openapi, "km per h"), (build_asyncapi, "kg;m")):
            with self.subTest(unit=unit):
                with self.assertRaises(ProjectionRefusal) as caught:
                    build(unit=unit)
                self.assertEqual(caught.exception.reason, "UNIT_UNMOUNTABLE")
                self.assertIn("mounted", str(caught.exception))
                self.assertIn(unit, str(caught.exception))

    def test_datatype_the_subset_cannot_express_refuses(self):
        for build in (build_openapi, build_asyncapi):
            with self.subTest(build=build.__name__):
                with self.assertRaises(ProjectionRefusal) as caught:
                    build(datatype="duration")
                self.assertEqual(caught.exception.reason, "TYPE_NOT_EXPRESSIONABLE")

    def test_direction_the_target_does_not_support_refuses(self):
        for target in (OPENAPI_TARGET, ASYNCAPI_TARGET):
            with self.subTest(target=target):
                with self.assertRaises(ProjectionRefusal) as caught:
                    resolve_tuple(*corpus_tuple(target), direction="both")
                self.assertEqual(caught.exception.reason, "DIRECTION_AMBIGUOUS")
                with self.assertRaises(ProjectionRefusal) as caught:
                    resolve_tuple(*corpus_tuple(target), direction="in")
                self.assertEqual(caught.exception.reason, "INVERSE_NOT_ADMITTED")
        with self.assertRaises(ProjectionRefusal) as caught:
            resolve_tuple(*OPENAPI_ROW, direction="sideways")
        self.assertEqual(caught.exception.reason, "DIRECTION_INVALID")

    def test_read_only_target_inverse_leg_refuses_before_the_capability_gap(self):
        # LANGUAGE.md:48 declares UDS and GraphQL read-only and the ledger refuses their writes; the
        # edition's own refusal must arrive before this module's capability gap.
        self.assertIn("UDS", ledger.READ_ONLY_TARGETS)
        with self.assertRaises(ProjectionRefusal) as caught:
            resolve_tuple("UDS", "ISO 14229-1", "22F190", direction="in")
        self.assertEqual(caught.exception.reason, "TARGET_READ_ONLY")

    def test_synchronous_target_cannot_be_projected_as_an_async_document(self):
        # LANGUAGE.md:48 makes OpenAPI operations synchronous, so a hand-built OpenAPI tuple pushed
        # through the AsyncAPI emitter refuses instead of producing a contradicting channel document.
        with self.assertRaises(ProjectionRefusal) as caught:
            asyncapi_document([row_document(OPENAPI_TARGET)])
        self.assertEqual(caught.exception.reason, "TARGET_FORMAT_UNSUPPORTED")
        with mock.patch.object(projection, "SYNCHRONOUS_TARGETS", frozenset({ASYNCAPI_TARGET})):
            with self.assertRaises(ProjectionRefusal) as caught:
                asyncapi_document([row_document(ASYNCAPI_TARGET)])
            self.assertEqual(caught.exception.reason, "TARGET_SYNCHRONOUS_ONLY")

    def test_duplicate_selector_within_one_document_refuses(self):
        tuple_row = row_document(OPENAPI_TARGET)
        with self.assertRaises(ProjectionRefusal) as caught:
            openapi_document([tuple_row, dict(tuple_row)])
        self.assertEqual(caught.exception.reason, "DUPLICATE_SELECTOR")

    def test_duplicate_channel_key_across_two_selectors_refuses(self):
        first = row_document(ASYNCAPI_TARGET)
        second = dict(first, selector="vehicle-speed")
        with self.assertRaises(ProjectionRefusal) as caught:
            asyncapi_document([first, second])
        self.assertEqual(caught.exception.reason, "DUPLICATE_SELECTOR")
        self.assertIn("vehicle-speed", str(caught.exception))

    def test_row_set_bounds_refuse(self):
        tuple_row = row_document(ASYNCAPI_TARGET)
        for rows in ([], [tuple_row] * (projection.MAX_DOCUMENT_ROWS + 1)):
            with self.subTest(count=len(rows)):
                with self.assertRaises(ProjectionRefusal) as caught:
                    asyncapi_document(rows)
                self.assertEqual(caught.exception.reason, "ROW_SET_INVALID")

    def test_member_naming_no_declared_kind_refuses(self):
        with self.assertRaises(ProjectionRefusal) as caught:
            build_asyncapi(member="field")
        self.assertEqual(caught.exception.reason, "MEMBER_KIND_UNMAPPED")
        with self.assertRaises(ProjectionRefusal) as caught:
            build_openapi(member="two words")
        self.assertEqual(caught.exception.reason, "MEMBER_ILLEGAL")

    def test_refusals_carry_a_missing_authority_sentence(self):
        with self.assertRaises(ProjectionRefusal) as caught:
            resolve_tuple("CoAP", "1.0", "/x")
        self.assertTrue(caught.exception.missing_authority)


class LedgerReconciliationTests(unittest.TestCase):
    """What the projector may claim, reconciled against the register in either state.

    Both tests here used to assert that the ledger refuses admission for the two document tuples. That
    was a claim about the register's grading, and interoperability wave D re-graded it, which is exactly
    the edit the lane said it must not make itself. Rewritten 2026-12-30 (interoperability wave E
    integration) so the assertions describe the relationship instead of a moment: no assertion was
    dropped and nothing was widened -- the derived form also pins the winning row's tier and surface.
    """

    def test_admission_state_agrees_with_the_tier_the_register_holds(self):
        for target in (OPENAPI_TARGET, ASYNCAPI_TARGET):
            key = corpus_tuple(target)
            best, admits = register_admission(key)
            self.assertIsNotNone(best, f"{key}: no ledger row, so neither branch below is exercised")
            state = admission_state(*key)
            self.assertEqual(state["admitted"], admits, target)
            self.assertTrue(state["document_emitted_by_this_module"], target)
            if admits:
                self.assertEqual(state["evidence_tier"], best["evidence_tier"], target)
                self.assertEqual(state["binding_surface"], best["binding_surface"], target)
            else:
                self.assertEqual(state["reason"], "INTEROP_UNSUPPORTED", target)

    def test_projection_and_admission_cannot_disagree_about_a_tier(self):
        # The projector emits its own provenance tier; the register states the row's tier. Before wave D
        # these two differed on purpose, and the test pinned that gap. Now the law is that they may not:
        # a document that claims above the row it projects is the defect this catches either way.
        document = project_document(*OPENAPI_ROW)
        state = admission_state(*OPENAPI_ROW)
        self.assertEqual(validate_openapi(document), [])
        emitted = document["info"]["x-oaif-provenance"]["tier"]
        best, admits = register_admission(OPENAPI_ROW)
        self.assertIsNotNone(best, f"no ledger row carries {OPENAPI_ROW}")
        self.assertEqual(state["admitted"], admits)
        if admits:
            self.assertEqual(emitted, best["evidence_tier"])
        else:
            self.assertEqual(state["reason"], "INTEROP_UNSUPPORTED")

    def test_projection_is_keyed_to_the_row_not_to_a_hardcoded_copy(self):
        row = ledger.catalogue_rows()[ASYNCAPI_ROW]
        tuple_row = row_document(ASYNCAPI_TARGET)
        for field in ("member", "datatype", "unit", "meaning"):
            self.assertEqual(tuple_row[field], row[field], field)

    def test_document_scope_tokens_survive_a_consumer_round_trip(self):
        for target in (OPENAPI_TARGET, ASYNCAPI_TARGET):
            document = project_document(*corpus_tuple(target))
            self.assertEqual(document["x-oaif-scope"], SCOPE_TOKEN, target)
            self.assertEqual(document["x-oaif-acceptance"], "NOT RUN", target)
            self.assertEqual(document["x-oaif-delivery"], "NOT RUN", target)
            self.assertEqual(document["x-oaif-format"], "application/json", target)

    def test_both_document_rows_are_the_grades_the_lane_prompt_named(self):
        record = ledger.load_ledger()
        rows = {row["id"]: row for row in record["rows"] if row.get("kind") == "catalogue"}
        for row_id in ("E6I-27-OPEN-API", "E6I-13-ASYNC-API"):
            self.assertEqual(rows[row_id]["binding_surface"], "ABSENT", row_id)
            self.assertEqual(rows[row_id]["evidence_tier"], "DECLARATION", row_id)
            self.assertIsNone(rows[row_id]["implementation"], row_id)


class FormatProbeTests(unittest.TestCase):
    def test_yaml_is_reported_and_never_used(self):
        report = yaml_support()
        self.assertEqual(report["emitted_format"], "application/json")
        self.assertIs(report["yaml_module_imported"], False)
        self.assertIs(report["yaml_document_emitted"], False)
        self.assertIn("importable", report["reason"])
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_both_halves_import_only_the_standard_library_and_engineering(self):
        for module in (projection, schema_module):
            source = pathlib.Path(module.__file__).read_text(encoding="utf-8")
            roots = set()
            for node in ast.walk(ast.parse(source)):
                if isinstance(node, ast.Import):
                    roots.update(alias.name.split(".")[0] for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    roots.add(node.module.split(".")[0])
            self.assertTrue(roots <= set(sys.stdlib_module_names) | {"engineering"},
                            f"{module.__name__} imports {sorted(roots)}")

    def test_no_third_party_module_is_loaded_by_importing_the_projection(self):
        for name in ("yaml", "jsonschema", "openapi_spec_validator", "requests"):
            self.assertNotIn(name, vars(projection))
            self.assertNotIn(name, vars(schema_module))


def register_record(row_id: str, *, drop: tuple[str, ...] = (), **changes) -> dict:
    """The committed interoperability ledger with one covering row's fields replaced.

    Nothing on disk is edited: `ledger.load_ledger()` is read, copied and handed to `resolve_tuple` as
    its `record` argument, which is the seam the module documents for handing in a corrupted ledger.
    `drop` stands in for a key the register never wrote, as distinct from a key it wrote badly.
    """
    record = ledger.load_ledger()
    rows = []
    for row in record["rows"]:
        if row.get("id") == row_id:
            row = {key: value for key, value in dict(row, **changes).items() if key not in drop}
        rows.append(row)
    return dict(record, rows=rows)


class RefusalTokenPinningTests(unittest.TestCase):
    """Wave B pinning: five tokens that no assertion in this file dereferenced before.

    Each method drives one guard in :mod:`engineering.integration.oaif.edition6_document_projection` or
    :mod:`engineering.integration.oaif.edition6_document_schema` and asserts both the machine token and
    that the detail names the operand, so a swapped-token regression fails rather than passing on prose.
    """

    def test_openapi_document_refuses_when_a_schema_mounts_no_recoverable_unit(self):
        # DOCUMENT_INVALID, projection:107. The emitter re-validates what it built; a unit that cannot be
        # read back is exactly the hole the round-trip law refuses to ship, so the document is withheld.
        tuple_row = dict(row_document(OPENAPI_TARGET), unit="km per h")
        self.assertNotEqual(tuple_row["unit"], row_document(OPENAPI_TARGET)["unit"])
        with self.assertRaises(ProjectionRefusal) as caught:
            openapi_document([tuple_row])
        self.assertEqual(caught.exception.reason, "DOCUMENT_INVALID")
        self.assertIn("mounts no recoverable x-oaif-unit", str(caught.exception))
        self.assertIn(json_schema_for(tuple_row)["name"], str(caught.exception))
        self.assertIn("components.schemas.", str(caught.exception))
        self.assertTrue(caught.exception.missing_authority)

    def test_asyncapi_document_refuses_a_quality_promotion_it_emitted(self):
        # DOCUMENT_INVALID, projection:184 -- the AsyncAPI leg of the same self-check, caught on the
        # channels branch rather than the paths branch.
        tuple_row = dict(row_document(ASYNCAPI_TARGET), quality="valid")
        self.assertNotEqual(tuple_row["quality"], QUALITY_TOKEN)
        with self.assertRaises(ProjectionRefusal) as caught:
            asyncapi_document([tuple_row])
        self.assertEqual(caught.exception.reason, "DOCUMENT_INVALID")
        self.assertIn("quality 'valid'", str(caught.exception))
        self.assertIn(channel_key(tuple_row["selector"]), str(caught.exception))

    def test_round_trip_refuses_a_document_that_yields_two_tuples(self):
        # TUPLE_UNREADABLE, projection:603. `round_trip` projects exactly one tuple, so the extractor
        # counting two is a disagreement between the emitter and the reader about what was written. The
        # injected document is a real emitted document with the same operation under a second path key,
        # which is the shape the guard names; no corpus row can make the emitter produce it (see findings).
        emitted = project_document(*OPENAPI_ROW)
        doubled = dict(emitted, paths=dict(emitted["paths"],
                                          **{"/vehicle/aux": emitted["paths"][OPENAPI_ROW[2]]}))
        self.assertEqual(2, len(doubled["paths"]))
        with mock.patch.object(projection, "project_document", return_value=doubled):
            with self.assertRaises(ProjectionRefusal) as caught:
                round_trip(*OPENAPI_ROW)
        self.assertEqual(caught.exception.reason, "TUPLE_UNREADABLE")
        self.assertIn("yields 2 tuples, expected exactly 1", str(caught.exception))
        self.assertIn(OPENAPI_ROW[2], str(caught.exception))

    def test_round_trip_refuses_a_document_that_yields_no_tuples(self):
        # TUPLE_UNREADABLE, projection:603, the zero side of `!= 1`: an empty `paths` member is a document
        # that describes no interface, so the comparison has nothing to compare.
        emitted = project_document(*OPENAPI_ROW)
        emptied = dict(emitted, paths={})
        with mock.patch.object(projection, "project_document", return_value=emptied):
            with self.assertRaises(ProjectionRefusal) as caught:
                round_trip(*OPENAPI_ROW)
        self.assertEqual(caught.exception.reason, "TUPLE_UNREADABLE")
        self.assertIn("yields 0 tuples, expected exactly 1", str(caught.exception))

    def test_resolve_tuple_refuses_a_covering_ledger_row_with_a_blank_id(self):
        # LEDGER_ROW_UNNAMED, schema:280 -- the second disjunct, `not ledger_row_id`. A document whose
        # ledger row is unnamed cannot be attributed, which is the whole claim the projection makes.
        tuple_row = row_document(OPENAPI_TARGET)
        record = register_record(tuple_row["ledger_row_id"], id="")
        with self.assertRaises(ProjectionRefusal) as caught:
            resolve_tuple(*OPENAPI_ROW, record=record)
        self.assertEqual(caught.exception.reason, "LEDGER_ROW_UNNAMED")
        self.assertIn(OPENAPI_ROW[2], str(caught.exception))
        self.assertIn("carries no id", str(caught.exception))

    def test_resolve_tuple_refuses_a_covering_ledger_row_that_never_named_itself(self):
        # LEDGER_ROW_UNNAMED, schema:280 -- the first disjunct, `not isinstance(ledger_row_id, str)`.
        tuple_row = row_document(ASYNCAPI_TARGET)
        record = register_record(tuple_row["ledger_row_id"], drop=("id",))
        self.assertNotIn("id", [row for row in record["rows"]
                               if row.get("selector") == ASYNCAPI_ROW[2]][0])
        with self.assertRaises(ProjectionRefusal) as caught:
            resolve_tuple(*ASYNCAPI_ROW, record=record)
        self.assertEqual(caught.exception.reason, "LEDGER_ROW_UNNAMED")
        self.assertIn("carries no id", str(caught.exception))

    def test_source_revision_refuses_an_authority_block_naming_no_document(self):
        # SOURCE_REVISION_INCOMPLETE, schema:215 -- the `document` disjunct.
        record = {"authority": {"catalogue_git_blob": "e831fae"}, "schema": "s", "recorded": "r",
                  "provenance": "p"}
        with self.assertRaises(ProjectionRefusal) as caught:
            source_revision(record, ledger.CATALOGUE)
        self.assertEqual(caught.exception.reason, "SOURCE_REVISION_INCOMPLETE")
        self.assertIn(ledger.CATALOGUE, str(caught.exception))
        self.assertIn("'document': None", str(caught.exception))

    def test_source_revision_refuses_an_authority_block_naming_no_git_blob(self):
        # SOURCE_REVISION_INCOMPLETE, schema:215 -- the `git_blob` disjunct: the document path is there,
        # the pinned blob it hashes to is not.
        record = {"authority": {"catalogue_document": ledger.CATALOGUE}, "schema": "s",
                  "recorded": "r", "provenance": "p"}
        with self.assertRaises(ProjectionRefusal) as caught:
            source_revision(record, ledger.CATALOGUE)
        self.assertEqual(caught.exception.reason, "SOURCE_REVISION_INCOMPLETE")
        self.assertIn("'git_blob': None", str(caught.exception))
        self.assertIn("'document': " + repr(ledger.CATALOGUE), str(caught.exception))

    def test_resolve_tuple_refuses_a_projection_with_no_attributable_source(self):
        # SOURCE_REVISION_INCOMPLETE reached through the route a caller takes: the ledger record carries
        # an empty authority block, so every row check passes and only the source revision fails.
        record = dict(ledger.load_ledger(), authority={})
        with self.assertRaises(ProjectionRefusal) as caught:
            resolve_tuple(*OPENAPI_ROW, record=record)
        self.assertEqual(caught.exception.reason, "SOURCE_REVISION_INCOMPLETE")
        self.assertIn(ledger.CATALOGUE, str(caught.exception))
        self.assertTrue(caught.exception.missing_authority)

    def test_canonical_type_refuses_a_primitive_absent_from_the_vocabulary_it_read(self):
        # TYPE_NOT_DECLARED, schema:178. The guard fires on a disagreement between the two authority
        # reads canonical_type makes: the vocabulary it captured and the vocabulary the resolver used.
        # No pinned corpus can produce that disagreement (pinned by the next test), so the reads are
        # staged at the same ledger seam the corrupted-row tests above use.
        vocabulary = frozenset(ledger.schema_primitive_type_names())
        datatype = row_document(OPENAPI_TARGET)["datatype"]
        narrow = vocabulary - {datatype}
        self.assertIn(datatype, vocabulary)
        with mock.patch.object(ledger, "schema_primitive_type_names", side_effect=[narrow, vocabulary]):
            with self.assertRaises(ProjectionRefusal) as caught:
                canonical_type(OPENAPI_TARGET, datatype)
        self.assertEqual(caught.exception.reason, "TYPE_NOT_DECLARED")
        self.assertIn(repr(datatype), str(caught.exception))
        self.assertIn("not in the pinned primitive vocabulary", str(caught.exception))

    def test_every_declared_primitive_leaves_the_type_not_declared_guard_unfired(self):
        # The reachability half of the finding: against the real pinned vocabulary, `resolve_named_type`
        # only ever hands back a name it just checked membership in, so the guard cannot fire from corpus
        # data. If it ever did -- a resolver/schema drift -- this method names the datatype and the token.
        vocabulary = sorted(ledger.schema_primitive_type_names())
        outcomes = {}
        for datatype in vocabulary + ["quantity", "@spec/Speed", "float"]:
            # `canonical_type` re-raises the ledger's own refusal for a name the resolver rejects, so the
            # handler is the parent type: catching ProjectionRefusal alone would hide it.
            try:
                outcomes[datatype] = canonical_type(OPENAPI_TARGET, datatype)[0]
            except ledger.InteropRefusal as error:
                outcomes[datatype] = error.reason
        self.assertNotIn("TYPE_NOT_DECLARED", set(outcomes.values()),
                         f"TYPE_NOT_DECLARED became reachable for {outcomes}")
        refusal_tokens = {"TYPE_NOT_EXPRESSIONABLE", "TYPE_NOT_PROJECTABLE", "TYPE_UNSUPPORTED",
                          "DATATYPE_INVALID"}
        for datatype, outcome in outcomes.items():
            with self.subTest(datatype=datatype):
                if outcome not in vocabulary:
                    self.assertIn(outcome, refusal_tokens,
                                  f"{datatype} left canonical_type with {outcome!r}, which is neither a "
                                  "declared primitive nor a token this guard family emits")


class WaveCOrderingPassTests(unittest.TestCase):
    """Wave C verification of the DOCUMENT_INVALID ordering and the fold guards it exposed.

    Defect 3 of the wave-C assignment asked whether any input reaching the post-build self-check could
    have been refused earlier with a more specific token. Auditing found the answer on both sides: the
    operationId-fold shape reached ``DOCUMENT_INVALID`` with nothing earlier refusing it (first method,
    its comment quotes the measured refusal), and three dict writes fold keys the validator cannot see
    because every ``$ref`` still resolves after a silent overwrite -- the last three methods, red before
    the guards landed. The schemas guard now stops the operationId-fold shape in the loop with the more
    specific token, which is why the first method asserts that ordering; the self-check stays for the
    classes only the finished document shows. The fold guards reuse the law the channels-key check
    already spells: ``DUPLICATE_SELECTOR``, "whichever row a dictionary happened to hold", now enforced
    on operations and components.schemas as well.
    """

    def test_openapi_document_refuses_an_operation_id_fold_shape_in_loop_after_wave_c(self):
        # Ordering, measured on both sides of this commit. Before the wave C schemas guard this input
        # reached the post-build self-check and was refused nowhere earlier -- measured: DOCUMENT_INVALID,
        # "operation 'postOperationVehicleSpeed' is declared at ... and again at ..." -- so the belt was
        # load-bearing, not decorative. After the guard the same fold refuses in the loop as the more
        # specific DUPLICATE_SELECTOR, because operation_id() and schema_name() normalize the same
        # member-plus-selector text and a pair that folds one folds the other. The self-check keeps the
        # classes only the finished document shows -- the wave B unit and quality pins still land on
        # DOCUMENT_INVALID.
        base = row_document(OPENAPI_TARGET)
        with self.assertRaises(ProjectionRefusal) as caught:
            openapi_document([dict(base, selector="/vehicle/speed"),
                              dict(base, selector="/vehicle/speed_")])
        self.assertEqual("DUPLICATE_SELECTOR", caught.exception.reason)
        self.assertIn("fold to component schema name", str(caught.exception))

    def test_openapi_document_refuses_two_tuples_whose_component_schema_names_fold(self):
        # Wave C repair, openapi schemas dict: schema_name() splits on every non-alphanumeric, so
        # member "x_y" with selector "/vehicle/speed" and member "x-y" with selector "/vehicle_/speed"
        # produce one component name while their operationIds stay distinct -- the validator never saw
        # the row the dict dropped. Red before the guard: the document was emitted with one schema.
        base = row_document(OPENAPI_TARGET)
        with self.assertRaises(ProjectionRefusal) as caught:
            openapi_document([dict(base, member="x_y", selector="/vehicle/speed"),
                              dict(base, member="x-y", selector="/vehicle_/speed")])
        self.assertEqual("DUPLICATE_SELECTOR", caught.exception.reason)
        self.assertIn("fold to component schema name", str(caught.exception))
        self.assertIn("Oaif6XYVehicleSpeed", str(caught.exception))

    def test_asyncapi_document_refuses_two_tuples_that_share_one_operation_name(self):
        # Wave C repair, asyncapi operations dict: operation_name is action plus member, so two rows
        # with the same member and direction folded onto one key with distinct channels -- measured
        # before the guard: the document was accepted with 2 channels, 1 operation and no validator
        # findings, the silent loss this module's round-trip law exists to refuse.
        base = row_document(ASYNCAPI_TARGET)
        self.assertEqual("event", base["member"])
        with self.assertRaises(ProjectionRefusal) as caught:
            asyncapi_document([dict(base, selector="vehicle/speed"), dict(base, selector="vehicle/rpm")])
        self.assertEqual("DUPLICATE_SELECTOR", caught.exception.reason)
        self.assertIn("spell the operation name 'sendEvent'", str(caught.exception))

    def test_asyncapi_document_refuses_two_tuples_whose_payload_schema_names_fold(self):
        # Wave C repair, asyncapi components.schemas dict: same fold as the openapi method above, with
        # operation names kept distinct by the differing member spellings.
        base = row_document(ASYNCAPI_TARGET)
        with self.assertRaises(ProjectionRefusal) as caught:
            asyncapi_document([dict(base, member="x_y", selector="vehicle/speed"),
                               dict(base, member="x-y", selector="vehicle_/speed")])
        self.assertEqual("DUPLICATE_SELECTOR", caught.exception.reason)
        self.assertIn("fold to component schema name", str(caught.exception))


class WaveDRegisterBindingTests(unittest.TestCase):
    """Wave D: the document route resolves its tuple through the pinned register, or refuses.

    :func:`document_binding` is the seam :mod:`engineering.integration.oaif.edition6_document_projection`
    now consults for the `(target, edition, selector)` tuple it is asked to project, and it is what a ledger
    row citing this family points at. What has to be true for that claim to mean anything, armed for both
    document kinds: a registered tuple resolves to the register's own row; an unregistered tuple refuses with
    a reason naming the missing authority; neither answer is vacuous -- the same call that refuses when the
    row is deleted succeeds while the register holds it, and the root version a document carries is the
    register's edition rather than a constant this module copied; and the route table itself holds no Edition
    6 tuple that would let the register read be deleted and the tests stay green.
    """

    def test_a_registered_tuple_resolves_to_the_register_row(self):
        rows = ledger.catalogue_rows()
        for target, emitter, validator, extractor in (
                (OPENAPI_TARGET, openapi_document, validate_openapi, tuples_from_openapi),
                (ASYNCAPI_TARGET, asyncapi_document, validate_asyncapi, tuples_from_asyncapi)):
            with self.subTest(target=target):
                key = corpus_tuple(target)
                binding = document_binding(*key)
                self.assertEqual(binding["key"], key)
                self.assertEqual(binding["row"], rows[key])
                self.assertEqual(binding["version"], rows[key]["edition"])
                self.assertEqual(binding["authority_source"], ledger.CATALOGUE)
                self.assertIs(binding["emitter"], emitter)
                self.assertIs(binding["validator"], validator)
                self.assertIs(binding["extractor"], extractor)

    def test_the_public_entrypoint_travels_the_binding_it_claims(self):
        rows = ledger.catalogue_rows()
        for target, member in ((OPENAPI_TARGET, "openapi"), (ASYNCAPI_TARGET, "asyncapi")):
            with self.subTest(target=target):
                key = corpus_tuple(target)
                document = project_document(*key)
                self.assertEqual(document[member], rows[key]["edition"])
                self.assertEqual(document_binding(*key)["version"], document[member])

    def test_an_unregistered_tuple_refuses_naming_the_missing_register_row(self):
        for target in (OPENAPI_TARGET, ASYNCAPI_TARGET):
            key = corpus_tuple(target)
            absent = (key[0], key[1], key[2] + "/absent")
            with self.subTest(target=target):
                self.assertNotIn(absent, ledger.catalogue_rows())
                for route in (document_binding, project_document):
                    with self.assertRaises(ProjectionRefusal) as caught:
                        route(*absent)
                    self.assertEqual("REGISTER_TUPLE_ABSENT", caught.exception.reason)
                    self.assertIn(str(absent), str(caught.exception))
                    self.assertIn(key[2], str(caught.exception),
                                  "the refusal must name the selector the target does declare")
                    self.assertIn("only the OAIF maintainers can add",
                                  caught.exception.missing_authority)

    def test_the_refusal_is_not_vacuous_the_same_route_projects_while_the_row_is_there(self):
        for target in (OPENAPI_TARGET, ASYNCAPI_TARGET):
            key = corpus_tuple(target)
            with self.subTest(target=target):
                self.assertEqual(document_binding(*key)["key"], key)
                rows = {row_key: dict(row) for row_key, row in ledger.catalogue_rows().items()}
                del rows[key]
                with mock.patch.object(ledger, "catalogue_rows", return_value=rows):
                    with self.assertRaises(ProjectionRefusal) as caught:
                        project_document(*key)
                    self.assertEqual("REGISTER_TUPLE_ABSENT", caught.exception.reason)
                    self.assertIn("no mapping row", str(caught.exception))
                # Back on the unpatched register the identical call resolves again: the refusal tracked
                # membership, not the shape of the argument.
                self.assertEqual(document_binding(*key)["version"],
                                 ledger.catalogue_rows()[key]["edition"])

    def test_a_registered_target_without_a_document_emitter_refuses_as_an_unsupported_format(self):
        rows = ledger.catalogue_rows()
        foreign = next(key for key in sorted(rows) if key[0] not in schema_module.SUPPORTED_FORMAT_TARGETS)
        self.assertIn(foreign[0], ledger.schema_target_vocabulary())
        with self.assertRaises(ProjectionRefusal) as caught:
            document_binding(*foreign)
        self.assertEqual("TARGET_FORMAT_UNSUPPORTED", caught.exception.reason)
        self.assertIn(foreign[0], str(caught.exception))
        for target in schema_module.SUPPORTED_FORMAT_TARGETS:
            self.assertIn(target, str(caught.exception),
                          "the refusal must name the targets this module can actually spell")

    def test_the_emitted_root_version_comes_from_the_register_not_from_the_constant(self):
        # Replacement, not supplementation. `OPENAPI_VERSION`/`ASYNCAPI_VERSION` remain the versions the
        # structural validators accept back, but the root member `project_document` writes now travels from
        # the register row's own `edition`. So a corpus whose edition contradicts the format law has to fail
        # the document's self-check rather than quietly emit the constant it used to default to.
        for target, member in ((OPENAPI_TARGET, "openapi"), (ASYNCAPI_TARGET, "asyncapi")):
            key = corpus_tuple(target)
            with self.subTest(target=target):
                self.assertEqual(project_document(*key)[member], ledger.catalogue_rows()[key]["edition"])
                rows = {row_key: dict(row) for row_key, row in ledger.catalogue_rows().items()}
                rows[key]["edition"] = "9.9.9"
                with mock.patch.object(ledger, "catalogue_rows", return_value=rows):
                    with self.assertRaises(ProjectionRefusal) as caught:
                        project_document(*key)
                    self.assertEqual("DOCUMENT_INVALID", caught.exception.reason)
                    self.assertIn("root version", str(caught.exception))

    def test_the_schema_half_is_the_same_resolver_and_is_dereferenced_in_its_own_module(self):
        # A citation is graded per file: `resolve_tuple` reads the register inside
        # `edition6_document_schema.py` too, but nothing made that route test-earned until this call went
        # through the schema module rather than through the projection's re-export.
        self.assertIs(resolve_tuple, schema_module.resolve_tuple)
        for target in (OPENAPI_TARGET, ASYNCAPI_TARGET):
            key = corpus_tuple(target)
            with self.subTest(target=target):
                tuple_row = schema_module.resolve_tuple(*key)
                self.assertEqual(tuple_row["schema"], "zarc.oaif6-document-tuple/1")
                self.assertEqual((tuple_row["target"], tuple_row["edition"], tuple_row["selector"]), key)
                self.assertEqual(tuple_row["authority_source"], ledger.CATALOGUE)
                self.assertEqual(tuple_row["quality"], QUALITY_TOKEN)

    def test_the_projection_module_keeps_no_copied_edition6_selector(self):
        """The route table binds targets to functions; the tuples stay in the register and nowhere else.

        Deleting the register read in favour of a hand-copied tuple would pass every behavioural test above,
        so the shape is pinned directly: no Edition 6 selector for a document target may reappear as a
        literal in the projection module's own text.
        """
        source = pathlib.Path(projection.__file__).read_text(encoding="utf-8")
        for key in ledger.catalogue_rows():
            if key[0] in schema_module.SUPPORTED_FORMAT_TARGETS:
                with self.subTest(tuple=key):
                    self.assertNotIn(f'"{key[2]}"', source)
                    self.assertNotIn(f"'{key[2]}'", source)


if __name__ == "__main__":
    unittest.main()
