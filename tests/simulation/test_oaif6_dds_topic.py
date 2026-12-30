# SPDX-License-Identifier: Apache-2.0
"""Byte-pinned, authority-bound tests for the Edition 6 ``DDS`` CDR (XCDR v1) topic codec.

Every expectation below is written from the CDR field-layout arithmetic and from what the pinned Edition 6
register states for the tuple ``(DDS, OMG DDS 1.4, /vehicle/speed)``, not read back out of the encoder --
so the codec is pinned rather than merely self-consistent. The row's own fields (member ``stream``,
datatype ``uint16``, unit ``1``, meaning ``sample``, loss ``acknowledgement``, mandatory ``meaning``) are
read at test time through the same seam the codec uses, which is what makes the register-deletion control
below meaningful: an expectation that came from a hand-copied table would still pass against a register
that no longer carries the row.

What a pass here does NOT establish. There is no DDS daemon, domain, participant, RTPS peer, broker,
multicast group or network socket in this file; the codec itself contains no socket of any kind, and
:class:`NoSubstrateTests` asserts that rather than trusting it. Discovery and delivery are NOT RUN, DDS
target behaviour is NOT_ESTABLISHED, native OMG DDS protocol support is NOT_CONFERRED, and every octet was
observed on NONE_SYNTHETIC_INPUT_NOT_OBSERVED_ON_ANY_TARGET. The opt-in Cyclone DDS fixture
(:mod:`engineering.simulation.communication_dds`) is not imported here and is not exercised by anything in
this suite. LANGUAGE.md:46 and README.md:19 stay undischarged.
"""
import json
import types
import unittest

from engineering.integration.oaif import edition6_interop_ledger as ledger_module
from engineering.integration.oaif.edition6_interop_ledger import InteropRefusal, catalogue_rows, load_ledger
from engineering.simulation import oaif6_binding_seam as seam
from engineering.simulation import oaif6_dds_topic as dds
# The interoperability ledger gate owns the ceiling predicate this row will be graded by. It is imported
# here so the citation is proved against the gate's own helpers instead of against a paraphrase of them.
import tests.test_oaif6_interop_ledger as census

# The codec resolves its tuple through this seam, and the seam reaches the ledger as a bound authority
# rather than a static ``simulation -> integration`` import: docs/architecture/package-layering.json
# documents exactly eight such statements and a lane may not republish a generated register. The authority
# handed over is the real ledger module, so every row, obligation set and unit law below is the register's
# own reading and not a table this file remembers. Same shape as tests/simulation/test_oaif6_amqp_frames.py:37.
seam.bind_ledger_authority(ledger_module)

ROW_ID = dds.ROW_ID
#: The tuple, read from the register rather than restated: a lane that hardcodes its own triple is a lane
#: whose tests pass after the authority changes.
LEDGER_ROW = [row for row in load_ledger()["rows"] if row.get("id") == ROW_ID]
AUTHORITY_ROW = dict(catalogue_rows()[tuple(LEDGER_ROW[0][k] for k in ("target", "edition", "selector"))])
#: A triple the pinned register does not declare, so the refusal is about the authority, not the spelling.
ABSENT_TUPLE = ("DDS", "OMG DDS 1.4", "/vehicle/not_in_any_register")
HEADER = b"\x00\x01\x00\x00"


def registered_tuple():
    """The (target, edition, selector) the ledger states for this row, or the test says it moved."""
    assert len(LEDGER_ROW) == 1, f"the ledger carries {len(LEDGER_ROW)} rows named {ROW_ID}"
    row = LEDGER_ROW[0]
    return (row["target"], row["edition"], row["selector"])


def refusal(call, *args, **kwargs):
    """Run a call that must refuse and hand back the refusal object, naming anything that returned."""
    try:
        value = call(*args, **kwargs)
    except (dds.DdsTopicRefusal, seam.SeamRefusal, InteropRefusal) as caught:
        return caught
    raise AssertionError(f"{call.__name__} returned {value!r} instead of refusing")


def shim_authority(*, drop_row_id=False, drop_tuple=False, authority_over=None, ledger_over=None):
    """A bound authority whose register copy is bent one way, for the controls that must go red."""
    catalogue = {key: dict(row) for key, row in ledger_module.catalogue_rows().items()}
    if drop_tuple:
        catalogue.pop(registered_tuple(), None)
    if authority_over:
        key = registered_tuple()
        if key in catalogue:
            catalogue[key].update(authority_over)
    record = json.loads(json.dumps(ledger_module.load_ledger()))
    if drop_row_id:
        record["rows"] = [row for row in record["rows"] if row.get("id") != ROW_ID]
    if ledger_over:
        for row in record["rows"]:
            if row.get("id") == ROW_ID:
                row.update(ledger_over)

    def _catalogue_rows():
        return catalogue

    def _load_ledger():
        return record

    return types.SimpleNamespace(
        catalogue_rows=_catalogue_rows, bundle_mapping_rows=ledger_module.bundle_mapping_rows,
        load_ledger=_load_ledger, require_admitted=ledger_module.require_admitted,
        assert_no_mandatory_loss=ledger_module.assert_no_mandatory_loss,
        conversion_factor=ledger_module.conversion_factor, InteropRefusal=ledger_module.InteropRefusal)


