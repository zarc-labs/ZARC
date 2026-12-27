# SPDX-License-Identifier: Apache-2.0
"""The CAN FD / LIN projection consumer reproduces the verdicts the pinned corpus publishes.

`contract/bindings/projections.json` is normative and `governance/enforcement.json` marks OAIF2-025
and OAIF2-069 against its rows, but upstream ships no executable check for either target. The inputs
AND the expected results used here come out of the vendored bytes, so this is the contract grading
the consumer rather than the consumer grading itself -- and the reason the module also carries its own
mutation controls, because a replay that reads the same field it writes proves nothing.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from engineering.integration.oaif.conformance import (  # noqa: E402
    CorpusError, authority, verify_pinned_bytes)
from engineering.platform import automotive_binding as AB  # noqa: E402

CAN_OK = {"target_edition": "ISO 11898-1:2015", "source_selector": "bounded sample",
          "contract_identity": "org.example.sample", "frame_id": 99, "start_bit": 0,
          "bit_width": 8, "byte_order": "little", "payload_bytes": 8, "overlap": False}
LIN_OK = {"target_edition": "2.2A", "source_selector": "property",
          "contract_identity": "org.example.sample", "frame_id": 15, "publisher_count": 1,
          "payload_bytes": 4, "signal_offset": 0, "signal_width": 8}


class PinnedRowTests(unittest.TestCase):
    def test_the_projection_bytes_this_consumer_reads_are_themselves_pinned(self) -> None:
        """Without this, a hand-edited vendored row would be graded as if it were the release."""
        self.assertIn("bindings/projections.json", authority()["executed_paths"])
        self.assertIn("conformance/projection-cases.json", authority()["executed_paths"])
        self.assertEqual(verify_pinned_bytes(), [])

    def test_each_row_agrees_with_its_own_schema_about_what_is_required(self) -> None:
        for target in AB.TARGETS:
            row = AB.projections()[target]
            self.assertEqual(sorted(row["required_metadata"]),
                             sorted(row["metadata_schema"]["required"]), target)
            self.assertEqual(sorted(row["required_metadata"]),
                             sorted(row["metadata_schema"]["properties"]), target)

    def test_a_clean_allocation_of_either_target_is_accepted(self) -> None:
        self.assertEqual(AB.validate_allocation("CAN FD", CAN_OK), [])
        self.assertEqual(AB.validate_allocation("LIN", LIN_OK), [])

    def test_an_unhandled_schema_keyword_is_refused_rather_than_skipped(self) -> None:
        """The row is normative; a constraint this consumer cannot grade must not pass silently."""
        rows = {k: json.loads(json.dumps(v)) for k, v in AB.projections().items()}
        rows["CAN FD"]["metadata_schema"]["not"] = {"type": "null"}
        with mock.patch.object(AB, "projections", return_value=rows):
            with self.assertRaises(CorpusError) as caught:
                AB.validate_allocation("CAN FD", dict(CAN_OK))
        self.assertIn("silently skip", str(caught.exception))
        # Positive control in the same test: the real row uses no such keyword.
        self.assertEqual(AB.validate_allocation("CAN FD", CAN_OK), [])


class PublishedCaseReplayTests(unittest.TestCase):
    def test_the_corpus_the_module_replays_against_is_the_size_the_release_records(self) -> None:
        """A parse that quietly returned nothing would make every replay below vacuously green."""
        document = json.loads(AB.source_text("conformance/projection-cases.json"))
        self.assertEqual(len(document["cases"]), 57)
        self.assertEqual(len(AB.projection_cases("CAN FD")), 3)
        self.assertEqual(len(AB.projection_cases("LIN")), 3)

    def test_every_published_verdict_for_both_bus_targets_is_reproduced(self) -> None:
        for target in AB.TARGETS:
            result = AB.replay(target)
            self.assertEqual(result["disagreements"], [], target)
            self.assertEqual(len(result["agreements"]), 3, target)

    def test_the_negative_cases_are_refused_for_the_field_the_corpus_names(self) -> None:
        over = dict(CAN_OK, payload_bytes=65)
        self.assertTrue(any("payload_bytes" in line and "maximum 64" in line
                            for line in AB.validate_allocation("CAN FD", over)))
        twin = dict(LIN_OK, publisher_count=2)
        self.assertTrue(any("publisher_count" in line and "constant 1" in line
                            for line in AB.validate_allocation("LIN", twin)))

    def test_an_inconsistent_allocation_is_refused_by_geometry_alone(self) -> None:
        """PROJECTION-003-inconsistent: every field is individually valid; the placement is not.

        One refusal whose subject is the geometry field proves no field-level check fired, without
        reaching into the module's private grading.
        """
        wide = dict(CAN_OK, start_bit=57)
        refusals = AB.validate_allocation("CAN FD", wide)
        self.assertEqual(len(refusals), 1, refusals)
        self.assertTrue(refusals[0].startswith("CAN FD.start_bit"), refusals)
        self.assertIn("individual fields are valid", refusals[0])
        # LIN's published inconsistent case is the same rule under the LIN row's own field names.
        offset = dict(LIN_OK, signal_offset=25)
        self.assertEqual([line.split(":")[0] for line in AB.validate_allocation("LIN", offset)],
                         ["LIN.signal_offset"])

    def test_the_geometry_rule_still_admits_a_field_that_ends_on_the_last_bit(self) -> None:
        """Boundary control: the rule is a fit test, not a refusal of anything far from bit 0."""
        self.assertEqual(AB.validate_allocation("CAN FD", dict(CAN_OK, start_bit=56)), [])
        self.assertEqual(AB.validate_allocation("LIN", dict(LIN_OK, signal_offset=24)), [])


class AbiRoundTripTests(unittest.TestCase):
    def test_a_clean_can_fd_projection_survives_the_real_decoder(self) -> None:
        report = AB.project("CAN FD", CAN_OK, 42)
        self.assertEqual(report["refusals"], [], report["refusals"])
        # The row declares an 8-byte frame, so the payload carries the placed member plus the
        # bytes the frame still occupies; `payload_hex` is the on-wire octet string, not the value.
        self.assertEqual(report["payload_hex"], "2a" + "00" * 7)
        self.assertEqual(report["octets"], 8)
        trip = report["round_trip"]
        self.assertIsNotNone(trip, "no ABI record was built, so nothing was verified")
        self.assertEqual(trip["abi_struct"], "canfd_frame")
        self.assertEqual(trip["raw_octets"], 72)
        self.assertEqual((trip["kind"], trip["dlc"], trip["length"]), ("fd_data", 8, 8))
        self.assertEqual(trip["identifier"], 99)
        self.assertEqual(trip["identifier_form"], "standard")
        self.assertTrue(trip["fd_format_flag"] and trip["bitrate_switch"])
        self.assertTrue(trip["length_matches_octets"])

    def test_an_identifier_beyond_eleven_bits_is_encoded_as_extended_and_decodes_back(self) -> None:
        meta = dict(CAN_OK, frame_id=0x18DBEEE1)
        report = AB.project("CAN FD", meta, 7)
        self.assertEqual(report["refusals"], [], report["refusals"])
        self.assertEqual(report["round_trip"]["identifier"], 0x18DBEEE1)
        self.assertEqual(report["round_trip"]["identifier_form"], "extended")

    def test_a_schema_legal_payload_with_no_data_length_code_is_refused_as_untransmissible(self) -> None:
        """The row allows 1..64 bytes; the ABI has no DLC for 10. The narrower document wins."""
        meta = dict(CAN_OK, payload_bytes=10, start_bit=0)
        refusals = AB.validate_allocation("CAN FD", meta)
        self.assertEqual(len(refusals), 1, refusals)
        self.assertIn("no CAN FD data length code", refusals[0])
        self.assertIn("not transmissible", refusals[0])
        report = AB.project("CAN FD", meta, 1)
        self.assertIsNone(report["round_trip"])
        # Positive control: the neighbouring legal length builds and decodes.
        self.assertEqual(AB.project("CAN FD", dict(CAN_OK, payload_bytes=12), 1)["refusals"], [])

    def test_the_lin_leg_grades_the_allocation_and_builds_no_can_record(self) -> None:
        """A LIN frame is not a CAN frame; representing it as one would be the mock."""
        report = AB.project("LIN", LIN_OK, 250)
        self.assertEqual(report["refusals"], [], report["refusals"])
        self.assertIsNone(report["round_trip"])
        # LIN_OK declares a 4-byte frame, so the placed octet is followed by the rest of the slot.
        self.assertEqual(report["payload_hex"], "fa" + "00" * 3)
        self.assertEqual(report["bit_numbering"], "ZARC convention; the pinned row declares none")
        self.assertEqual(report["declared_loss"], "Scheduling is external")

    def test_several_members_pack_into_one_frame_and_each_reads_back(self) -> None:
        meta = dict(CAN_OK, start_bit=0, bit_width=12, payload_bytes=8)
        report = AB.compose("CAN FD", meta, [
            {"name": "speed", "start_bit": 0, "bit_width": 12, "value": 4095},
            {"name": "counter", "start_bit": 12, "bit_width": 4, "value": 9},
            {"name": "flag", "start_bit": 16, "bit_width": 1, "value": 1}])
        self.assertEqual(report["refusals"], [], report["refusals"])
        payload = bytes.fromhex(report["payload_hex"])
        # Little-endian bit numbering puts speed across bits 0-11, so byte 1 carries its top nibble
        # (0x0F) AND counter's four bits shifted up (9 << 4 = 0x90): 0x0F | 0x90 = 0x9F, not 0xFF.
        self.assertEqual(payload[0:3], bytes([0xFF, 0x9F, 0x01]))
        self.assertEqual(payload[2] & 0x01, 1)
        self.assertEqual(AB.extract(payload, AB.positions(0, 12, "little"), "little"), 4095)
        self.assertEqual(AB.extract(payload, AB.positions(12, 4, "little"), "little"), 9)

    def test_two_members_claiming_one_cell_are_refused_in_the_rows_own_words(self) -> None:
        meta = dict(CAN_OK, payload_bytes=8)
        report = AB.compose("CAN FD", meta, [
            {"name": "a", "start_bit": 0, "bit_width": 8, "value": 1},
            {"name": "b", "start_bit": 4, "bit_width": 8, "value": 2}])
        self.assertTrue(any("overlaps" in line and "the row refuses" in line
                            for line in report["refusals"]), report["refusals"])
        self.assertIsNone(report["round_trip"])

    def test_the_lin_row_refuses_a_second_member_instead_of_reinterpreting_its_publisher(self) -> None:
        report = AB.compose("LIN", dict(LIN_OK, payload_bytes=8), [
            {"name": "a", "start_bit": 0, "bit_width": 8, "value": 1},
            {"name": "b", "start_bit": 8, "bit_width": 8, "value": 2}])
        self.assertTrue(any("one publisher" in line for line in report["refusals"]),
                        report["refusals"])


class MalformedMemberTests(unittest.TestCase):
    def test_a_member_the_module_cannot_place_is_a_refusal_not_a_crash(self) -> None:
        missing = AB.compose("CAN FD", dict(CAN_OK, payload_bytes=8),
                             [{"name": "a", "start_bit": 0, "bit_width": 4}])
        self.assertTrue(any("declares no value" in line for line in missing["refusals"]),
                        missing["refusals"])
        self.assertEqual(missing["members"], [])
        twin = AB.compose("CAN FD", dict(CAN_OK, payload_bytes=8), [
            {"name": "a", "start_bit": 0, "bit_width": 4, "value": 1},
            {"name": "a", "start_bit": 8, "bit_width": 4, "value": 2}])
        self.assertTrue(any("already placed" in line for line in twin["refusals"]), twin["refusals"])
        self.assertEqual([m["bytes"] for m in twin["members"] if m["placed"]], [[0], [1]])


class BitNumberingTests(unittest.TestCase):
    def test_big_order_at_bit_seven_is_exactly_byte_zero(self) -> None:
        self.assertEqual(AB.positions(7, 8, "big"), [(0, 7), (0, 6), (0, 5), (0, 4),
                                                     (0, 3), (0, 2), (0, 1), (0, 0)])
        data, bad, placed = AB.pack(2, [{"name": "f", "start_bit": 7, "bit_width": 8,
                                        "byte_order": "big", "value": 0x2A}])
        self.assertEqual(bad, [])
        self.assertEqual(bytes(data), b"\x2a\x00")
        self.assertEqual(AB.extract(bytes(data), placed["f"], "big"), 0x2A)

    def test_a_sixteen_bit_big_field_spans_two_bytes_most_significant_first(self) -> None:
        """Byte 0 holds the high half, and the field runs toward higher addresses."""
        data, bad, placed = AB.pack(2, [{"name": "f", "start_bit": 7, "bit_width": 16,
                                        "byte_order": "big", "value": 0x1234}])
        self.assertEqual(bad, [])
        self.assertEqual(bytes(data), b"\x12\x34")
        self.assertEqual(AB.extract(bytes(data), placed["f"], "big"), 0x1234)
        # The same field named one byte later occupies bytes 1 and 2, not bytes 0 and 1.
        far, far_bad, _ = AB.pack(3, [{"name": "f", "start_bit": 15, "bit_width": 16,
                                      "byte_order": "big", "value": 0x1234}])
        self.assertEqual(far_bad, [])
        self.assertEqual(bytes(far), b"\x00\x12\x34")

    def test_the_two_orders_disagree_so_the_mapping_is_not_a_tautology(self) -> None:
        """Reading a little-packed field back as big must change the value, not agree anyway."""
        data, _, placed = AB.pack(2, [{"name": "f", "start_bit": 0, "bit_width": 16,
                                       "byte_order": "little", "value": 0x1234}])
        payload = bytes(data)
        self.assertEqual(AB.extract(payload, placed["f"], "little"), 0x1234)
        self.assertEqual(AB.extract(payload, placed["f"], "big"), 0x2C48)


class PostureTests(unittest.TestCase):
    def test_the_report_carries_the_rows_loss_and_lossy_class_verbatim(self) -> None:
        for target, meta in (("CAN FD", CAN_OK), ("LIN", LIN_OK)):
            row = AB.projections()[target]
            report = AB.project(target, meta, 1)
            self.assertEqual(report["classification"], row["classification"], target)
            self.assertEqual(report["classification"], "LOSSY", target)
            self.assertEqual(report["declared_loss"], row["loss"], target)
            self.assertEqual(report["fidelity_basis"], row["fidelity_basis"], target)
            self.assertEqual(report["semantic_obligations"], row["semantic_obligations"], target)
            self.assertEqual(report["conformance_cases"], row["conformance_cases"], target)
        self.assertEqual(AB.project("CAN FD", CAN_OK, 1)["declared_loss"],
                         "Frame ID omits contract identity")
        self.assertIs(AB.project("CAN FD", CAN_OK, 1)["frame_carries_contract_identity"], False)

    def test_a_packed_frame_grants_no_qualification_cutover_or_acceptance(self) -> None:
        report = AB.project("CAN FD", CAN_OK, 42)
        self.assertEqual(report["projection_qualified"], "NOT_QUALIFIED")
        self.assertEqual(report["consumer_cutover"], "NOT_AUTHORIZED")
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["contract_release"], "5.0.0")
        self.assertEqual(report["contract_format"], "oaif/3.0.0")
        self.assertEqual(report["edition"], "ISO 11898-1:2015")

    def test_a_refused_projection_reports_the_reason_instead_of_raising(self) -> None:
        report = AB.project("CAN FD", dict(CAN_OK, target_edition="ISO 11898-1:2020"), 1)
        self.assertTrue(any("target_edition" in line for line in report["refusals"]),
                        report["refusals"])
        self.assertEqual(report["payload_hex"], "")
        self.assertEqual(report["octets"], 0)

    def test_an_absent_row_target_is_a_refusal_not_a_default(self) -> None:
        with self.assertRaises(CorpusError):
            AB.project("DDS", CAN_OK, 1)
        rows = json.loads(AB.source_text("bindings/projections.json"))
        self.assertGreater(len(rows), len(AB.TARGETS), "the module claims only two of the rows")


if __name__ == "__main__":
    unittest.main()
