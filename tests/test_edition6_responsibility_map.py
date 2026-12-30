# SPDX-License-Identifier: Apache-2.0
"""Z-WP04: the responsibility matrix must fail rather than read well.

Two things make this suite unusual and both are the point.

The matrix's failure mode is not a wrong value, it is a **plausible stale sentence** -- a cited
``path:line`` that no longer resolves still reads perfectly in prose. So the central case here is not
"the map has rows", it is :func:`verify_citations` returning nothing, paired with a **negative control**
that proves the verifier can actually see a broken anchor. A guard that cannot fail is not a guard.

The second is WP13. The set of Edition 6 concepts is not typed into this file and is not read from the
ZARC modules that implement some of them: it is read from the pinned candidate bundle schema the
repository vendors, at test time. Upstream adds a section, ZARC has an unassigned row, and this suite
fails without anybody having to remember to look.

Nothing executes here. These cases are authored and unrun; hosted CI runs them.
"""
import json
import os
import pathlib
import re
import unittest

from engineering.integration.oaif import edition6_responsibility_map as rmap

ROOT = pathlib.Path(__file__).resolve().parents[1]


def pinned_schema_sections():
    """Independently read the section list out of the vendored pinned schema.

    Parsed with a plain ``json.load`` and a direct ``properties`` subscript rather than through the
    module under test, so a module that quietly narrowed its own coverage could not also narrow the
    expectation.
    """
    path = (ROOT / "src" / "engineering" / "integration" / "oaif" / "contract"
            / "edition6" / "bundle.schema.json")
    return sorted(json.loads(path.read_text(encoding="utf-8"))["properties"])


class SchemaCoverageTests(unittest.TestCase):
    """Every concept the pinned edition declares is either mapped or recorded as absent."""

    def test_the_section_list_is_not_empty_and_is_the_pinned_one(self):
        # Positive control first: an empty comparison would make every later assertion vacuously true.
        declared = pinned_schema_sections()
        self.assertGreaterEqual(len(declared), 20, f"pinned schema declares {len(declared)} sections")
        for must in ("format", "contract", "timing", "session", "delivery"):
            self.assertIn(must, declared)
        self.assertEqual(list(rmap.schema_sections()), declared)

    def test_no_declared_section_is_left_unmentioned(self):
        # This is the row that keeps the matrix complete by construction instead of by memory.
        self.assertEqual(list(rmap.unassigned_sections()), [],
                         "these Edition 6 sections have no responsibility row at all")

    def test_the_map_invents_no_section_upstream_does_not_declare(self):
        declared = set(pinned_schema_sections())
        mapped = {row["concept"] for row in rmap.RESPONSIBILITIES}
        # `stream` and `perception` are admission-rule subjects rather than bundle sections, so they
        # are allowed; anything else here would be the map asserting a concept the edition lacks.
        self.assertLessEqual(mapped - declared, {"stream", "perception"})

    def test_row_count_matches_the_data_and_not_a_hardcoded_figure(self):
        report = rmap.matrix()
        self.assertEqual(report["counts"]["rows"], len(rmap.RESPONSIBILITIES))
        self.assertEqual(report["counts"]["implemented"] + report["counts"]["none_exists"],
                         len(rmap.RESPONSIBILITIES))


