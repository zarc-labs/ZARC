# SPDX-License-Identifier: Apache-2.0
"""The composed automotive stack joins contract, binding, placement and wire, and grants nothing.

`automotive_stack` is the only place in this repository where the pinned instance document, the
pinned projection row and the zonal placement are graded against each other, so these tests are the
composition's own control set. Everything they expect is read back out of the vendored bytes through
`source_text`/`read_source`, or out of the report the module just built -- a member, its type, its
range, a row's applicable profiles, a catalog entry's own fields. Nothing here restates a contract
fact from memory, because a restated fact is the one thing a retarget can leave behind unexamined.

Two things are pinned harder than the rest. Each refusal leg has to fire when its own condition is
violated, so it is exercised by mutating a deep copy of `REFERENCE_STACK`, with the untouched
neighbouring segment as the positive control. And a clean run still has to grant nothing, so
`test_a_declaration_that_admits_every_segment_still_grants_nothing` drives the verdict fields
against a declaration that reports no refusal at all.
"""
from __future__ import annotations

import copy
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from engineering.integration.oaif.conformance import (  # noqa: E402
    CorpusError, authority, read_source, source_text)
from engineering.output_policy import Refusal  # noqa: E402
from engineering.platform import automotive_binding as AB  # noqa: E402
from engineering.platform import automotive_stack as STACK  # noqa: E402
from engineering.platform import sdv_classes as SDV  # noqa: E402
from engineering.platform import zonal_placement as ZP  # noqa: E402

REF = STACK.REFERENCE_STACK
CAN_FRONT = REF["segments"][0]["segment_id"]
CAN_REAR = REF["segments"][1]["segment_id"]
LIN_SEG = REF["segments"][2]["segment_id"]
SPEED_PIN = REF["segments"][0]["pin"]
SIGNAL = REF["segments"][0]["links"][0]["signal"]


# --- readers that bypass the module under test, so it is graded and never its own witness ---

def pinned_doc(pin: str) -> dict:
    """One instance document, parsed here from the vendored bytes."""
    reader = "restricted-yaml" if pin.endswith((".yaml", ".yml")) else "strict-json"
    return read_source(source_text(pin), reader)


def safe_doc(pin: str) -> dict:
    try:
        return pinned_doc(pin)
    except Exception:
        return {}


def pinned_rows() -> dict[str, dict]:
    return {row["target"]: row for row in json.loads(source_text("bindings/projections.json"))}


def pinned_catalog() -> dict:
    return json.loads(source_text("bindings/catalog.json"))


def member_of(pin: str, signal: str) -> dict:
    return pinned_doc(pin)["members"][signal]


def integer_width(type_name) -> int | None:
    """Bits an OAIF fixed-width integer type names, or None when the type names no such width."""
    match = re.fullmatch(r"(?:u)?int(8|16|32|64)", type_name if isinstance(type_name, str) else "")
    return int(match.group(1)) if match else None


def range_of(member: dict) -> tuple[int, int] | None:
    raw = member.get("range")
    if isinstance(raw, list) and len(raw) == 2:
        return int(str(raw[0])), int(str(raw[1]))
    return None


def admitted_value(member: dict) -> int:
    """A value the member's own declared range admits, so only the guard under test can fire."""
    bounds = range_of(member)
    return 1 if bounds is None else max(bounds[0], 0)


def placed(report) -> set[str]:
    return {row["component"] for row in report["architecture"]["placements"]}


# --- declaration mutations, always on a deep copy of the module's own reference stack ---

def mutate(**over):
    declaration = copy.deepcopy(REF)
    declaration.update(over)
    return declaration


def edit_segment(index: int, **over):
    declaration = copy.deepcopy(REF)
    declaration["segments"][index].update(over)
    return declaration


def edit_link(index: int, **over):
    declaration = copy.deepcopy(REF)
    declaration["segments"][index]["links"][0].update(over)
    return declaration


def reproject(index: int, pin: str, signal: str) -> dict:
    """Point one segment at a different pinned document, sized and valued from that document."""
    member = member_of(pin, signal)
    declaration = copy.deepcopy(REF)
    declaration["segments"][index]["pin"] = pin
    declaration["segments"][index]["links"] = [
        {"signal": signal, "component": REF["segments"][index]["links"][0]["component"],
         "start_bit": 0, "bit_width": integer_width(member.get("type")) or 8,
         "value": admitted_value(member)}]
    return declaration


def segment(report, segment_id: str) -> dict:
    hits = [row for row in report["segments"] if row["segment_id"] == segment_id]
    assert len(hits) == 1, [row["segment_id"] for row in report["segments"]]
    return hits[0]


def lines(report, segment_id: str) -> list[str]:
    row = segment(report, segment_id)
    return list(row["refusals"]) + list(row["projection_refusals"])


def only_line(report, segment_id: str, needle: str) -> str:
    """The refusal the mutation is meant to produce, alone for that needle."""
    hits = [line for line in lines(report, segment_id) if needle in line]
    assert len(hits) == 1, (segment_id, needle, lines(report, segment_id))
    return hits[0]


def admitted_ids(report) -> list[str]:
    return [row["segment_id"] for row in report["segments"] if row["admitted"]]


class ReferenceStackShapeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.report = STACK.review()
        self.rows = pinned_rows()

    def test_the_reference_declaration_is_three_segments_with_two_admitted_one_refused(self) -> None:
        self.assertEqual(self.report["schema"], STACK.REPORT)
        self.assertEqual(self.report["stack_id"], REF["stack_id"])
        self.assertEqual(len(self.report["segments"]), 3)
        self.assertEqual(admitted_ids(self.report), [CAN_FRONT, CAN_REAR])
        totals = self.report["totals"]
        # Every total is reconciled against the segment records, not against a number kept beside them.
        self.assertEqual(totals["segments"], len(self.report["segments"]))
        self.assertEqual(totals["admitted"], len(admitted_ids(self.report)))
        self.assertEqual(totals["refused"], totals["segments"] - totals["admitted"])
        self.assertEqual(totals["refused"], 1)
        self.assertEqual(totals["octets"], sum(segment(self.report, name)["wire"]["octets"]
                                              for name in admitted_ids(self.report)))
        self.assertEqual(totals["frames"], len(admitted_ids(self.report)))

    def test_each_frame_carries_the_value_the_declaration_placed_at_the_width_it_declared(self) -> None:
        """Little-endian at bit 0: the payload's low `bit_width` bits read back as the declared value."""
        order = self.rows["CAN FD"]["metadata_schema"]["properties"]["byte_order"]
        permitted = set(order.get("enum") or ([order["const"]] if "const" in order else []))
        self.assertTrue(permitted, "the row declares no byte order to grade against")
        for index, name in ((0, CAN_FRONT), (1, CAN_REAR)):
            declared = REF["segments"][index]["links"][0]
            wire = segment(self.report, name)["wire"]
            payload = bytes.fromhex(wire["payload_hex"])
            self.assertEqual(len(payload), wire["octets"], name)
            self.assertEqual(wire["octets"], REF["segments"][index]["payload_bytes"], name)
            self.assertIn(wire["byte_order"], permitted, name)
            self.assertEqual(int.from_bytes(payload, "little") & ((1 << declared["bit_width"]) - 1),
                             declared["value"], name)
            self.assertEqual([field["name"] for field in wire["fields"]], [declared["signal"]], name)
        self.assertEqual(segment(self.report, CAN_FRONT)["wire"]["payload_hex"], "5700000000000000")
        self.assertEqual(segment(self.report, CAN_REAR)["wire"]["payload_hex"], "5400000000000000")

    def test_the_refused_lin_frame_is_still_computed_and_say_which_guard_marked_it(self) -> None:
        row = segment(self.report, LIN_SEG)
        self.assertEqual(row["wire"]["payload_hex"], "15000000")
        self.assertEqual(row["wire"]["octets"], REF["segments"][2]["payload_bytes"])
        self.assertTrue(row["wire"]["computed_while_refused"])
        self.assertEqual(len(row["refusals"]), 3, row["refusals"])
        self.assertEqual(row["projection_refusals"], [])
        self.assertFalse(row["admitted"])
        self.assertIsNone(row["binding_catalog"])

    def test_the_wire_leg_reports_its_numbering_and_which_cells_each_member_claimed(self) -> None:
        for name in admitted_ids(self.report):
            wire = segment(self.report, name)["wire"]
            self.assertTrue(wire["bit_numbering"], name)
            self.assertFalse(wire["computed_while_refused"], name)
            occupancy = self.report["cell_occupancy"][name]
            self.assertEqual(sorted(occupancy), sorted(str(cell) for field in wire["fields"]
                                                        for cell in field["bytes"]), name)
            for field in wire["fields"]:
                for cell in field["bytes"]:
                    self.assertIn(field["name"], occupancy[str(cell)], name)
                    self.assertEqual(occupancy[str(cell)], [field["name"]], name)
        self.assertEqual(sorted(self.report["cell_occupancy"]),
                         sorted(row["segment_id"] for row in self.report["segments"] if row["wire"]))

    def test_both_abi_round_trips_decode_back_to_the_frame_the_declaration_named(self) -> None:
        """ZARC's own decoder is the witness: identifier, form and length all read back."""
        for name in admitted_ids(self.report):
            row = segment(self.report, name)
            trip = row["wire"]["round_trip"]
            self.assertIsNotNone(trip, f"{name}: no ABI record was built, so nothing was verified")
            self.assertEqual(trip["identifier"], row["frame_id"], name)
            self.assertEqual(trip["identifier_form"], row["frame_id_form"], name)
            self.assertEqual(trip["length"], row["wire"]["octets"], name)
            self.assertEqual(trip["dlc"], trip["length"], name)
            self.assertTrue(trip["length_matches_octets"], name)
            # The record length is not a remembered constant; it is what the binding leg itself builds.
            rebuilt = AB.to_abi_record(row["frame_id"], bytes.fromhex(row["wire"]["payload_hex"]))
            self.assertEqual(trip["raw_octets"], len(rebuilt), name)
            self.assertEqual(trip["kind"], "fd_data", name)

    def test_the_frame_id_form_follows_the_eleven_bit_boundary_the_decoder_leg_uses(self) -> None:
        ceiling = 0x7FF
        self.assertEqual({row["frame_id_form"] for row in self.report["segments"]
                          if row["frame_id"] <= ceiling}, {"standard"})
        over = STACK.review(edit_segment(0, frame_id=ceiling + 1))
        row = segment(over, CAN_FRONT)
        self.assertEqual(row["frame_id_form"], "extended", row["refusals"])
        self.assertEqual(row["wire"]["round_trip"]["identifier_form"], "extended")
        self.assertEqual(row["wire"]["round_trip"]["identifier"], ceiling + 1)
        self.assertIn(CAN_FRONT, admitted_ids(over))

    def test_the_member_leg_carries_the_identity_and_facts_the_document_states_for_itself(self) -> None:
        document = pinned_doc(SPEED_PIN)
        member = document["members"][SIGNAL]
        row = segment(self.report, CAN_FRONT)
        self.assertEqual(row["contract"]["identity"], f"{document['id']}@{document['version']}")
        self.assertEqual(row["contract"]["format"], document["format"])
        self.assertEqual(row["contract"]["format"], authority()["format"])
        self.assertEqual(row["allocation"]["contract_identity"], row["contract"]["identity"])
        leg = row["members"][0]
        self.assertEqual(leg["signal"], SIGNAL)
        self.assertEqual(leg["kind"], member["kind"])
        self.assertEqual(leg["type"], member["type"])
        self.assertEqual(leg["unit"], member.get("unit"))
        self.assertEqual(leg["width_from_type"], integer_width(member["type"]))
        self.assertFalse(leg["signed"])
        self.assertTrue(leg["leg_clean"], leg)
        self.assertEqual(leg["declared_range"]["low"], range_of(member)[0])
        self.assertEqual(leg["declared_range"]["high"], range_of(member)[1])
        self.assertEqual(leg["contract_identity"], row["contract"]["identity"])

    def test_the_allocation_metadata_is_the_rows_own_edition_and_source_not_a_restatement(self) -> None:
        row, allocation = segment(self.report, CAN_FRONT), segment(self.report, CAN_FRONT)["allocation"]
        self.assertEqual(allocation["target_edition"], self.rows["CAN FD"]["edition"])
        self.assertEqual(allocation["source_selector"], self.rows["CAN FD"]["source"])
        self.assertEqual(allocation["start_bit"], REF["segments"][0]["links"][0]["start_bit"])
        self.assertEqual(allocation["bit_width"], REF["segments"][0]["links"][0]["bit_width"])
        self.assertEqual(allocation["payload_bytes"], REF["segments"][0]["payload_bytes"])
        lin = segment(self.report, LIN_SEG)["allocation"]
        self.assertEqual(lin["source_selector"], self.rows["LIN"]["source"])
        self.assertEqual(lin["signal_offset"], REF["segments"][2]["links"][0]["start_bit"])
        self.assertNotIn("byte_order", lin)

    def test_the_projection_row_reaches_the_report_verbatim_from_the_pinned_bytes(self) -> None:
        for name, target in ((CAN_FRONT, "CAN FD"), (LIN_SEG, "LIN")):
            pinned = self.rows[target]
            carried = segment(self.report, name)["projection_row"]
            for field in ("edition", "source", "projection", "refuse", "classification", "loss",
                          "fidelity_basis", "semantic_obligations", "conformance_cases"):
                self.assertEqual(carried[field], pinned[field], f"{name}.{field}")
            self.assertEqual(carried["classification"], "LOSSY", name)

    def test_the_binding_catalog_slice_is_carried_when_present_and_absence_is_measured(self) -> None:
        entries = {entry["id"]: entry for entry in pinned_catalog()["entries"]}
        can_id, lin_id = STACK.CATALOG_IDS["CAN FD"], STACK.CATALOG_IDS["LIN"]
        self.assertIn(can_id, entries)
        self.assertNotIn(lin_id, entries, "the module's measured-absence claim is now false")
        carried = segment(self.report, CAN_FRONT)["binding_catalog"]
        for field in ("id", "layer", "state", "evidence_basis", "profile", "scope"):
            self.assertEqual(carried[field], entries[can_id][field], field)
        self.assertIsNone(segment(self.report, LIN_SEG)["binding_catalog"])

    def test_the_profile_admission_is_the_intersection_of_the_document_and_the_row(self) -> None:
        """Both CAN FD segments are admitted because their profiles meet; the LIN document has none."""
        for name in (CAN_FRONT, CAN_REAR):
            row = segment(self.report, name)
            declared = pinned_doc(row["pin"]).get("profiles") or []
            applicable = pinned_rows()[row["target"]]["applicable_profiles"]
            self.assertEqual(row["contract"]["profiles"], sorted(declared), name)
            self.assertEqual(row["contract"]["applicable_profiles"], sorted(applicable), name)
            self.assertEqual(row["contract"]["admitted_under"],
                             sorted(set(declared) & set(applicable)), name)
            self.assertTrue(row["contract"]["admitted_under"], name)
        lin = segment(self.report, LIN_SEG)
        self.assertEqual(lin["contract"]["admitted_under"], [])
        self.assertFalse(lin["admitted"])

    def test_the_placement_leg_is_carried_whole_so_its_refusals_cannot_be_lost(self) -> None:
        placement = ZP.review(REF["deployment"])
        architecture = self.report["architecture"]
        self.assertEqual(architecture["refusals"], placement["refusals"])
        self.assertEqual(architecture["placements"], placement["placements"])
        self.assertEqual(architecture["external_dependencies"], placement["external_dependencies"])
        self.assertEqual(architecture["register_defects"], placement["register_defects"])
        self.assertEqual(architecture["coverage"], placement["coverage"])
        self.assertEqual(architecture["classes"], len(SDV.by_id()))
        self.assertEqual(architecture["substrates"], list(SDV.SUBSTRATES))
        self.assertEqual(self.report["totals"]["placed_components"], len(placed(self.report)))
        self.assertEqual(self.report["totals"]["external_dependencies"],
                         len(placement["external_dependencies"]))

    def test_the_zone_path_and_class_of_a_link_come_from_the_placement_that_placed_it(self) -> None:
        link = REF["segments"][0]["links"][0]
        by_component = {row["component"]: row for row in self.report["architecture"]["placements"]}
        leg = segment(self.report, CAN_FRONT)["members"][0]
        self.assertEqual(leg["component"], link["component"])
        self.assertEqual(leg["class"], by_component[link["component"]]["class"])
        self.assertEqual(leg["zone_path"][0], link["component"])
        parent = by_component[link["component"]]["inside"]
        self.assertEqual(leg["zone_path"][1:], [parent] if parent in by_component else [],
                         leg["zone_path"])

    def test_the_published_projection_cases_for_both_targets_reproduce_without_disagreement(self) -> None:
        replay = self.report["upstream_case_replay"]
        self.assertEqual(sorted(replay), sorted(AB.TARGETS))
        for target, result in replay.items():
            self.assertEqual(result["disagreements"], [], target)
            self.assertEqual(result["agreements"], len(AB.projection_cases(target)), target)

    def test_the_requirement_ids_are_echoed_and_distinct(self) -> None:
        cited = self.report["requirement_ids"]
        self.assertEqual(cited, [str(name) for name in REF["requirement_ids"]])
        self.assertEqual(len(cited), len(set(cited)))


