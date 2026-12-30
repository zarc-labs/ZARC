# SPDX-License-Identifier: Apache-2.0
"""Accounting for the binding catalog ZARC carries, and for what ZARC names.

`docs/upstream/oaif-2.0.0/bindings/catalog.json` is 103 upstream rows describing 20 binding
layers: which bindings have an executable slice (`EXECUTABLE_SLICE`) and which are only planned
(`PLANNED_NOT_TESTED`). ZARC vendors that artifact as review input, so two separate silences are
possible and this file closes both:

* the artifact can rot internally. Upstream's own row shape carries a coherence rule that nothing
  in ZARC checked until now — every `EXECUTABLE_SLICE` row names an `exercise_kind` and no
  `PLANNED_NOT_TESTED` row does. A re-vendor that flipped a state without its kind would read as
  four extra covered bindings;
* ZARC's coverage story can rot against it. Measured 2026-12-23: of the 48 executable slices,
  ZARC's `src`, `tests` and `.github` trees name 22 and are silent on 26, while 18 ids upstream
  marks `PLANNED_NOT_TESTED` do appear in ZARC code. "Named" is not "exercised", and a bare grep
  count of either direction is exactly the kind of number that gets quoted as coverage.
  Re-measured 2026-12-27 at commit 83d44a15 with this same scanner: 49 named, 30 of the 48 slices,
  18 silent, 19 planned ids. The predicate did not move; the tree did. Ten ids (AVRO, CAN-CLASSIC,
  CLOUDEVENTS, COAP, HTTP-OPENAPI, MODBUS, MSGPACK, RFC-8949, WEBSOCKET, XML-1-0) and AMQP entered
  only because the vendored 4.0.0 contract generation now sits under `src/engineering/integration/
  oaif/contract/` and a scanned .json file enumerates them; IFEX and YANG fell silent when the era
  packages carrying their conformance vectors were deleted. Neither direction is a coverage claim. On 2026-12-28 GitHub CI for the Genesis integration
  measured 51 named ids: UPROTOCOL and VISS joined the planned residue, not the executable set.
  Re-measured 2026-12-30 on the interoperability wave branch with this same scanner: 54 named, 33
  of the 48 slices, 15 silent, 21 planned ids. Three executable slices entered -- ASYNCAPI and
  GRAPHQL and OPCUA -- because the wave's document-schema, GraphQL-projection and OPC-UA-service
  modules write those ids into code and their tests name them. The base revision `b9269c6a261` was
  re-scanned with the identical predicate in the same pass and diffed against this tree to prove
  that exactly three entered and none left, so this is a tree movement, not a widened net. The
  planned set did not move, although the wave added a LIN codec and LIN stays in
  `PLANNED_NAMED_IN_CODE`: naming a binding upstream marks planned is still only naming.

The counts are asserted as explicit lists rather than as magic integers so that a change names the
bindings it moves. The third class of assertion is arithmetic on the dated delta observation in
`docs/governance/oaif-binding-catalog-delta-2026-12-23.json`: that record restates upstream numbers
in prose a reader trusts, so its own sums have to reconcile here even though no OAIF checkout is
present. Nothing in this module requires a sibling repository, and nothing accepts a 4.0.0 byte: the
pinned authority stays `932cdee7…` and upstream `consumer_cutover` stays `NOT_AUTHORIZED`.
"""
from pathlib import Path
import collections
import json
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "docs" / "upstream" / "oaif-2.0.0" / "bindings" / "catalog.json"
DELTA_RECORD = ROOT / "docs" / "governance" / "oaif-binding-catalog-delta-2026-12-23.json"
SCAN_ROOTS = ("src", "tests", ".github")
SCAN_SUFFIXES = {".py", ".json", ".yaml", ".yml", ".mjs", ".sh", ".md"}
STATES = ("EXECUTABLE_SLICE", "PLANNED_NOT_TESTED")
KINDS = ("WIRE", "MODEL", "NATIVE")