class AuthorityBindingTests(unittest.TestCase):
    def setUp(self):
        # Establish the state these three cases are about instead of inheriting it. The module-level bind at
        # import time is overwritten by any earlier suite in the same process, which made this class pass
        # alone and fail in the merged wave E battery; binding here turns `previous` below into a statement
        # about the seam's own return contract rather than about run order.
        seam.bind_ledger_authority(ledger_module)
        self.addCleanup(seam.bind_ledger_authority, ledger_module)

    def test_the_bound_authority_is_the_real_ledger_module(self):
        state = seam.authority_state()
        self.assertEqual(state["authority"], ledger_module.__name__)
        self.assertEqual(state["corpus"], ledger_module.CATALOGUE)
        self.assertEqual(dds.topic_descriptor()["authority"]["authority"], ledger_module.__name__)
        self.assertEqual(dds.topic_descriptor()["authority"]["native_protocol_support"], "NOT_CONFERRED")

    def test_an_unbound_seam_refuses_before_the_codec_reads_anything(self):
        # The refusal must be the codec's own named token, not a NoneType error escaping a missing global:
        # an unbound codec that fell back to a remembered row would be worse than one that stops.
        previous = seam.unbind_ledger_authority()
        self.addCleanup(seam.bind_ledger_authority, previous)
        self.assertIs(previous, ledger_module)
        cases = (("topic_descriptor", dds.topic_descriptor),
                 ("registered_tuple", dds.registered_tuple),
                 ("ledger_row_for_id", dds.ledger_row_for_id),
                 ("encode_speed_sample", lambda: dds.encode_speed_sample(1)),
                 ("read_sample", lambda: dds.read_sample(HEADER + b"\x00" * 40)),
                 ("decode_speed_stream", lambda: dds.decode_speed_stream(HEADER + b"\x00" * 40)))
        for label, call in cases:
            with self.subTest(call=label):
                caught = refusal(call)
                self.assertEqual(caught.reason, "AUTHORITY_UNBOUND", f"{label}: {caught}")
                self.assertIn("edition6_interop_ledger", str(caught))

    def test_the_tuple_the_codec_uses_is_the_registers_own(self):
        key = dds.registered_tuple()
        self.assertEqual(key, registered_tuple())
        self.assertIn(key, catalogue_rows())
        self.assertEqual(dds.tuple_row_for(*key), catalogue_rows()[key])


class RegisterResolutionTests(unittest.TestCase):
    def test_the_descriptor_carries_the_register_fields_verbatim(self):
        descriptor = dds.topic_descriptor()
        for name in ("target", "edition", "selector", "member", "datatype", "unit", "meaning"):
            self.assertEqual(descriptor[name], AUTHORITY_ROW[name], name)
        self.assertEqual(descriptor["direction"], LEDGER_ROW[0]["direction"])
        self.assertEqual(descriptor["declared_loss"], list(AUTHORITY_ROW["loss"]))
        self.assertEqual(descriptor["mandatory"], sorted(AUTHORITY_ROW["mandatory"]))

    def test_the_register_law_for_this_tuple_is_what_the_codec_assumes(self):
        # Not a restatement of the row: these are the properties the codec's refusals depend on, so if the
        # register ever changes them the codec must change too, and this test says so by name.
        self.assertEqual(AUTHORITY_ROW["member"], "stream")
        self.assertEqual(AUTHORITY_ROW["datatype"], "uint16")
        self.assertEqual(AUTHORITY_ROW["unit"], "1")
        self.assertEqual(AUTHORITY_ROW["loss"], ["acknowledgement"])
        self.assertEqual(AUTHORITY_ROW["mandatory"], ["meaning"])

    def test_the_unit_law_comes_from_the_authority_and_passes_the_value_unscaled(self):
        descriptor = dds.topic_descriptor()
        self.assertEqual(descriptor["unit_self_factor"], "1")
        self.assertEqual(dds.encode_speed_sample(4212)["unit_self_factor"], "1")

    def test_the_admission_verdict_is_the_ledgers_own_and_never_upgraded_here(self):
        admission = dds.topic_descriptor()["admission"]
        # Rewritten 2026-12-30 (interoperability wave E integration). `assertIn("admitted", ...)` plus
        # `assertIsInstance(..., bool)` could not fail, and the refusal arm was the only one that ever ran,
        # so this pinned nothing about the register once the wave E DDS row landed. The verdict is now
        # compared against the strongest row the committed ledger holds, in whichever state that is.
        key = dds.registered_tuple(dds.ROW_ID)
        rows = [row for row in ledger_module.load_ledger()["rows"]
                if (row["target"], row["edition"], row["selector"]) == key]
        self.assertTrue(rows, f"no ledger row carries {key}, so the comparison below is vacuous")
        best = max(rows, key=lambda row: ledger_module.tier_rank(row["evidence_tier"]))
        admits = ledger_module.tier_rank(best["evidence_tier"]) >= \
            ledger_module.tier_rank("METADATA_PROJECTION")
        self.assertEqual(admission["admitted"], admits)
        if admits:
            self.assertIsNone(admission["reason"])
            self.assertEqual(admission["row_id"], best["id"])
            self.assertEqual(admission["evidence_tier"], best["evidence_tier"])
        else:
            self.assertTrue(admission["reason"], "an unadmitted tuple must name the ledger's own reason")
        self.assertEqual(admission["native_protocol_support"], "NOT_CONFERRED")

    def test_an_unregistered_tuple_refuses_by_name(self):
        caught = refusal(dds.tuple_row_for, *ABSENT_TUPLE)
        self.assertEqual(caught.reason, "MAPPING_ROW_ABSENT")
        self.assertEqual(caught.seam_reason, "MAPPING_ROW_ABSENT")
        for text in ("mappings.json", repr(ABSENT_TUPLE)):
            self.assertIn(text, str(caught))