class VerdictCapTests(unittest.TestCase):
    def test_a_graded_report_grants_no_qualification_cutover_or_acceptance(self) -> None:
        report = STACK.review()
        self.assertEqual(report["stack_qualified"], "NOT_QUALIFIED")
        self.assertEqual(report["projection_qualified"], "NOT_QUALIFIED")
        self.assertEqual(report["consumer_cutover"], "NOT_AUTHORIZED")
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["granting"], [])
        self.assertEqual(report["coverage"]["claim"], "DECLARED_ONLY")
        self.assertFalse(report["coverage"]["supported"])
        self.assertFalse(report["coverage"]["exercised"])
        self.assertTrue(report["coverage"]["limit"].strip())

    def test_the_limits_are_written_prose_and_none_of_them_is_empty(self) -> None:
        limits = STACK.review()["limits"]
        self.assertTrue(limits)
        for key, text in limits.items():
            self.assertIsInstance(text, str, key)
            self.assertTrue(text.strip(), f"{key} states no limit")
        self.assertEqual(len(set(limits.values())), len(limits), "two limits carry identical prose")

    def test_a_declaration_that_admits_every_segment_still_grants_nothing(self) -> None:
        """The caps are not a function of the refusal count; an all-clean stack grants no more."""
        report = STACK.review(mutate(segments=[copy.deepcopy(REF["segments"][0]),
                                               copy.deepcopy(REF["segments"][1])]))
        self.assertEqual(report["refusals"], [], report["refusals"])
        self.assertEqual(report["totals"]["refused"], 0)
        self.assertEqual(admitted_ids(report), [CAN_FRONT, CAN_REAR])
        self.assertTrue(report["coverage"]["wire_verified_offline"])
        self.assertEqual(report["stack_qualified"], "NOT_QUALIFIED")
        self.assertEqual(report["projection_qualified"], "NOT_QUALIFIED")
        self.assertEqual(report["consumer_cutover"], "NOT_AUTHORIZED")
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["granting"], [])
        self.assertEqual(report["coverage"]["claim"], "DECLARED_ONLY")
        for key, text in report["limits"].items():
            self.assertTrue(text.strip(), key)
        self.assertIn("NOT_QUALIFIED", STACK.render(report))
        self.assertNotIn("REFUSED", STACK.render(report))

    def test_no_segment_of_a_refused_stack_reports_itself_admitted(self) -> None:
        report = STACK.review()
        for row in report["segments"]:
            self.assertEqual(row["admitted"],
                             not row["refusals"] and not row["projection_refusals"], row["segment_id"])
        aggregated = sum(len(lines(report, row["segment_id"])) for row in report["segments"])
        self.assertEqual(len(report["refusals"]), aggregated)
        for line in report["refusals"]:
            self.assertTrue(line.startswith(f"{LIN_SEG}: "), line)

    def test_the_aggregate_never_repeats_a_location_it_already_carries(self) -> None:
        """A doubled root is the noise the actionable pattern exists to remove, so it is pinned absent.

        Every site in `_segment` roots its own text, and `_member_leg` roots at the pinned contract
        path, so the aggregate must add a root only where none is present. Unconditional prefixing
        reads `lin-cabin-temperature: lin-cabin-temperature: …` to the engineer who has to act on it.
        """
        report = STACK.review()
        self.assertTrue(report["refusals"], "no refusal to read; the control is vacuous")
        for line in report["refusals"]:
            root = line.split(":", 1)[0]
            self.assertNotIn(f"{root}: ", line[len(root) + 2:],
                             "the aggregate named one location twice: " + line)