class CitationIntegrityTests(unittest.TestCase):
    """The guard that makes a fabricated or rotted anchor a refusal."""

    def test_every_cited_anchor_resolves_to_a_real_declaration(self):
        self.assertEqual(rmap.verify_citations(), [])

    def test_matrix_reports_itself_unverified_if_an_anchor_breaks(self):
        # The verifier is proved live, not assumed: a row pointing at a module that does not exist and
        # a symbol nobody declares must both be caught, or the empty finding list above means nothing.
        broken = [
            dict(concept="ghost-file", responsibility="x", target="y", path="no/such/module.py",
                 symbol="Nothing", line=None, axis="configuration", rule=None,
                 disposition="IMPLEMENTED_IN_ZARC", note=""),
            dict(concept="ghost-symbol", responsibility="x", target="y",
                 path="src/engineering/integration/oaif/edition6_candidate.py",
                 symbol="TotallyInvented", line=None, axis="observation", rule=None,
                 disposition="IMPLEMENTED_IN_ZARC", note=""),
            dict(concept="anchor-on-an-absence", responsibility="x", target="y",
                 path="src/engineering/integration/oaif/model.py", symbol="Member", line=None,
                 axis="configuration", rule=None,
                 disposition="NONE_EXISTS_DECLARED_UNCERTIFIED", note=""),
        ]
        findings = rmap.verify_citations(rows=broken)
        self.assertEqual(len(findings), 3, f"expected one finding per broken row, got {findings}")
        problems = " ".join(f["problem"] for f in findings)
        self.assertIn("does not exist", problems)
        self.assertIn("declares no top-level TotallyInvented", problems)
        self.assertIn("must not carry an anchor", problems)

    def test_recorded_line_numbers_point_at_the_declaration_they_name(self):
        # Not enough that a file exists: the line the published map prints has to be where the symbol is.
        for row in rmap.matrix()["rows"]:
            if row["disposition"] != "IMPLEMENTED_IN_ZARC":
                continue
            self.assertIsNotNone(row["line"], f"{row['concept']} resolved to no line")
            lines = (ROOT / row["path"]).read_text(encoding="utf-8").splitlines()
            stated = lines[row["line"] - 1]
            self.assertRegex(stated, r"^(?:class|def)\s+" + re.escape(row["symbol"]) + r"\b",
                             f"{row['concept']}: line drifted in {row['path']}:{row['line']}")

    def test_line_numbers_are_resolved_not_stored(self):
        # The table keeps `line` null on purpose; a literal number in source is the rot the last case
        # would be unable to see.
        self.assertTrue(all(row["line"] is None for row in rmap.RESPONSIBILITIES),
                        "the static table must not carry a hand-maintained line number")

    def test_resolve_anchor_names_the_declaration_and_nothing_near_it(self):
        row = next(r for r in rmap.RESPONSIBILITIES if r["symbol"] == "apply_timing_law")
        line = rmap.resolve_anchor(row)
        self.assertIsInstance(line, int)
        stated = (ROOT / row["path"]).read_text(encoding="utf-8").splitlines()[line - 1]
        self.assertTrue(stated.startswith("def apply_timing_law("), stated)
        # No anchor at all, and an anchor whose symbol is a plain statement rather than a declaration.
        self.assertIsNone(rmap.resolve_anchor({"path": None, "symbol": None}))
        self.assertIsNone(rmap.resolve_anchor({"path": "no/such.py", "symbol": "Anything"}))
        self.assertIsNone(rmap.resolve_anchor(
            {"path": "src/engineering/integration/oaif/observation.py", "symbol": "MAX_INTEGER"}))

    def test_the_map_is_data_and_not_prose(self):
        # RESPONSIBILITIES feeds the gate; if it were a docstring the suite would have nothing to do.
        self.assertTrue(rmap.RESPONSIBILITIES)
        self.assertTrue(all(isinstance(row, dict) and row.get("concept")
                            for row in rmap.RESPONSIBILITIES))


class AbsenceDispositionTests(unittest.TestCase):
    """`none exists` is a correct outcome and must be stated as one, never as a silent blank."""

    def test_every_row_carries_a_closed_disposition_and_a_target(self):
        for row in rmap.RESPONSIBILITIES:
            self.assertIn(row["disposition"], rmap.DISPOSITIONS, row["concept"])
            self.assertTrue(isinstance(row["target"], str) and row["target"],
                            f"{row['concept']}: an absent responsibility still names where it belongs")
            self.assertIn(row["axis"], rmap.AXES, row["concept"])

    def test_absences_are_recorded_rather_than_backfilled(self):
        # A matrix that claims everything is implemented would be the placeholder success the mandate
        # forbids. Something must honestly be missing, and the unowned ones must say who owns them.
        report = rmap.matrix()
        self.assertGreaterEqual(report["counts"]["none_exists"], 8)
        other_lane = [row["concept"] for row in rmap.RESPONSIBILITIES
                      if row["disposition"] == "NONE_EXISTS_OWNED_BY_OTHER_LANE"]
        for concept in ("node", "deployment"):
            self.assertIn(concept, other_lane)

    def test_an_absence_without_an_explanation_is_not_an_absence(self):
        missing = [row["concept"] for row in rmap.RESPONSIBILITIES
                   if row["disposition"].startswith("NONE_EXISTS") and not row["note"].strip()]
        self.assertEqual(missing, [])

    def test_no_row_claims_a_real_hardware_or_reviewed_basis(self):
        # The vocabulary the mandate rules out. A row may name a target-side C runtime; it may not
        # imply hardware evidence, an approval, or a conformance verdict.
        banned = re.compile(r"\b(observed on (real|physical)|certified|qualified|approved by"
                            r"|conformant|reviewed by a human)\b", re.I)
        for row in rmap.RESPONSIBILITIES:
            blob = " ".join(str(value) for value in row.values())
            self.assertIsNone(banned.search(blob), f"{row['concept']} overstates its basis")
        self.assertEqual(rmap.matrix()["acceptance"], "NOT RUN")


class ProviderDispositionTests(unittest.TestCase):
    """Z-WP04: an unsupported provider type gets an explicit disposition, not a fallthrough."""

    def test_provider_kinds_are_unique_and_closed(self):
        names = [row["provider"] for row in rmap.PROVIDER_DISPOSITIONS]
        self.assertEqual(len(names), len(set(names)), names)
        self.assertIn("unrecognised", names)
        for row in rmap.PROVIDER_DISPOSITIONS:
            self.assertIn(row["axis"], rmap.AXES)
            self.assertTrue(row["disposition"], row["provider"])
            self.assertTrue(row["limits"].strip(), f"{row['provider']} has no stated limit")

    def test_an_unknown_provider_kind_names_no_default_behaviour(self):
        row = next(r for r in rmap.PROVIDER_DISPOSITIONS if r["provider"] == "unrecognised")
        self.assertEqual(row["disposition"], "REFUSED_NO_DEFAULT")

    def test_no_provider_kind_becomes_a_hardware_claim(self):
        for row in rmap.PROVIDER_DISPOSITIONS:
            if row["provider"] in ("virtual-in-process", "recorded-capture", "synthetic"):
                self.assertIn("NOT_PERMITTED", row["limits"] + row["disposition"],
                              f"{row['provider']} could be read as observed hardware")
        real = next(r for r in rmap.PROVIDER_DISPOSITIONS if r["provider"] == "external-hardware")
        self.assertTrue(real["disposition"].startswith("UNSUPPORTED"))