class DeletingTheRowFromTheRegisterTests(unittest.TestCase):
    """The register-deletion control: the codec's answer must flip with the authority, not be a constant."""

    def test_dropping_the_row_from_the_copy_makes_the_encoder_refuse(self):
        seam.bind_ledger_authority(shim_authority(drop_tuple=True))
        self.addCleanup(seam.bind_ledger_authority, ledger_module)
        self.assertNotIn(registered_tuple(), seam.catalogue_rows())
        for call, args in ((dds.encode_speed_sample, (4212,)), (dds.topic_descriptor, ()),
                           (dds.tuple_row_for, registered_tuple())):
            caught = refusal(call, *args)
            self.assertEqual(caught.reason, "MAPPING_ROW_ABSENT", f"{call.__name__}: {caught}")
        # The ledger copy still names the tuple, so the refusal is the *register* read and not a lookup
        # the codec never attempted: encoding is what stops, and it stops at the authority.
        self.assertEqual(dds.registered_tuple(), registered_tuple())
        # A tuple still in the same reduced register is still readable through the same code path, so the
        # refusal above tracks the register rather than the argument list.
        other = ("DDS-XTypes", "1.3", "Speed")
        self.assertEqual(seam.catalogue_row_for(*other)["member"], "property")
        self.assertEqual(refusal(dds.tuple_row_for, "AMQP", "1.0", "vehicle/nope").reason,
                         "MAPPING_ROW_ABSENT")

    def test_dropping_the_ledger_row_makes_the_id_read_refuse(self):
        seam.bind_ledger_authority(shim_authority(drop_row_id=True))
        self.addCleanup(seam.bind_ledger_authority, ledger_module)
        self.assertEqual(refusal(dds.ledger_row_for_id).reason, "LEDGER_ROW_AMBIGUOUS")
        self.assertEqual(refusal(dds.encode_speed_sample, 4212).reason, "LEDGER_ROW_AMBIGUOUS")
        self.assertIn("exactly one is required", str(refusal(dds.ledger_row_for_id)))

    def test_the_register_and_the_ledger_must_agree_before_a_wire_format_is_keyed(self):
        # The ledger copy disagrees with the pinned register on the unit: the codec refuses rather than
        # encoding against whichever copy it read first.
        seam.bind_ledger_authority(shim_authority(ledger_over={"unit": "km/h"}))
        self.addCleanup(seam.bind_ledger_authority, ledger_module)
        caught = refusal(dds.encode_speed_sample, 4212)
        self.assertEqual(caught.reason, "TYPE_DRIFTS_FROM_REGISTER")
        self.assertIn("unit", caught.detail)
        # Same shape for the meaning the row makes mandatory.
        seam.bind_ledger_authority(shim_authority(ledger_over={"meaning": "different"}))
        self.addCleanup(seam.bind_ledger_authority, ledger_module)
        self.assertIn("meaning", refusal(dds.topic_descriptor).detail)


class RegisterLawControlsTests(unittest.TestCase):
    """Bending one register field must change which refusal the codec names, proving it reads the row."""

    def _rebind(self, **over):
        seam.bind_ledger_authority(shim_authority(**over))
        self.addCleanup(seam.bind_ledger_authority, ledger_module)

    def test_a_non_stream_member_is_not_this_families_to_bind(self):
        self._rebind(authority_over={"member": "property"})
        self.assertEqual(refusal(dds.topic_descriptor).reason, "MEMBER_UNSUPPORTED")
        self.assertIn("stream", str(refusal(dds.topic_descriptor)))

    def test_a_datatype_this_codec_cannot_write_refuses_rather_than_widening(self):
        self._rebind(authority_over={"datatype": "float32"}, ledger_over={"datatype": "float32"})
        self.assertEqual(refusal(dds.topic_descriptor).reason, "DATATYPE_UNSUPPORTED")
        self.assertIn("uint16", str(refusal(dds.topic_descriptor)))

    def test_an_inbound_leg_refuses_because_only_the_outbound_leg_is_written(self):
        self._rebind(ledger_over={"direction": "in"})
        self.assertEqual(refusal(dds.topic_descriptor).reason, "DIRECTION_UNSUPPORTED")

    def test_a_deleting_register_copy_flips_the_encoding_answer_only_for_the_deleted_tuple(self):
        self._rebind(drop_tuple=True)
        self.assertEqual(refusal(dds.encode_speed_sample, 1).reason, "MAPPING_ROW_ABSENT")


class EncapsulationHeaderTests(unittest.TestCase):
    def test_the_header_is_four_network_order_octets_with_the_endian_flag_last(self):
        self.assertEqual(dds.encapsulation_header(), HEADER)
        self.assertEqual(len(HEADER), dds.ENCAPSULATION_OCTETS)
        self.assertEqual(HEADER, b"\x00\x01" + b"\x00\x00")
        self.assertEqual(HEADER[1] & 1, 1, "the little-endian flag is the low bit of the identifier's "
                                           "last octet, the identifier being written in network order")
        self.assertEqual(HEADER[0], 0)
        self.assertEqual(HEADER[2:], b"\x00\x00", "options follow the identifier and are zero")
        self.assertIn("octet2", dds.ENCAPSULATION_HEADER_LAW)

    def test_writing_a_byte_order_the_row_does_not_declare_is_a_named_refusal(self):
        for kind, token in ((dds.CDR_V1_BIG, "ENCAPSULATION_BYTE_ORDER_UNSUPPORTED"),
                            (dds.PL_CDR_V1_BIG, "ENCAPSULATION_STYLE_UNSUPPORTED"),
                            (dds.PL_CDR_V1_LITTLE, "ENCAPSULATION_STYLE_UNSUPPORTED"),
                            (0x0006, "ENCAPSULATION_EDITION_UNSUPPORTED"),
                            (0x0009, "ENCAPSULATION_EDITION_UNSUPPORTED"),
                            (0x1234, "ENCAPSULATION_KIND_UNKNOWN")):
            with self.subTest(kind=kind):
                caught = refusal(dds.encapsulation_header, kind)
                self.assertEqual(caught.reason, token)
                self.assertIn("0x0001", caught.detail)

    def test_a_nonzero_option_is_refused_on_both_sides(self):
        self.assertEqual(refusal(dds.encapsulation_header, dds.CDR_V1_LITTLE, 1).reason,
                         "ENCAPSULATION_OPTIONS_UNKNOWN")
        caught = refusal(dds.open_encapsulation, b"\x00\x01\x00\x09" + b"\x00" * 40)
        self.assertEqual(caught.reason, "ENCAPSULATION_OPTIONS_UNKNOWN")
        self.assertIn("0x0009", caught.detail)

    def test_a_buffer_shorter_than_the_header_refuses_rather_than_being_guessed(self):
        for size in range(0, 4):
            with self.subTest(size=size):
                caught = refusal(dds.open_encapsulation, HEADER[:size])
                self.assertEqual(caught.reason, "PAYLOAD_SHORTER_THAN_ENCAPSULATION_HEADER")
                self.assertIn(str(size), caught.detail)

    def test_every_recognised_kind_refuses_with_its_own_token(self):
        for kind, (token, spelled) in dds.REFUSED_KINDS.items():
            with self.subTest(kind=kind):
                raw = bytes([0x00, kind]) + b"\x00\x00" + b"\x00" * 44
                caught = refusal(dds.open_encapsulation, raw)
                self.assertEqual(caught.reason, token)
                self.assertIn(spelled.split(",")[0].strip(), caught.detail)

    def test_an_oversize_buffer_is_refused_before_it_is_parsed(self):
        raw = HEADER + b"\x00" * (dds.MAX_INPUT + 1)
        self.assertEqual(refusal(dds.open_encapsulation, raw).reason, "PAYLOAD_OVERSIZE")

    def test_a_non_byte_buffer_is_refused_by_type(self):
        for bad in ("00010000", 4, None, ["\x00\x01\x00\x00"]):
            with self.subTest(bad=type(bad).__name__):
                self.assertEqual(refusal(dds.open_encapsulation, bad).reason, "PAYLOAD_TYPE_INVALID")