#: Measured 2026-12-27 at commit 83d44a156fb9eeda5238d9fe7046636a7e5e0802 by scanning SCAN_ROOTS
#: for exact id matches. The 2026-12-23 pass measured 40 here; the tree moved (era packages deleted,
#: the vendored 4.0.0 contract generation added under src/engineering/integration/oaif/contract/),
#: not the predicate — see the dated passes in docs/governance/oaif-binding-catalog-delta-2026-12-23.json.
#: Re-measured 2026-12-30 on the interoperability wave branch: 54 named, 33 of the 48 slices named,
#: 15 silent, 21 planned ids named. Same scanner, same exclusion of this file, base re-scanned in
#: the same pass to prove the movement is three entries and zero departures.
NAMED_IN_CODE = 54
EXECUTABLE_NAMED_IN_CODE = 33
#: The residue, named so a later reader can see which slices ZARC does not mention at all.
#: ASYNCAPI, GRAPHQL and OPCUA left this list on 2026-12-30 when the interoperability wave gave
#: each of them ZARC-authored code and a test; the three are named by that code, exercised by that
#: test, and still not claimed as conformance evidence. See the dated passes in
#: docs/governance/oaif-binding-catalog-delta-2026-12-23.json for what "named" may and may not carry.
EXECUTABLE_UNNAMED = ("AUTOMOTIVE-ETH", "C-ABI", "CAN-XL", "CAPNP", "DLPACK",
                      "FLATBUFFERS", "HDF5", "IFEX", "MCP", "OMG-IDL",
                      "PARQUET", "WIT-WASI", "WOT", "YANG", "ZENOH")
#: Upstream calls these planned; ZARC code still names them. Naming is not coverage. Measured
#: 2026-12-27 with this file excluded from the scan (see `mentions()`), because this module
#: enumerates ids as constants and an instrument that measures itself reports whatever it was
#: told. AMQP joined the residue on 2026-12-27, named only by the vendored contract generation
#: (projections and conformance cases), not by ZARC-authored code.
PLANNED_NAMED_IN_CODE = ("A2L", "AGL", "AIDL", "AMQP", "BLE", "CUDA", "FLEXRAY", "ISOBUS",
                         "J1939", "LIN", "ODX", "OSI", "OTX", "PTP", "SCORE", "SOAFEE", "SOVD",
                         "TSN", "UPROTOCOL", "VISS", "XCP")
SELF_REL = "tests/test_oaif200_binding_catalog_accounting.py"

_CATALOG: dict = {}
_MENTIONS: dict = {}


def catalog() -> dict:
    if not _CATALOG:
        _CATALOG.update(json.loads(CATALOG.read_text(encoding="utf-8")))
    return _CATALOG


def rows() -> list:
    return catalog()["entries"]


def mentions() -> dict:
    """Binding id -> the tracked files that name it, from the same scan every count uses."""
    if _MENTIONS:
        return _MENTIONS
    ids = sorted({row["id"] for row in rows()})
    pattern = re.compile("|".join(re.escape(value) for value in ids))
    found: dict[str, set] = collections.defaultdict(set)
    for base in SCAN_ROOTS:
        for path in sorted((ROOT / base).rglob("*")):
            if not path.is_file() or path.suffix not in SCAN_SUFFIXES:
                continue
            if "__pycache__" in path.parts:
                continue
            if path.relative_to(ROOT).as_posix() == SELF_REL:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            for hit in set(pattern.findall(text)):
                found[hit].add(path.relative_to(ROOT).as_posix())
    _MENTIONS.update(dict(found))
    return _MENTIONS