class RefusalLegTests(unittest.TestCase):
    """Each guard is exercised by violating exactly its own condition, and nothing else."""

    def setUp(self) -> None:
        self.report = STACK.review()

    def test_a_link_naming_an_undeclared_member_is_refused_naming_what_is_declared(self) -> None:
        absent = "yaw"
        declared = sorted(pinned_doc(SPEED_PIN)["members"])
        self.assertNotIn(absent, declared)
        report = STACK.review(edit_link(0, signal=absent))
        line = only_line(report, CAN_FRONT, "declares no such member")
        self.assertTrue(line.startswith(f"{SPEED_PIN}.members.{absent}:"), line)
        self.assertIn(str(declared), line)
        # The composition prefixes every refusal with its segment, so a reader can place it.
        self.assertIn(f"{CAN_FRONT}: {line}", report["refusals"])
        self.assertFalse(segment(report, CAN_FRONT)["admitted"])
        self.assertFalse(segment(report, CAN_FRONT)["members"][0]["leg_clean"])
        # Positive control on the same pin: the sibling segment that names a declared member passes.
        self.assertIn(CAN_REAR, admitted_ids(report))

    def test_a_member_whose_kind_the_row_cannot_project_is_refused_in_the_rows_own_words(self) -> None:
        """The LIN row's declared source is a property; the same stream member is legal on CAN FD."""
        member = pinned_doc(SPEED_PIN)["members"][SIGNAL]
        row = pinned_rows()["LIN"]
        self.assertNotIn(member["kind"], STACK.SOURCE_KINDS["LIN"])
        self.assertIn(member["kind"], STACK.SOURCE_KINDS["CAN FD"])
        self.assertEqual(STACK.SOURCE_KINDS["LIN"], (row["source"],))
        self.assertEqual(sorted(STACK.SOURCE_KINDS), sorted(AB.TARGETS))
        report = STACK.review(reproject(2, SPEED_PIN, SIGNAL))
        line = only_line(report, LIN_SEG, "is not a source the")
        self.assertIn(f"{SPEED_PIN}.members.{SIGNAL}.kind:", line)
        self.assertIn(repr(member["kind"]), line)
        self.assertIn(row["source"], line)
        self.assertIn(str(list(STACK.SOURCE_KINDS["LIN"])), line)
        # The width and range legs stayed clean, so the refusal is about the kind and nothing else.
        self.assertFalse(any("names no fixed-width" in text for text in lines(report, LIN_SEG)))
        self.assertFalse(any("outside the range" in text for text in lines(report, LIN_SEG)))
        self.assertFalse(any("publishes no admission" in text for text in lines(report, LIN_SEG)))

    def test_a_width_that_disagrees_with_the_contract_type_is_refused_naming_both(self) -> None:
        member = member_of(SPEED_PIN, SIGNAL)
        width = integer_width(member["type"])
        self.assertIsNotNone(width, "the pinned member no longer names a fixed-width integer type")
        wrong = width - 8 if width > 8 else width + 8
        report = STACK.review(edit_link(0, bit_width=wrong))
        line = only_line(report, CAN_FRONT, "but the contract declares")
        self.assertIn(f"allocates {wrong} bits", line)
        self.assertIn(repr(member["type"]), line)
        self.assertIn(f"at {width} bits", line)
        self.assertFalse(segment(report, CAN_FRONT)["admitted"])
        # Positive control: the width the type names allocates cleanly.
        self.assertIn(CAN_FRONT, admitted_ids(STACK.review(edit_link(0, bit_width=width))))

    def test_a_type_that_names_no_integer_width_is_refused_rather_than_guessed(self) -> None:
        pin = next(p for p in authority()["executed_paths"] if p.endswith(".yaml") and any(
            m.get("kind") in STACK.SOURCE_KINDS["CAN FD"] and integer_width(m.get("type")) is None
            and m.get("type") for m in (safe_doc(p).get("members") or {}).values()))
        signal = next(k for k, m in pinned_doc(pin)["members"].items()
                      if m.get("kind") in STACK.SOURCE_KINDS["CAN FD"]
                      and integer_width(m.get("type")) is None and m.get("type"))
        report = STACK.review(reproject(0, pin, signal))
        line = only_line(report, CAN_FRONT, "names no fixed-width OAIF integer type")
        self.assertIn(f"{pin}.members.{signal}.type:", line)
        self.assertIn(repr(pinned_doc(pin)["members"][signal]["type"]), line)
        self.assertIsNone(segment(report, CAN_FRONT)["members"][0]["width_from_type"])
        self.assertFalse(segment(report, CAN_FRONT)["admitted"])
        # The reference LIN refusal is the same guard on the same bytes: float32 names no width.
        self.assertIn("names no fixed-width OAIF integer type", " ".join(self.report["refusals"]))

    def test_a_value_above_or_below_the_declared_range_is_refused(self) -> None:
        low, high = range_of(member_of(SPEED_PIN, SIGNAL))
        above = STACK.review(edit_link(0, value=high + 1))
        line = only_line(above, CAN_FRONT, "is outside the range the contract declares")
        self.assertIn(f"{high + 1} is outside", line)
        self.assertIn(f"({low}..{high}", line)
        below = STACK.review(edit_link(0, value=low - 1))
        self.assertTrue(any("is outside the range" in text for text in lines(below, CAN_FRONT)),
                        lines(below, CAN_FRONT))
        # Boundary control: the endpoint itself is inside the range the document declares.
        self.assertIn(CAN_FRONT, admitted_ids(STACK.review(edit_link(0, value=high))))

    def test_a_signed_member_whose_range_dips_below_zero_is_refused_not_wrapped(self) -> None:
        """`pack` places unsigned bits, so the negative half of a signed range is not representable."""
        pin = next(p for p in authority()["executed_paths"] if p.endswith(".yaml") and any(
            m.get("kind") in STACK.SOURCE_KINDS["CAN FD"]
            and str(m.get("type", "")).startswith("int")
            and (range_of(m) or (0, 0))[0] < 0 for m in (safe_doc(p).get("members") or {}).values()))
        signal = next(k for k, m in pinned_doc(pin)["members"].items()
                      if m.get("kind") in STACK.SOURCE_KINDS["CAN FD"]
                      and str(m.get("type", "")).startswith("int") and (range_of(m) or (0, 0))[0] < 0)
        member = pinned_doc(pin)["members"][signal]
        report = STACK.review(reproject(0, pin, signal))
        line = only_line(report, CAN_FRONT, "places unsigned bits")
        self.assertIn(repr(member["type"]), line)
        self.assertIn(str(range_of(member)[0]), line)
        self.assertFalse(segment(report, CAN_FRONT)["admitted"])
        self.assertNotIn(CAN_FRONT, admitted_ids(report))

    def test_a_component_the_zonal_review_did_not_place_is_refused(self) -> None:
        ghost = sorted(placed(self.report))[0] + "_absent"
        self.assertNotIn(ghost, placed(self.report))
        report = STACK.review(edit_link(0, component=ghost))
        line = only_line(report, CAN_FRONT, "is not placed by the zonal review")
        self.assertIn(repr(ghost), line)
        self.assertIn(f"{CAN_FRONT}.{SIGNAL}:", line)
        row = segment(report, CAN_FRONT)
        self.assertFalse(row["admitted"])
        self.assertIsNone(row["wire"], "an unplaced component still built a frame")
        self.assertEqual(len(row["members"]), 1)
        for field in ("component", "zone_path", "class"):
            self.assertNotIn(field, row["members"][0],
                             f"the unplaced component was still carried into the frame as {field}")

    def test_a_profile_set_the_row_does_not_apply_is_refused_on_both_buses(self) -> None:
        can_profiles = set(pinned_rows()["CAN FD"]["applicable_profiles"])
        pin = next(p for p in authority()["executed_paths"] if p.endswith(".yaml")
                   and safe_doc(p).get("profiles")
                   and not set(safe_doc(p)["profiles"]) & can_profiles
                   and any(m.get("kind") in STACK.SOURCE_KINDS["CAN FD"]
                           and integer_width(m.get("type"))
                           for m in (safe_doc(p).get("members") or {}).values()))
        signal = next(k for k, m in pinned_doc(pin)["members"].items()
                      if m.get("kind") in STACK.SOURCE_KINDS["CAN FD"] and integer_width(m.get("type")))
        report = STACK.review(reproject(0, pin, signal))
        line = only_line(report, CAN_FRONT, "publishes no admission for this segment")
        self.assertIn(str(sorted(can_profiles)), line)
        self.assertIn(str(sorted(pinned_doc(pin)["profiles"])), line)
        self.assertEqual(len(lines(report, CAN_FRONT)), 1, lines(report, CAN_FRONT))
        # The reference LIN segment refuses the same rule against a document declaring no profiles.
        lin = only_line(self.report, LIN_SEG, "publishes no admission for this segment")
        self.assertIn(str(sorted(pinned_rows()["LIN"]["applicable_profiles"])), lin)

    def test_a_segment_with_no_links_is_refused_as_projecting_nothing(self) -> None:
        report = STACK.review(edit_segment(0, links=[]))
        line = only_line(report, CAN_FRONT, "no links projects nothing")
        self.assertTrue(line.startswith(f"{CAN_FRONT}: "), line)
        row = segment(report, CAN_FRONT)
        self.assertFalse(row["admitted"])
        self.assertIsNone(row["wire"])
        self.assertEqual(row["members"], [])
        self.assertNotIn(CAN_FRONT, report["cell_occupancy"],
                         "an unbuilt frame still claimed cells in the occupancy table")

    def test_a_target_with_no_pinned_row_raises_instead_of_defaulting(self) -> None:
        absent = next(target for target in ("DDS", "SOME/IP", "MQTT") if target not in AB.TARGETS)
        with self.assertRaises(CorpusError) as caught:
            STACK.review(edit_segment(0, target=absent))
        self.assertIn(absent, str(caught.exception))
        self.assertIn(str(sorted(AB.TARGETS)), str(caught.exception))

    def test_an_intransmissible_payload_is_a_projection_refusal_that_reaches_the_report(self) -> None:
        """Legal per the row's own ceiling, untransmissible per the ABI: the narrower document wins."""
        ceiling = pinned_rows()["CAN FD"]["metadata_schema"]["properties"]["payload_bytes"]["maximum"]
        size = next(n for n in range(9, ceiling + 1) if n not in AB.CAN_FD_DLC_LENGTHS)
        report = STACK.review(edit_segment(0, payload_bytes=size))
        row = segment(report, CAN_FRONT)
        self.assertEqual(row["refusals"], [], row["refusals"])
        self.assertEqual(len(row["projection_refusals"]), 1, row["projection_refusals"])
        self.assertIn("payload_bytes", row["projection_refusals"][0])
        self.assertFalse(row["admitted"])
        self.assertIsNone(row["wire"]["round_trip"])
        self.assertTrue(row["wire"]["computed_while_refused"])
        self.assertIn(f"{CAN_FRONT}: {row['projection_refusals'][0]}", report["refusals"])

    def test_two_links_naming_one_member_are_refused_by_the_projection_leg(self) -> None:
        link = REF["segments"][0]["links"][0]
        twin = dict(link, start_bit=link["start_bit"] + link["bit_width"])
        report = STACK.review(edit_segment(0, links=[dict(link), twin]))
        row = segment(report, CAN_FRONT)
        self.assertEqual(row["refusals"], [], row["refusals"])
        self.assertTrue(row["projection_refusals"], row)
        self.assertFalse(row["admitted"])
        self.assertIn(f"{CAN_FRONT}: {row['projection_refusals'][0]}", report["refusals"])
        self.assertNotIn(CAN_FRONT, admitted_ids(report))