class WireLayoutTests(unittest.TestCase):
    def setUp(self):
        self.encoded = dds.encode_speed_sample(4212)
        self.raw = self.encoded["bytes"]

    def test_the_sample_is_the_header_plus_the_declared_members_in_order(self):
        # Pinned from the CDR field arithmetic rather than read back out of the encoder: 4-octet
        # encapsulation, uint16 at region offset 0, then four 4-octet-aligned strings, each preceded by its
        # own pad and carrying an unsigned long count that includes its NUL terminator.
        self.assertEqual(self.raw[:4], HEADER)
        self.assertEqual(self.raw[4:6], b"\x74\x10", "uint16 4212 little endian at region offset 0")
        self.assertEqual(self.raw[6:8], b"\x00\x00", "2 pad octets return the next member to a 4 boundary")
        self.assertEqual(self.raw[8:12], b"\x07\x00\x00\x00", "the count includes the NUL terminator")
        self.assertEqual(self.raw[12:19], b"sample\x00", "meaning from the register, not from this file")
        self.assertEqual(self.raw[19:20], b"\x00", "1 pad octet")
        self.assertEqual(self.raw[20:24], b"\x02\x00\x00\x00")
        self.assertEqual(self.raw[24:26], b"1\x00", "unit travels because the row does not declare it lost")
        self.assertEqual(self.raw[26:28], b"\x00\x00")
        self.assertEqual(self.raw[28:32], b"\x07\x00\x00\x00")
        self.assertEqual(self.raw[32:39], b"uint16\x00", "member type is preserved per LANGUAGE.md:46")
        self.assertEqual(self.raw[39:40], b"\x00")
        self.assertEqual(self.raw[40:44], b"\x06\x00\x00\x00")
        self.assertEqual(self.raw[44:50], b"valid\x00")
        self.assertEqual(self.encoded["hex"],
                         "00010000741000000700000073616d706c650000020000003100000007000000"
                         "75696e74313600000600000076616c696400")
        self.assertEqual(len(self.raw), self.encoded["size_octets"])
        self.assertEqual(len(self.raw), 50)

    def test_the_domain_edges_differ_only_in_the_value_member(self):
        low, high = dds.encode_speed_sample(0), dds.encode_speed_sample(65535)
        self.assertEqual(low["bytes"][4:6], b"\x00\x00")
        self.assertEqual(high["bytes"][4:6], b"\xff\xff")
        self.assertEqual(low["size_octets"], high["size_octets"])

    def test_the_member_plan_states_the_alignment_law_as_data(self):
        plan = {(step["name"]): step for step in self.encoded["member_plan"]}
        self.assertEqual(plan["speed"]["pad_octets"], 0)
        self.assertEqual(plan["speed"]["align"], 2)
        for name in ("meaning", "unit", "datatype", "quality"):
            self.assertEqual(plan[name]["align"], 4, name)
        self.assertEqual({name: plan[name]["pad_octets"] for name in plan},
                         {"speed": 0, "meaning": 2, "unit": 1, "datatype": 2, "quality": 1})
        self.assertEqual(plan["quality"]["region_offset"] + plan["quality"]["value_octets"],
                         self.encoded["size_octets"] - dds.ENCAPSULATION_OCTETS)

    def test_the_two_alignment_origin_readings_coincide_for_this_record(self):
        # Stated as a computed fact: the header is 4 octets and every member alignment divides 4, so the
        # reading ZARC names and the alternative cannot produce different octets here.
        self.assertTrue(dds.alignment_readings_agree())
        self.assertFalse(dds.alignment_readings_agree(header_octets=3))
        self.assertEqual(dds.topic_descriptor()["alignment_readings_agree"], True)
        self.assertIn("MEMBER_REGION_ORIGIN_AFTER_HEADER", dds.ALIGNMENT_ORIGIN_LAW)

    def test_padding_octets_are_zero_and_no_string_carries_an_embedded_nul(self):
        for step in self.encoded["member_plan"]:
            start = dds.ENCAPSULATION_OCTETS + step["region_offset"] - step["pad_octets"]
            self.assertEqual(self.raw[start:start + step["pad_octets"]],
                             b"\x00" * step["pad_octets"], step["name"])
        # Each string member's value region: an unsigned long count, then the octets, then exactly one NUL.
        for name, region_offset, value_octets in (("meaning", 4, 11), ("unit", 16, 6),
                                                  ("datatype", 24, 11), ("quality", 36, 10)):
            step = [entry for entry in self.encoded["member_plan"] if entry["name"] == name][0]
            self.assertEqual(step["region_offset"], region_offset, name)
            payload = self.raw[dds.ENCAPSULATION_OCTETS + region_offset:
                               dds.ENCAPSULATION_OCTETS + region_offset + value_octets]
            count = int.from_bytes(payload[:4], "little")
            chars = payload[4:]
            self.assertEqual(count, len(chars), name)
            self.assertEqual(chars.count(0), 1, f"{name} carries an interior NUL: {chars!r}")
            self.assertEqual(chars[-1], 0, name)

    def test_a_string_member_with_an_embedded_nul_is_refused(self):
        self.assertEqual(refusal(dds.encode_string, "bad\x00name").reason, "STRING_HAS_NUL")
        self.assertEqual(refusal(dds.encode_string, 5).reason, "VALUE_TYPE_INVALID")
        self.assertEqual(refusal(dds.encode_uint16, True).reason, "VALUE_TYPE_INVALID")
        self.assertEqual(refusal(dds.encode_uint16, "1").reason, "VALUE_TYPE_INVALID")

    def test_pad_for_reports_the_real_alignment_arithmetic(self):
        self.assertEqual([dds.pad_for(o, a) for o, a in ((0, 2), (1, 2), (2, 4), (4, 4), (3, 8))],
                         [0, 1, 2, 0, 5])
        self.assertEqual(refusal(dds.pad_for, 0, 3).reason, "MEMBER_OMITTED")