class CatalogShapeTests(unittest.TestCase):
    """The vendored artifact has to describe itself before ZARC can quote it."""

    def test_the_vendored_catalog_counts_match_its_own_rows(self):
        entries = rows()
        ids = [row["id"] for row in entries]
        self.assertEqual(len(entries), 103, len(entries))
        self.assertEqual(len(set(ids)), 103, "duplicate binding id in the vendored catalog")
        self.assertEqual(catalog()["format"], "oaif.binding-catalog/2.0.0")

    def test_the_state_and_kind_columns_agree_with_each_other(self):
        # The coherence rule: a slice is executable exactly when it names an exercise kind.
        states = collections.Counter(row["state"] for row in rows())
        self.assertEqual(dict(states), {"EXECUTABLE_SLICE": 48, "PLANNED_NOT_TESTED": 55}, states)
        for row in rows():
            with self.subTest(binding=row["id"]):
                self.assertIn(row["state"], STATES, row["state"])
                kind = row.get("exercise_kind")
                if row["state"] == "EXECUTABLE_SLICE":
                    self.assertIn(kind, KINDS, f"executable slice without an exercise kind: {row}")
                else:
                    self.assertIsNone(kind, f"planned binding carries a kind: {row}")
        kinds = collections.Counter(str(row.get("exercise_kind")) for row in rows())
        self.assertEqual(dict(kinds), {"WIRE": 15, "MODEL": 8, "NATIVE": 25, "None": 55}, kinds)


class ZarcMentionAccountingTests(unittest.TestCase):
    """What ZARC's own trees name, with the residue kept visible."""

    def test_the_partition_of_named_bindings_is_measured_not_assumed(self):
        named = set(mentions())
        executable = {row["id"] for row in rows() if row["state"] == "EXECUTABLE_SLICE"}
        planned = {row["id"] for row in rows() if row["state"] == "PLANNED_NOT_TESTED"}
        self.assertEqual(len(named), NAMED_IN_CODE, sorted(named))
        self.assertEqual(len(named & executable), EXECUTABLE_NAMED_IN_CODE)
        self.assertEqual(sorted(executable - named), list(EXECUTABLE_UNNAMED),
                         "the unnamed executable slices changed: name the bindings, do not just "
                         "the count, so the coverage story moves deliberately")
        self.assertEqual(len(executable - named), len(EXECUTABLE_UNNAMED))
        self.assertEqual(sorted(named & planned), list(PLANNED_NAMED_IN_CODE),
                         "a binding upstream marks PLANNED_NOT_TESTED left or entered ZARC code; "
                         "that is a naming fact, never a coverage claim")

    def test_the_scanner_finds_a_known_binding_in_a_known_file(self):
        # Positive control. A scan that silently matched nothing would satisfy every count above
        # except by making them all zero, so one id is pinned to one file explicitly.
        found = mentions().get("PROTOBUF", set())
        self.assertTrue(found, "the scanner found no mention of PROTOBUF anywhere")
        self.assertTrue(any(path.startswith(("src/", "tests/")) for path in found), sorted(found))

    def test_naming_a_planned_binding_does_not_make_it_a_slice(self):
        # The trap this guard is for: the 21 planned ids in PLANNED_NAMED_IN_CODE appear in ZARC
        # trees (measured 2026-12-28; 19 on 2026-12-27, 18 before the contract package landed), and a reader who
        # counts mentions instead of states would report them as covered bindings.
        states = {row["id"]: row["state"] for row in rows()}
        for binding in PLANNED_NAMED_IN_CODE:
            with self.subTest(binding=binding):
                self.assertEqual(states[binding], "PLANNED_NOT_TESTED")
                self.assertIn(binding, mentions())