class DeclarationFieldSetTests(unittest.TestCase):
    def test_the_module_accepts_exactly_the_field_sets_it_declares(self) -> None:
        self.assertEqual(set(REF), STACK.STACK_FIELDS)
        self.assertTrue(STACK.SEGMENT_FIELDS and STACK.LINK_FIELDS)
        for row in REF["segments"]:
            self.assertEqual(set(row), STACK.SEGMENT_FIELDS, row["segment_id"])
            for link in row["links"]:
                self.assertEqual(set(link), STACK.LINK_FIELDS, row["segment_id"])

    def test_an_extra_key_on_the_declaration_is_refused_naming_the_key(self) -> None:
        intruder = "grants_qualification"
        self.assertNotIn(intruder, REF)
        with self.assertRaises(CorpusError) as caught:
            STACK.review(mutate(**{intruder: True}))
        self.assertIn(intruder, str(caught.exception))
        self.assertIn(str(sorted(STACK.STACK_FIELDS)), str(caught.exception))

    def test_a_missing_key_on_the_declaration_is_refused_naming_the_key(self) -> None:
        for absent in sorted(STACK.STACK_FIELDS):
            declaration = mutate()
            del declaration[absent]
            with self.assertRaises(CorpusError) as caught:
                STACK.review(declaration)
            self.assertIn(absent, str(caught.exception))
            self.assertIn(str(sorted(STACK.STACK_FIELDS)), str(caught.exception))

    def test_a_non_mapping_declaration_is_refused_without_being_indexed(self) -> None:
        with self.assertRaises(CorpusError) as caught:
            STACK.review([str(item) for item in REF])
        self.assertIn(str(sorted(STACK.STACK_FIELDS)), str(caught.exception))

    def test_a_segment_with_unknown_or_missing_fields_is_refused_naming_them(self) -> None:
        with self.assertRaises(CorpusError) as caught:
            STACK.review(edit_segment(1, qualified=True))
        self.assertIn("qualified", str(caught.exception))
        self.assertIn(str(sorted(STACK.SEGMENT_FIELDS)), str(caught.exception))
        for absent in sorted(STACK.SEGMENT_FIELDS):
            declaration = edit_segment(1)
            del declaration["segments"][1][absent]
            with self.assertRaises(CorpusError) as caught:
                STACK.review(declaration)
            self.assertIn(absent, str(caught.exception))

    def test_a_link_with_unknown_or_missing_fields_is_refused_naming_them(self) -> None:
        with self.assertRaises(CorpusError) as caught:
            STACK.review(edit_link(1, byte_order="big"))
        self.assertIn("byte_order", str(caught.exception))
        self.assertIn(str(sorted(STACK.LINK_FIELDS)), str(caught.exception))
        for absent in sorted(STACK.LINK_FIELDS):
            declaration = edit_link(1)
            del declaration["segments"][1]["links"][0][absent]
            with self.assertRaises(CorpusError) as caught:
                STACK.review(declaration)
            self.assertIn(absent, str(caught.exception))

    def test_a_declaration_naming_another_schema_is_refused(self) -> None:
        other = STACK.SCHEMA + ".2"
        with self.assertRaises(CorpusError) as caught:
            STACK.review(mutate(schema=other))
        self.assertIn(other, str(caught.exception))

    def test_a_requirement_cited_twice_is_refused_before_any_review_runs(self) -> None:
        cited = REF["requirement_ids"]
        self.assertEqual(len(cited), len(set(cited)))
        with self.assertRaises(Refusal) as caught:
            STACK.review(mutate(requirement_ids=[cited[0], cited[0]] + list(cited[1:])))
        self.assertIn("requirement_ids", str(caught.exception))
        self.assertIn("cites a requirement twice", str(caught.exception))
        self.assertIn(STACK.SCHEMA, str(caught.exception))
        self.assertEqual(STACK.review(mutate())["requirement_ids"], [str(x) for x in cited])