class RoundTripTests(unittest.TestCase):
    def test_every_domain_value_round_trips(self):
        for value in (0, 1, 255, 256, 4212, 65534, 65535):
            with self.subTest(value=value):
                encoded = dds.encode_speed_sample(value)
                decoded = dds.decode_speed_sample(encoded["bytes"])
                self.assertEqual(decoded["speed"], value)
                self.assertEqual(decoded["values"]["speed"], value)
                self.assertEqual(decoded["consumed"], encoded["size_octets"])

    def test_the_reconciliation_reports_what_actually_survived(self):
        encoded = dds.encode_speed_sample(4212)
        report = dds.reconcile_speed_sample(encoded)
        self.assertTrue(all(report["survived"].values()), report["survived"])
        self.assertEqual(report["survived"]["value"], True)
        self.assertEqual(sorted(report["carried_attributes"]), ["datatype", "meaning", "quality", "unit"])
        self.assertEqual(report["mandatory"], ["meaning"])
        self.assertEqual(report["mandatory_unmet"], [])
        self.assertTrue(report["byte_identity"])
        self.assertEqual(report["declared_loss"], ["acknowledgement"])

    def test_the_declared_loss_has_no_member_of_its_own(self):
        encoded = dds.encode_speed_sample(4212)
        self.assertNotIn("acknowledgement", encoded["carried_attributes"])
        self.assertNotIn("acknowledgement", encoded["bytes"].decode("latin-1"))
        self.assertEqual(encoded["acknowledgement_channel"], "NO_MEMBER_ROW_DECLARES_THE_LOSS")
        self.assertIn("acknowledgement", encoded["loss_note"])

    def test_values_outside_the_register_domain_refuse_rather_than_wrap(self):
        for bad in (-1, 65536, 2 ** 20, -0.0):
            with self.subTest(bad=bad):
                caught = refusal(dds.encode_speed_sample, bad)
                self.assertIn(caught.reason, ("RANGE_EXCEEDED", "VALUE_TYPE_INVALID"))
        for bad in (1.5, "42", None, [1], b"\x01\x02"):
            with self.subTest(bad=type(bad).__name__):
                self.assertEqual(refusal(dds.encode_speed_sample, bad).reason, "VALUE_TYPE_INVALID")

    def test_a_quality_state_outside_the_edition_6_vocabulary_refuses(self):
        self.assertEqual(refusal(dds.encode_speed_sample, 1, quality="GOOD").reason, "QUALITY_UNDECLARED")
        self.assertEqual(refusal(dds.encode_speed_sample, 1, quality="unknown").reason,
                         "QUALITY_UNDECLARED")

    def test_a_degraded_reading_may_not_become_valid_quietly(self):
        for quality in ("stale", "invalid", "unavailable", "uncertain"):
            with self.subTest(quality=quality):
                self.assertEqual(refusal(dds.encode_speed_sample, 1, quality=quality).reason,
                                 "QUALITY_PROMOTION_REFUSED")
                self.assertEqual(refusal(dds.encode_speed_sample, 1, quality=quality,
                                          degraded_ack="valid").reason, "QUALITY_PROMOTION_REFUSED")
                encoded = dds.encode_speed_sample(1, quality=quality, degraded_ack=quality)
                self.assertEqual(dds.decode_speed_sample(encoded["bytes"])["values"]["quality"], quality)
                self.assertEqual(encoded["quality_acknowledged"], quality)

    def test_a_decoded_sample_reports_its_own_frame_and_no_target_claim(self):
        encoded = dds.encode_speed_sample(4212)
        decoded = dds.decode_speed_sample(encoded["bytes"])
        self.assertEqual(decoded["encapsulation"], {"kind": dds.CDR_V1_LITTLE, "options": 0,
                                                   "endianness": "little", "style": "plain",
                                                   "header_octets": dds.ENCAPSULATION_OCTETS})
        self.assertEqual(decoded["selector"], AUTHORITY_ROW["selector"])
        self.assertEqual(decoded["unit"], AUTHORITY_ROW["unit"])
        self.assertEqual(decoded["meaning"], AUTHORITY_ROW["meaning"])
        self.assertEqual(decoded["scope"], "ZARC_READER_VS_ZARC_WRITER_NOT_TARGET_INTERCHANGE")