class DeltaRecordTests(unittest.TestCase):
    """The dated 4.0.0 observation has to reconcile with itself and with the vendored baseline."""

    def setUp(self):
        self.record = json.loads(DELTA_RECORD.read_text(encoding="utf-8"))

    def test_the_record_describes_an_observation_and_admits_nothing(self):
        self.assertEqual(self.record["record_class"], "OBSERVED_NOT_ACCEPTED")
        self.assertEqual(self.record["observed"]["revision"],
                         "06a2948302943e924b780a64076124cd7983a967")
        self.assertEqual(self.record["baseline"]["authority"],
                         "the vendored copy of the pinned candidate revision 932cdee7")
        for forbidden in ("reviewer", "review_date", "approved", "qualified", "signed",
                          "certified"):
            self.assertFalse(any(forbidden in key.lower() for key in self.record),
                             sorted(self.record))
        self.assertTrue(any("consumer_cutover" in line for line in self.record["non_claims"]),
                        "the record must state that it accepted nothing")

    def test_the_delta_arithmetic_sums_to_the_observed_catalog(self):
        baseline = self.record["baseline"]
        observed = self.record["observed_counts"]
        delta = self.record["delta"]
        self.assertEqual(baseline["entries"], len(rows()), "the record no longer matches the "
                         "vendored catalog ZARC carries")
        self.assertEqual(baseline["entries"] + delta["ids_added"] - delta["ids_removed"],
                         observed["entries"], delta["arithmetic"])
        self.assertEqual(len(delta["added_ids"]), delta["ids_added"])
        self.assertEqual(len(delta["removed_ids"]), delta["ids_removed"])
        self.assertEqual(sum(observed["state_partition"].values()), observed["entries"])
        self.assertEqual(sum(observed["exercise_kind_partition"].values()), observed["entries"])
        self.assertEqual(sum(baseline["state_partition"].values()), baseline["entries"])

    def test_the_delta_id_sets_are_real_additions_and_removals(self):
        # The arithmetic above is only as honest as the two id lists feeding it. An "added" id that
        # already existed in the pinned baseline would inflate growth, and a "removed" id the
        # baseline never carried would invent a retirement. Both directions are set facts, so both
        # are asserted as sets against the catalog ZARC actually vendors — not as a count.
        carried = {row["id"] for row in rows()}
        delta = self.record["delta"]
        added, removed = delta["added_ids"], delta["removed_ids"]
        self.assertEqual(len(set(added)), len(added), "duplicate id in the added list")
        self.assertEqual(len(set(removed)), len(removed), "duplicate id in the removed list")
        self.assertFalse(set(added) & carried, "an id the pinned baseline already carries is "
                         "described as newly added upstream")
        self.assertTrue(set(removed) <= carried, "an id is described as retired upstream but ZARC "
                         "does not carry it, so there is nothing to retire")
        self.assertFalse(set(added) & set(removed), "an id is listed as both added and removed")
        # The record's prose arithmetic claims 102 carried + 18 new = 120 observed. Re-derive it.
        self.assertEqual(len(carried - set(removed)) + len(added),
                         self.record["observed_counts"]["unique_ids"], delta["arithmetic"])

    def test_the_one_retired_id_is_carried_and_named_only_by_this_record(self):
        # REGIONAL-OEM is the whole reason the delta is worth keeping: an earlier working note read
        # "0 removed" and would have hidden it. It is PLANNED_NOT_TESTED in the vendored baseline,
        # absent from the observed generation, and — unlike the 49 ids measured in `mentions()` on
        # 2026-12-27 — no other tracked ZARC file names it, so the only thing that keeps the
        # retirement visible is this pair of files. Asserting its absence from the scan is the
        # positive control that the scan excludes this file: a scanner that read its own constants
        # would report the id as named. Even the vendored 4.0.0 contract generation under src does
        # not carry the string, which is why this leg stayed green through the consolidation.
        carried = {row["id"]: row for row in rows()}
        self.assertIn("REGIONAL-OEM", carried, sorted(carried))
        self.assertEqual(carried["REGIONAL-OEM"]["state"], "PLANNED_NOT_TESTED")
        self.assertIsNone(carried["REGIONAL-OEM"].get("exercise_kind"))
        self.assertEqual(self.record["delta"]["removed_ids"], ["REGIONAL-OEM"])
        self.assertNotIn("REGIONAL-OEM", mentions(),
                         "REGIONAL-OEM is named outside this test file; the count of 54 named "
                         "bindings (re-measured 2026-12-30) is no longer measured with this module "
                         "excluded")

    def test_the_growth_statement_names_the_exercise_class_that_grew(self):
        # 48 -> 73 is only honest if the +25 is the NATIVE +25; a record that said "more coverage"
        # without tying it to one class would over-read the delta.
        self.assertEqual(self.record["observed_counts"]["state_partition"]["EXECUTABLE_SLICE"] -
                         self.record["baseline"]["state_partition"]["EXECUTABLE_SLICE"],
                         self.record["observed_counts"]["exercise_kind_partition"]["NATIVE"] -
                         self.record["baseline"]["exercise_kind_partition"]["NATIVE"])
        for kind in ("WIRE", "MODEL"):
            self.assertEqual(self.record["observed_counts"]["exercise_kind_partition"][kind],
                             self.record["baseline"]["exercise_kind_partition"][kind], kind)

    def test_the_zarc_side_block_reconciles_with_this_scan(self):
        side = self.record["zarc_side"]
        named = set(mentions())
        executable = {row["id"] for row in rows() if row["state"] == "EXECUTABLE_SLICE"}
        self.assertEqual(side["named_in_code"], len(named))
        self.assertEqual(side["executable_slices_named_in_code"], len(executable & named))
        self.assertEqual(side["executable_slices_never_named_in_code"], len(executable - named))
        self.assertEqual(sorted(side["unnamed_executable_slice_ids"]), sorted(executable - named))
        self.assertEqual(side["planned_not_tested_ids_that_code_names"],
                         len(PLANNED_NAMED_IN_CODE))
        self.assertEqual(sorted(side["planned_not_tested_ids_named_in_code"]),
                         sorted(PLANNED_NAMED_IN_CODE),
                         "the record names a different planned-binding residue than this scan "
                         "measures; the count alone would let that pass")
        self.assertEqual(sorted(side["planned_not_tested_ids_named_in_code"]),
                         sorted(set(mentions()) - executable))

    def test_a_perturbed_record_would_be_caught(self):
        # Known-answer control: the arithmetic above has to be able to say no. Four separate
        # tamperings, each caught by the predicate that owns it — including one that keeps every
        # count right and lies only about *which* id was retired.
        def breaks(record):
            sums_to_observed = (record["baseline"]["entries"] + record["delta"]["ids_added"] -
                                record["delta"]["ids_removed"] ==
                                record["observed_counts"]["entries"])
            states_add_up = (sum(record["observed_counts"]["state_partition"].values()) ==
                             record["observed_counts"]["entries"])
            named_matches = record["zarc_side"]["named_in_code"] == len(mentions())
            carried = {row["id"] for row in rows()}
            added, removed = (set(record["delta"]["added_ids"]),
                              set(record["delta"]["removed_ids"]))
            sets_are_real = (not added & carried and removed <= carried and
                             len(carried - removed) + len(added) ==
                             record["observed_counts"]["unique_ids"])
            return not (sums_to_observed and states_add_up and named_matches and sets_are_real)

        for label, mutate in (
            ("ids_added", lambda r: r["delta"].__setitem__("ids_added", 17)),
            ("state_partition", lambda r: r["observed_counts"]["state_partition"].__setitem__(
                "EXECUTABLE_SLICE", 72)),
            ("named_in_code", lambda r: r["zarc_side"].__setitem__("named_in_code", 41)),
            ("phantom_retirement", lambda r: r["delta"].__setitem__("removed_ids", ["NOT-A-BINDING"])),
        ):
            record = json.loads(DELTA_RECORD.read_text(encoding="utf-8"))
            mutate(record)
            with self.subTest(mutated=label):
                self.assertTrue(breaks(record), f"a tampered delta record still reconciled: {label}")


if __name__ == "__main__":
    unittest.main()