class PinnedSourceGuardTests(unittest.TestCase):
    def test_the_catalog_format_the_module_checks_is_the_one_the_bytes_carry(self) -> None:
        catalog = pinned_catalog()
        self.assertEqual(catalog["format"], STACK.CATALOG_FORMAT)
        self.assertEqual(sorted(STACK.catalog_rows()), sorted(row["id"] for row in catalog["entries"]))
        self.assertEqual(sorted(STACK.CATALOG_IDS), sorted(AB.TARGETS))

    def test_a_catalog_of_any_other_format_is_refused_rather_than_read(self) -> None:
        """Rebuilt in memory only: nothing here writes to the repo or to the vendored bytes."""
        real = STACK.source_text
        forged = json.dumps({"format": "oaif.binding-catalog/3.0.0",
                             "entries": pinned_catalog()["entries"]})

        def patched(path):
            return forged if path == "bindings/catalog.json" else real(path)

        with mock.patch.object(STACK, "source_text", patched):
            with self.assertRaises(CorpusError) as caught:
                STACK.catalog_rows()
        self.assertIn("bindings/catalog.json", str(caught.exception))
        self.assertIn(STACK.CATALOG_FORMAT, str(caught.exception))
        self.assertIn("oaif.binding-catalog/3.0.0", str(caught.exception))
        # Positive control, in the same test: the real bytes still load.
        self.assertEqual(sorted(STACK.catalog_rows()),
                         sorted(row["id"] for row in pinned_catalog()["entries"]))

    def test_a_pin_the_pinned_release_does_not_publish_is_refused(self) -> None:
        paths = authority()["executed_paths"]
        unheld = "examples/never_published.yaml"
        self.assertNotIn(unheld, paths)
        self.assertNotIn(unheld, [row["pin"] for row in REF["segments"]])
        with self.assertRaises(Refusal) as caught:
            STACK.contract_document(unheld)
        self.assertIn(unheld, str(caught.exception))
        self.assertIn("executed_paths", str(caught.exception))
        with self.assertRaises(Refusal):
            STACK.review(edit_segment(0, pin=unheld))
        for pin in {row["pin"] for row in REF["segments"]}:
            self.assertIn(pin, paths, pin)

    def test_a_pinned_document_whose_format_disagrees_with_the_release_is_refused(self) -> None:
        release = authority()["format"]
        off_format = next(p for p in authority()["executed_paths"]
                          if "members" in safe_doc(p) and safe_doc(p).get("format") != release)
        self.assertNotIn(off_format, [row["pin"] for row in REF["segments"]])
        with self.assertRaises(CorpusError) as caught:
            STACK.contract_document(off_format)
        text = str(caught.exception)
        self.assertIn(off_format, text)
        self.assertIn(release, text)
        self.assertIn(safe_doc(off_format)["format"], text)

    def test_a_pinned_path_that_declares_no_members_is_refused_as_no_instance_document(self) -> None:
        memberless = next(p for p in authority()["executed_paths"]
                          if safe_doc(p) and "members" not in safe_doc(p))
        with self.assertRaises(CorpusError) as caught:
            STACK.contract_document(memberless)
        self.assertIn("members", str(caught.exception))
        self.assertIn(memberless, str(caught.exception))
        for pin in {row["pin"] for row in REF["segments"]}:
            self.assertIn("members", STACK.contract_document(pin), pin)

    def test_both_readers_reach_the_same_contract_facts_for_two_serialisations_of_one_document(self) -> None:
        """`.json` and `.yaml` siblings must agree, or the module's reader selection is unexamined."""
        paths = authority()["executed_paths"]
        pairs = [(pin, pin[:-5] + ".yaml") for pin in sorted(paths)
                 if pin.endswith(".json") and pin[:-5] + ".yaml" in paths]
        self.assertTrue(pairs, "no sibling pair among the pinned paths to compare")
        compared = 0
        for json_pin, yaml_pin in pairs:
            try:
                both = [STACK.contract_document(pin) for pin in (json_pin, yaml_pin)]
            except (CorpusError, ValueError):
                continue
            if all(isinstance(doc, dict) and "members" in doc for doc in both):
                self.assertEqual(both[0]["members"], both[1]["members"], (json_pin, yaml_pin))
                compared += 1
        self.assertGreater(compared, 0, "every sibling pair was skipped")