class TruncatedSampleTests(unittest.TestCase):
    def setUp(self):
        self.raw = dds.encode_speed_sample(4212)["bytes"]

    def test_a_sample_cut_at_any_point_refuses_rather_than_guessing(self):
        for size in range(4, len(self.raw)):
            with self.subTest(size=size):
                caught = refusal(dds.decode_speed_sample, self.raw[:size])
                self.assertIn(caught.reason, ("MEMBER_TRUNCATED", "SAMPLE_TRUNCATED",
                                             "STREAM_TAIL_TRUNCATED", "STRING_COUNT_OVERSIZE"),
                              f"size {size}: {caught}")
        for size in range(0, 4):
            with self.subTest(size=size):
                self.assertEqual(refusal(dds.decode_speed_sample, self.raw[:size]).reason,
                                 "PAYLOAD_SHORTER_THAN_ENCAPSULATION_HEADER")

    def test_the_whole_sample_is_the_only_prefix_that_decodes_cleanly(self):
        self.assertEqual(dds.decode_speed_sample(self.raw)["speed"], 4212)
        self.assertEqual(refusal(dds.decode_speed_sample, self.raw + b"\x00").reason,
                         "STREAM_TAIL_TRUNCATED")

    def test_a_lying_string_length_is_refused_without_being_allocated(self):
        lying = bytearray(self.raw)
        lying[8:12] = (10 ** 9).to_bytes(4, "little")
        self.assertEqual(refusal(dds.decode_speed_sample, bytes(lying)).reason, "STRING_COUNT_OVERSIZE")
        lying2 = bytearray(self.raw)
        lying2[8:12] = (6).to_bytes(4, "little")  # claims fewer octets than the terminator needs
        caught = refusal(dds.decode_speed_sample, bytes(lying2))
        self.assertEqual(caught.reason, "STRING_NOT_TERMINATED")

    def test_a_malformed_terminator_is_refused_rather_than_repaired(self):
        broken = bytearray(self.raw)
        broken[18] = 0x73  # the meaning member's NUL terminator, at absolute offset 18
        caught = refusal(dds.decode_speed_sample, bytes(broken))
        self.assertIn(caught.reason, ("STRING_NOT_TERMINATED", "SAMPLE_TRUNCATED", "MEMBER_TRUNCATED"),
                      str(caught))

    def test_a_non_utf8_string_is_refused_rather_than_replaced(self):
        broken = bytearray(self.raw)
        broken[12:19] = b"\xff" * 6 + b"\x00"  # same count, undecodable octets
        self.assertEqual(refusal(dds.decode_speed_sample, bytes(broken)).reason, "STRING_NOT_UTF8")

    def test_an_undecodable_type_in_the_value_slot_stays_in_its_domain(self):
        # A buffer whose speed octets are 0xffff is still a legal uint16; the reader must not widen or
        # reinterpret it, and a buffer one octet long in the value slot is a truncation, not a small value.
        self.assertEqual(dds.decode_speed_sample(self.raw[:4] + b"\xff\xff" + self.raw[6:])["speed"], 65535)
        self.assertEqual(refusal(dds.decode_speed_sample, self.raw[:5]).reason, "MEMBER_TRUNCATED")

    def test_a_bad_encapsulation_in_a_otherwise_whole_sample_is_refused(self):
        for kind_byte, token in ((0x00, "ENCAPSULATION_BYTE_ORDER_UNSUPPORTED"),
                                 (0x06, "ENCAPSULATION_EDITION_UNSUPPORTED"),
                                 (0x7f, "ENCAPSULATION_KIND_UNKNOWN")):
            with self.subTest(kind_byte=kind_byte):
                swapped = bytearray(self.raw)
                swapped[1] = kind_byte
                self.assertEqual(refusal(dds.decode_speed_sample, bytes(swapped)).reason, token)