class RuntimeSplitTests(unittest.TestCase):
    """The mandate names `src/runtime/core/`; the map records what it actually is."""

    def test_the_target_side_tree_exists_and_is_not_a_python_package(self):
        core = ROOT / "src" / "runtime" / "core"
        self.assertTrue(core.is_dir(), "src/runtime/core/ is the path the mandate names")
        self.assertTrue((core / "include" / "zarc" / "core.h").is_file())
        self.assertFalse((core / "__init__.py").exists(),
                         "src/runtime/core/ is a C/Zephyr runtime, not a Python package")

    def test_the_c_observation_stamp_the_map_relies_on_is_where_it_is_said(self):
        # `observation.py` grounds its uint32 wrap argument on this declaration; if it moves, the
        # reasoning in the host module goes stale silently. Bound the two together.
        text = (ROOT / "src" / "runtime" / "core" / "include" / "zarc" / "core.h").read_text(
            encoding="utf-8")
        self.assertRegex(text, r"struct zarc_event \{[^}]*uint32_t epoch, sequence, timestamp_ms;")

    def test_the_map_states_both_axes_of_the_split(self):
        split = rmap.matrix()["runtime_split"]
        self.assertEqual(split["target_side"]["path"], "src/runtime/core/")
        self.assertIn("host_side", split)

    def test_the_target_side_census_is_measured_and_not_restated(self):
        # The published figure has to be the tree's, re-counted here with a second instrument.
        # The assertion this replaces (`isinstance(int) and > 0`) could not go red on a wrong number,
        # so a hand-copied measurement passed long after the directory it described had grown.
        base = ROOT / "src" / "runtime" / "core"
        walked = sum(1 for dirpath, _dirs, files in os.walk(base)
                     for name in files if os.path.isfile(os.path.join(dirpath, name)))
        self.assertGreater(walked, 200, "a vacuously small census makes the equality below meaningless")
        split = rmap.matrix()["runtime_split"]["target_side"]
        self.assertEqual(split["files_at_read_time"], walked,
                         f"the matrix states {split['files_at_read_time']}, the tree holds {walked}")
        self.assertTrue(split["count_basis"], "a published count must name how it was taken")
        # The counter counts the tree it is pointed at, not a constant it was told about.
        other = ROOT / "src" / "engineering" / "integration" / "oaif"
        self.assertEqual(rmap.runtime_file_count(tree=other),
                         sum(1 for dirpath, _dirs, files in os.walk(other)
                             for name in files if os.path.isfile(os.path.join(dirpath, name))))
        self.assertNotEqual(rmap.runtime_file_count(tree=other), rmap.runtime_file_count())
        # An unreadable target is a refusal, never a zero.
        with self.assertRaises(ValueError):
            rmap.runtime_file_count(tree=ROOT / "no" / "such" / "tree")


class ReportShapeTests(unittest.TestCase):
    """What a consumer is allowed to read out of the matrix."""

    def test_the_report_declares_its_own_limits(self):
        report = rmap.matrix()
        self.assertTrue(report["verified"])
        self.assertEqual(report["citation_findings"], [])
        self.assertGreaterEqual(len(report["limitations"]), 2)
        self.assertEqual(report["schema"], "zarc.oaif6-responsibility-matrix/1")
        self.assertIn("154a75858", report["pinned_specification"])

    def test_configuration_and_observation_are_distinguishable_in_every_row(self):
        # Z-WP04 §4: not a module remembering to add a field, a row that cannot omit one.
        for row in rmap.RESPONSIBILITIES:
            self.assertTrue(row["axis"], f"{row['concept']} states no axis")
        axes = {row["axis"] for row in rmap.RESPONSIBILITIES}
        self.assertTrue(axes <= set(rmap.AXES))

    def test_the_report_survives_json_and_keeps_its_findings_empty(self):
        round_tripped = json.loads(json.dumps(rmap.matrix(), sort_keys=True, allow_nan=False))
        self.assertEqual(round_tripped["citation_findings"], [])
        self.assertTrue(round_tripped["verified"])
        self.assertEqual(len(round_tripped["rows"]), len(rmap.RESPONSIBILITIES))

    def test_no_line_of_the_map_is_a_todo(self):
        # "TODO" is how an absence becomes a placeholder success.
        blob = json.dumps([dict(row) for row in rmap.RESPONSIBILITIES], sort_keys=True)
        for token in ("TODO", "FIXME", "XXX", "coming soon", "not yet implemented"):
            self.assertNotIn(token, blob.lower())


if __name__ == "__main__":
    unittest.main()