class ClausePostureTests(unittest.TestCase):
    def test_every_clause_reports_the_mode_the_pinned_enforcement_record_states(self) -> None:
        modes = json.loads(source_text("governance/enforcement.json"))
        posture = STACK.clause_posture()
        self.assertEqual(sorted(posture), sorted(STACK.CLAUSES))
        for clause in STACK.CLAUSES:
            self.assertIn(clause, modes, clause)
            self.assertEqual(posture[clause], modes[clause], clause)
        self.assertEqual(STACK.review()["clause_modes"], posture)

    def test_a_clause_the_pinned_record_does_not_name_is_a_refusal_not_a_default(self) -> None:
        real = STACK.source_text
        dropped = [STACK.CLAUSES[0], STACK.CLAUSES[-1]]
        truncated = {key: value for key, value in
                     json.loads(real("governance/enforcement.json")).items()
                     if key not in dropped}

        def patched(path):
            return json.dumps(truncated) if path == "governance/enforcement.json" else real(path)

        with mock.patch.object(STACK, "source_text", patched):
            with self.assertRaises(Refusal) as caught:
                STACK.clause_posture()
        text = str(caught.exception)
        self.assertIn("governance/enforcement.json", text)
        for clause in dropped:
            self.assertIn(clause, text)
        self.assertIn(str(list(STACK.CLAUSES)), text)
        # Positive control: unpatched, the same call reports every mode.
        self.assertEqual(sorted(STACK.clause_posture()), sorted(STACK.CLAUSES))


class RenderedReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.report = STACK.review()
        self.text = STACK.render(self.report)

    def test_the_rendering_names_the_stack_and_the_release_it_was_graded_against(self) -> None:
        self.assertIn(f"automotive stack {self.report['stack_id']}", self.text)
        contract = self.report["contract"]
        self.assertIn(f"contract {contract['release']} / {contract['format']}", self.text)
        # The rendering abbreviates the two identity digests, so the prefix is what a reader sees.
        self.assertIn(contract["source_commit"][:9], self.text)
        self.assertIn(contract["source_tree"][:9], self.text)
        self.assertIn(f"{contract['pinned_paths']} pinned paths", self.text)

    def test_both_admitted_frames_and_the_refused_one_appear_with_their_state(self) -> None:
        for index, name in ((0, CAN_FRONT), (1, CAN_REAR)):
            row = segment(self.report, name)
            self.assertIn(f"ADMITTED {name} [{row['target']}]", self.text)
            self.assertIn(row["wire"]["payload_hex"], self.text)
            self.assertEqual(self.text.count(f"ADMITTED {name}"), 1, name)
        lin = segment(self.report, LIN_SEG)
        self.assertIn(f"REFUSED {LIN_SEG} [{lin['target']}]", self.text)
        self.assertIn(lin["wire"]["payload_hex"], self.text,
                      "a refused segment's computed frame vanished from the rendering")

    def test_no_refusal_is_silently_dropped_from_the_rendering(self) -> None:
        rendered = [line for line in self.text.splitlines() if line.strip().startswith("refuse:")]
        expected = lines(self.report, LIN_SEG)
        self.assertEqual(len(rendered), len(expected), rendered)
        for line in expected:
            self.assertIn(f"refuse: {line}", self.text)
        # A mutation that adds a refusal adds a rendered line, in the right place.
        ghost = sorted(placed(self.report))[0] + "_absent"
        mutated = STACK.review(edit_link(0, component=ghost))
        rendered_mutated = [line for line in STACK.render(mutated).splitlines()
                            if line.strip().startswith("refuse:")]
        self.assertEqual(len(rendered_mutated), len(expected) + 1, rendered_mutated)

    def test_the_verdict_line_carries_every_cap_and_no_qualification(self) -> None:
        self.assertIn(f"verdict: {self.report['stack_qualified']}, cutover "
                      f"{self.report['consumer_cutover']}, acceptance {self.report['acceptance']}",
                      self.text)
        self.assertIn(self.report["coverage"]["limit"], self.text)
        for clause, mode in self.report["clause_modes"].items():
            self.assertIn(f"clause {clause}", self.text)
            self.assertIn(mode, self.text)
        for target in AB.TARGETS:
            self.assertIn(f"replay {target}", self.text)
        self.assertNotIn("verdict: QUALIFIED", self.text)
        self.assertNotIn("cutover AUTHORIZED", self.text)
        self.assertNotIn("acceptance RUN", self.text)

    def test_the_abi_line_is_rendered_for_a_decoded_frame_and_only_for_a_decoded_frame(self) -> None:
        trip = segment(self.report, CAN_FRONT)["wire"]["round_trip"]
        self.assertIn(f"decoded id=0x{trip['identifier']:X}", self.text)
        self.assertIn(str(trip["raw_octets"]), self.text)
        ceiling = pinned_rows()["CAN FD"]["metadata_schema"]["properties"]["payload_bytes"]["maximum"]
        size = next(n for n in range(9, ceiling + 1) if n not in AB.CAN_FD_DLC_LENGTHS)
        blocked = STACK.review(edit_segment(0, payload_bytes=size))
        blocked_text = STACK.render(blocked)
        self.assertIn(f"REFUSED {CAN_FRONT}", blocked_text)
        self.assertNotIn(f"ADMITTED {CAN_FRONT}", blocked_text)
        self.assertEqual(len([line for line in blocked_text.splitlines()
                              if line.strip().startswith("refuse:")]),
                         len(lines(blocked, CAN_FRONT)) + len(lines(blocked, LIN_SEG)))


if __name__ == "__main__":
    unittest.main()