class StreamSplitTests(unittest.TestCase):
    """Wave D found its real defects only at packet boundaries, so this suite cuts at every offset."""

    def setUp(self):
        self.first = dds.encode_speed_sample(4212)["bytes"]
        self.second = dds.encode_speed_sample(7, quality="stale", degraded_ack="stale")["bytes"]
        self.stream = self.first + self.second
        self.boundaries = [0, len(self.first), len(self.first) + len(self.second)]

    def test_a_two_sample_stream_splits_at_its_own_boundaries(self):
        report = dds.decode_speed_stream(self.stream)
        self.assertEqual(report["sample_count"], 2)
        self.assertEqual([s["speed"] for s in report["samples"]], [4212, 7])
        self.assertEqual([s["values"]["quality"] for s in report["samples"]], ["valid", "stale"])
        self.assertEqual(report["boundaries"], self.boundaries)
        self.assertEqual(report["consumed_octets"], len(self.stream))
        self.assertEqual(report["remainder_octets"], 0)
        self.assertTrue(report["complete"])
        self.assertEqual(report["scope"], "IN_PROCESS_STREAM_SPLIT_NO_TRANSPORT_INVOLVED")

    def test_three_samples_and_a_single_sample_stream(self):
        third = dds.encode_speed_sample(65535)["bytes"]
        report = dds.decode_speed_stream(self.first + self.second + third)
        self.assertEqual([s["speed"] for s in report["samples"]], [4212, 7, 65535])
        self.assertEqual(report["boundaries"], [0, len(self.first),
                                               len(self.first) + len(self.second),
                                               len(self.first) + len(self.second) + len(third)])
        self.assertEqual(dds.decode_speed_stream(self.first)["sample_count"], 1)
        self.assertEqual(dds.decode_speed_stream(b"")["sample_count"], 0)
        self.assertEqual(dds.decode_speed_stream(b"")["complete"], True)

    def test_every_prefix_yields_only_the_whole_samples_that_fit(self):
        for cut in range(1, len(self.stream)):
            with self.subTest(cut=cut):
                whole = sum(1 for edge in self.boundaries[1:] if edge <= cut)
                ends_on_an_edge = cut == self.boundaries[whole]
                prefix = self.stream[:cut]
                if ends_on_an_edge:
                    report = dds.decode_speed_stream(prefix)
                    self.assertTrue(report["complete"], f"cut {cut} is a sample edge")
                    self.assertEqual(report["sample_count"], whole)
                    self.assertEqual(report["remainder_octets"], 0)
                else:
                    caught = refusal(dds.decode_speed_stream, prefix)
                    self.assertEqual(caught.reason, "SAMPLE_TRUNCATED", f"cut {cut}: {caught}")
                    self.assertIn(f"{whole} whole sample", caught.detail)
                    report = dds.decode_speed_stream(prefix, partial_ok=True)
                    self.assertFalse(report["complete"])
                    self.assertEqual(report["remainder_octets"], cut - report["consumed_octets"])
                    self.assertGreater(report["remainder_octets"], 0)
                self.assertEqual(report["boundaries"],
                                 [0] + [s["offset"] + s["consumed"] for s in report["samples"]])
                for index, sample in enumerate(report["samples"]):
                    self.assertEqual(sample["speed"], [4212, 7][index])
                    self.assertEqual(sample["values"]["meaning"], "sample")

    def test_no_mid_sample_window_parses_as_a_sample(self):
        for start in range(1, len(self.stream)):
            with self.subTest(start=start):
                try:
                    report = dds.decode_speed_stream(self.stream[start:], partial_ok=True)
                except dds.DdsTopicRefusal as caught:
                    self.assertNotIn(caught.reason, ("PAYLOAD_TYPE_INVALID", "AUTHORITY_UNBOUND"))
                    continue
                if report["sample_count"]:
                    self.assertIn(start, self.boundaries,
                                  f"a window starting at {start} parsed as a sample")

    def test_every_offset_window_starting_at_a_boundary_decodes_the_tail(self):
        for edge in self.boundaries[1:-1]:
            with self.subTest(edge=edge):
                report = dds.decode_speed_stream(self.stream[edge:])
                self.assertEqual(report["sample_count"], 1)
                self.assertEqual(report["samples"][0]["speed"], 7)
                self.assertTrue(report["complete"])

    def test_a_stream_of_two_samples_is_not_one_sample(self):
        caught = refusal(dds.decode_speed_sample, self.stream)
        self.assertEqual(caught.reason, "STREAM_TAIL_TRUNCATED")
        self.assertIn("decode_speed_stream", caught.detail)

    def test_trailing_garbage_after_a_whole_sample_is_not_consumed_silently(self):
        tail = self.first + b"\x00\x01\x00\x00\x11"
        caught = refusal(dds.decode_speed_stream, tail)
        self.assertEqual(caught.reason, "SAMPLE_TRUNCATED")
        self.assertIn("partial_ok=True", caught.detail)
        report = dds.decode_speed_stream(tail, partial_ok=True)
        self.assertEqual(report["sample_count"], 1)
        self.assertFalse(report["complete"])
        self.assertEqual(report["remainder_octets"], 5)
        self.assertEqual(report["samples"][0]["speed"], 4212)
        self.assertIn(report["truncation"]["reason"],
                      ("PAYLOAD_SHORTER_THAN_ENCAPSULATION_HEADER", "MEMBER_TRUNCATED", "SAMPLE_TRUNCATED",
                       "STRING_COUNT_OVERSIZE"))
        self.assertEqual(report["truncation"]["offset"], len(self.first))

    def test_a_non_frame_error_in_the_middle_of_a_stream_is_not_swallowed(self):
        # A second buffer whose encapsulation asks for a byte order this codec does not read must surface
        # that refusal rather than being reported as a truncated tail.
        swapped = bytearray(self.second)
        swapped[1] = 0x00
        caught = refusal(dds.decode_speed_stream, self.first + bytes(swapped))
        self.assertEqual(caught.reason, "ENCAPSULATION_BYTE_ORDER_UNSUPPORTED")


class ModuleSelfChecksTests(unittest.TestCase):
    """The claims this lane is not allowed to make, checked against the shipped file itself.

    Prose is not evidence in either direction, so the substrate scan runs on the module's *code* through
    the ledger gate's own ``code_only``/``reachable`` helpers: a docstring that said ``socket.socket(``
    would not clear the check, and one that says "no socket" cannot fake the encoder either.
    """

    @classmethod
    def setUpClass(cls):
        import ast
        import pathlib
        cls.path = pathlib.Path(dds.__file__)
        cls.source = cls.path.read_text(encoding="utf-8")
        tree = ast.parse(cls.source)
        cls.code = "\n".join(census.code_only(node) for node in ast.walk(tree)
                             if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)))
        cls.imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                cls.imports |= {alias.name for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                if node.level:                        # `from . import oaif6_binding_seam`
                    cls.imports |= {alias.name for alias in node.names}
                else:
                    cls.imports.add(node.module or "")
        parts = cls.path.parts
        cls.rel = "/".join(parts[parts.index("src"):]).replace("\\", "/")
        cls.body = census.reachable(cls.source, "encode_speed_sample")

    def test_the_codec_touches_no_substrate_and_no_middleware(self):
        for banned in ("socket", "sendto", "bind(", "AF_CAN", "SOCK_RAW", "cyclonedds", "rtps",
                       "multiprocess", "subprocess"):
            self.assertNotIn(banned, self.code, banned)
        self.assertFalse(census.SUBSTRATE.search(self.body), "the cited symbol reaches a kernel substrate")
        self.assertNotIn("socket", self.imports)

    def test_the_codec_adds_no_layering_edge(self):
        self.assertTrue(any(name == "oaif6_binding_seam" for name in self.imports), self.imports)
        for banned in ("engineering.integration", "engineering.tooling", "oaif6_xcdr_codec",
                       "communication_dds"):
            self.assertFalse(any(banned in name for name in self.imports), (banned, self.imports))

    def test_the_cited_symbol_is_the_ones_the_ceiling_predicate_needs(self):
        # proved, not asserted: the gate's own regexes run over the reachable corpus of the citation
        self.assertTrue(census.RESOLVES_ROW.search(self.body), self.body[:200])
        self.assertTrue(census.ENCODER.search(self.body), self.body[:200])
        ceiling, flags = census.derived_ceiling({"kind": "scoped_subset",
                                                 "implementation": {"path": self.rel,
                                                                    "symbol": "encode_speed_sample"}})
        self.assertEqual(ceiling, "SYNTHETIC_EXCHANGE")
        self.assertEqual(flags, {"resolves": True, "encodes": True, "substrate": False})

    def test_the_file_stays_clear_of_the_size_bands(self):
        lines = len(self.source.split("\n"))
        self.assertLess(lines, 900, "a module at 900 lines joins a pinned band")
        self.assertLess(lines, 600)

    def test_the_module_names_the_row_it_serves_and_not_its_sibling(self):
        self.assertIn("E6I-05-DDS", self.source)
        self.assertNotIn("E6I-06-DDS-XTYPES", self.source)

    def test_every_advertised_refusal_token_is_reachable_in_the_source(self):
        for token in dds.REFUSAL_TOKENS:
            self.assertIn(token, self.source, token)
        self.assertEqual(len(set(dds.REFUSAL_TOKENS)), len(dds.REFUSAL_TOKENS))

    def test_a_broken_authority_surfaces_as_the_codecs_own_typed_refusal(self):
        def broken(*_args, **_kwargs):
            raise ledger_module.InteropRefusal("DUPLICATE_TUPLE", "this register states the tuple twice")

        all_broken = types.SimpleNamespace(
            **{name: broken for name in seam.CAPABILITIES if name != "InteropRefusal"},
            InteropRefusal=ledger_module.InteropRefusal)
        seam.bind_ledger_authority(all_broken)
        self.addCleanup(seam.bind_ledger_authority, ledger_module)
        self.assertEqual(refusal(dds.topic_descriptor).reason, "LEDGER_UNAVAILABLE")
        self.assertEqual(refusal(dds.encode_speed_sample, 1).reason, "LEDGER_UNAVAILABLE")
        # A ledger that reads but whose catalogue does not: the seam's own REGISTER_UNREADABLE is kept.
        members = {name: getattr(ledger_module, name) for name in seam.CAPABILITIES
                   if name != "InteropRefusal"}
        members["catalogue_rows"] = broken
        members["InteropRefusal"] = ledger_module.InteropRefusal
        seam.bind_ledger_authority(types.SimpleNamespace(**members))
        self.addCleanup(seam.bind_ledger_authority, ledger_module)
        caught = refusal(dds.encode_speed_sample, 1)
        self.assertEqual(caught.reason, "REGISTER_UNREADABLE")
        self.assertEqual(caught.seam_reason, "REGISTER_UNREADABLE")

    def test_the_refusal_carries_a_machine_token_and_keeps_the_seams_own(self):
        caught = dds.DdsTopicRefusal("MAPPING_ROW_ABSENT", "detail text", seam_reason="MAPPING_ROW_ABSENT")
        self.assertEqual(caught.reason, "MAPPING_ROW_ABSENT")
        self.assertEqual(caught.seam_reason, "MAPPING_ROW_ABSENT")
        self.assertIn("(seam token:", str(caught))
        self.assertIsInstance(caught, ValueError)


class HonestScopeTests(unittest.TestCase):
    """No number here may read as a claim about a target, so the tokens are asserted as data."""

    def test_the_encoded_artifact_states_every_limitation_it_owes(self):
        encoded = dds.encode_speed_sample(4212)
        self.assertEqual(encoded["discovery"], dds.DISCOVERY_NOT_RUN)
        self.assertIn("NOT RUN", encoded["discovery"])
        self.assertEqual(encoded["delivery"], "NOT RUN")
        self.assertEqual(encoded["acceptance"], "NOT RUN")
        self.assertEqual(encoded["target_behaviour"], "DDS_TARGET_BEHAVIOUR_NOT_ESTABLISHED")
        self.assertEqual(encoded["native_protocol_support"], "NOT_CONFERRED")
        self.assertEqual(encoded["observed_on"], dds.OBSERVED_ON)
        self.assertEqual(encoded["observed_on"], "NONE_SYNTHETIC_INPUT_NOT_OBSERVED_ON_ANY_TARGET")
        self.assertEqual(encoded["scope"], "ZARC_CDR_V1_ARTIFACT_NOT_A_DELIVERED_DDS_SAMPLE")

    def test_the_decode_and_reconcile_paths_carry_the_same_disclaimers(self):
        encoded = dds.encode_speed_sample(1)
        for report in (dds.decode_speed_sample(encoded["bytes"]), dds.reconcile_speed_sample(encoded),
                      dds.decode_speed_stream(encoded["bytes"])):
            with self.subTest(schema=report["schema"]):
                self.assertEqual(report["observed_on"], dds.OBSERVED_ON)
                self.assertEqual(report["acceptance"], "NOT RUN")
                self.assertEqual(report["native_protocol_support"], "NOT_CONFERRED")

    def test_the_scope_sentence_the_ledger_would_carry_is_fail_closed(self):
        sentence = (f"CDR (XCDR v1) little-endian writer and reader for the {ROW_ID} tuple, resolved "
                    "through oaif6_binding_seam against the pinned Edition 6 register. No DDS daemon, "
                    "domain, participant, RTPS peer, broker or multicast group is involved and no octet "
                    "left this process: discovery and delivery are NOT RUN, target behaviour is "
                    "NOT_ESTABLISHED, native OMG DDS protocol support is NOT_CONFERRED; observed_on is "
                    + dds.OBSERVED_ON + ".")
        for token in ("NOT RUN", "NOT_ESTABLISHED", "NOT_CONFERRED", "observed_on", dds.OBSERVED_ON):
            self.assertIn(token, sentence, token)
        self.assertNotIn("approved", sentence.lower())
        self.assertNotIn("certified", sentence.lower())
        self.assertNotIn("compliant", sentence.lower())
        self.SENTENCE = sentence

    def test_no_name_in_this_module_claims_an_independent_parser(self):
        joined = " ".join((dds.encode_speed_sample(1)["loss_note"], dds.BYTE_ORDER_POLICY,
                           dds.ALIGNMENT_ORIGIN_LAW, dds.ENCAPSULATION_HEADER_LAW)).lower()
        for banned in ("conformant", "certified", "approved", "validated by"):
            self.assertNotIn(banned, joined, banned)


if __name__ == "__main__":
    unittest.main()
