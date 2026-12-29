"""Keep the generated master traceability matrix honest and in step with the registers."""
# SPDX-License-Identifier: Apache-2.0
from collections import Counter
import posixpath
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import re
import shutil
import unittest

from engineering.tooling.evidence import master_rtm
from engineering.tooling.evidence.master_rtm import (
    FIELDS, OUTPUT, ROOT, SCHEMA, STUDIO_EXTERNAL_TOTAL,
    build_mappings, build_rows, collect, compare, compute_metrics,
    expected_artifacts, render_mapping, validate)

BASELINE_CLASSES = {"BASELINE_REQUIREMENT", "BASELINE_CLAUSE"}
NATIVE_SELECTOR_PREFIXES = ("ctest:", "robot:")


def rows_of(data):
    return build_rows(data)


def by_class(rows):
    return Counter(row["row_class"] for row in rows)


class MasterRtmSchemaTests(unittest.TestCase):
    def setUp(self):
        self.data = collect(ROOT)
        self.rows = rows_of(self.data)

    def test_the_csv_header_is_the_declared_field_contract(self):
        text = expected_artifacts(ROOT)[(OUTPUT / "reports" / "master-rtm.csv").as_posix()]
        header = text.splitlines()[0]
        self.assertEqual(header.split(","), FIELDS)
        for row in self.rows:
            self.assertEqual(sorted(row), sorted(FIELDS))

    def test_the_schema_file_covers_every_field(self):
        schema = json.loads((ROOT / OUTPUT / "schema" / "master-rtm.schema.json")
                            .read_text(encoding="utf-8"))
        self.assertEqual(schema["schema"], SCHEMA)
        self.assertEqual(sorted(schema["fields"]), sorted(FIELDS))

    def test_status_columns_only_carry_vocabulary_values_or_the_dash(self):
        schema = json.loads((ROOT / OUTPUT / "schema" / "master-rtm.schema.json")
                            .read_text(encoding="utf-8"))
        vocab = {name: set(spec["values"]) for name, spec
                 in schema["status_vocabularies"].items()}
        for row in self.rows:
            for column, allowed in vocab.items():
                value = row[column]
                self.assertIn(value, allowed | {"-"}, f"{row['obligation_id']}.{column}")

    def test_obligation_identities_are_unique(self):
        identities = [row["obligation_id"] for row in self.rows]
        self.assertEqual(len(identities), len(set(identities)))

    def test_row_classes_match_the_declared_counts(self):
        counts = by_class(self.rows)
        self.assertEqual(counts["BASELINE_REQUIREMENT"], 382)
        self.assertEqual(counts["BASELINE_CLAUSE"], 46)
        self.assertEqual(counts["CROSS_REPO_CANDIDATE"], 161)
        self.assertEqual(sum(counts.values()), 589)


class MasterRtmHonestyTests(unittest.TestCase):
    def setUp(self):
        self.data = collect(ROOT)
        self.rows = rows_of(self.data)

    def test_no_row_claims_executed_results_or_evidence(self):
        # The registers record zero executed verdicts and zero in-tree evidence
        # bindings; the matrix must say so, not invent progress.
        for row in self.rows:
            self.assertEqual(row["actual_result"], "NOT RUN")
            self.assertEqual(row["evidence_status"], "MISSING")
            self.assertEqual(row["evidence_location"], "-")
            self.assertEqual(row["evidence_checksum"], "-")
        claims = self.data["claims"]
        in_tree = [b for b in claims["bindings"] if b.get("reproducible_in_tree")]
        self.assertEqual(in_tree, [], "evidence bindings appeared; regenerate "
                                     "and revisit the honesty invariants")

    def test_no_row_claims_full_implementation_or_verification(self):
        for row in self.rows:
            self.assertNotIn(row["implementation_status"],
                             {"FULLY_IMPLEMENTED", "IMPLEMENTED_NOT_INTEGRATED"})
            self.assertNotIn(row["verification_status"],
                             {"PARTIALLY_VERIFIED", "SOFTWARE_VERIFIED",
                              "PHYSICAL_VERIFICATION_PENDING", "FULLY_VERIFIED"})

    def test_baseline_rows_report_the_controlled_state_verbatim(self):
        approval = self.data["approval"]["decision"]["status"]
        for row in self.rows:
            if row["row_class"] in BASELINE_CLASSES:
                self.assertEqual(row["verification_status"], "NOT_EXECUTED")
                self.assertEqual(row["integration_status"], "-")
                self.assertEqual(row["baseline_approval_status"], approval)
                self.assertEqual(row["implementation_status"],
                                 "PARTIALLY_IMPLEMENTED" if row["assessment_disposition"] == "PARTIAL" else "-")
            else:
                self.assertEqual(row["verification_status"], "NOT_PLANNED")
                self.assertEqual(row["integration_status"], "NOT_INTEGRATED")

    def test_every_assessment_disposition_is_preserved_verbatim(self):
        assessed = {record["requirement_id"]: record["disposition"]
                    for record in self.data["assessments"]}
        for row in self.rows:
            if row["row_class"] in BASELINE_CLASSES:
                self.assertEqual(row["assessment_disposition"],
                                 assessed[row["obligation_id"]])

    def test_simulated_test_paths_are_never_physical_validation(self):
        hil = [row for row in self.rows
               if row["physical_verification_required"] == "YES"]
        # 18 requirements carry an HIL verification method; one clause strategy
        # does too, so the matrix must defer both without conflating them.
        requirements = [row for row in hil if row["row_class"] == "BASELINE_REQUIREMENT"]
        self.assertEqual(len(requirements), 18)
        self.assertEqual(len(hil), 19)
        for row in hil:
            self.assertEqual(row["physical_verification_status"], "DEFERRED")
        for row in self.rows:
            if row["physical_verification_required"] == "NO":
                self.assertEqual(row["physical_verification_status"], "NOT_REQUIRED")
            if row["row_class"] == "CROSS_REPO_CANDIDATE":
                self.assertEqual(row["physical_verification_required"], "-")

    def test_unreviewed_blanket_allocations_are_flagged_not_hidden(self):
        flagged = [row for row in self.rows
                   if row["review_status"] == "ALLOCATION_REVIEW_PENDING"]
        # Zero is a derived value, not an aspiration: P3-ALLOC (zarc-labs#1395)
        # recorded a delegated disposition for every blanket allocation row, so
        # the register no longer carries an UNREVIEWED row. If a future wave
        # re-opens a row, this count and the metric must rise together.
        self.assertEqual(len(flagged), 0)
        review = master_rtm.read_csv(ROOT / master_rtm.ALLOCATION_REVIEW)
        unreviewed = {row["Requirement_ID"] for row in review
                      if row["Review_Disposition"] == "UNREVIEWED"}
        self.assertEqual({row["obligation_id"] for row in flagged}, unreviewed)


class MasterRtmDanglingReferenceTests(unittest.TestCase):
    def setUp(self):
        self.data = collect(ROOT)
        self.rows = rows_of(self.data)

    def test_baseline_identities_resolve_against_the_controlled_registers(self):
        requirement_ids = {row["ID"] for row in self.data["requirements"]}
        clause_ids = {row["Clause_ID"] for row in self.data["clauses"]}
        needs = {row["ID"] for row in self.data["needs"]}
        for row in self.rows:
            if row["row_class"] == "BASELINE_REQUIREMENT":
                self.assertIn(row["obligation_id"], requirement_ids)
            elif row["row_class"] == "BASELINE_CLAUSE":
                self.assertIn(row["obligation_id"], clause_ids)
                self.assertIn(row["requirement_id"], requirement_ids)
            for token in row["stakeholder_need_id"].split(";"):
                if token != "-":
                    self.assertIn(token, needs)

    def test_cross_repo_rows_resolve_against_the_mirror_register(self):
        tasks = self.data["tasks"]
        for row in self.rows:
            if row["row_class"] != "CROSS_REPO_CANDIDATE":
                continue
            # OAIF source IDs also appear as review-task rows with other
            # statuses; the mirror row the RTM transcribed must exist verbatim.
            matches = [task for task in tasks
                       if task.get("Source ID") == row["obligation_id"]
                       and task.get("Source Status") == row["source_status"]
                       and task.get("Repository") == row["responsible_repository"]]
            self.assertTrue(matches, row["obligation_id"])

    def test_mapping_targets_resolve_against_the_registers_and_the_tree(self):
        mappings = build_mappings(self.data)
        requirement_ids = {row["ID"] for row in self.data["requirements"]}
        clause_ids = {row["Clause_ID"] for row in self.data["clauses"]}
        obligations = requirement_ids | clause_ids
        linked = {link["requirement_id"]: link for link in self.data["links"]}
        for row in mappings["needs-to-requirements.csv"]:
            self.assertIn(row["Requirement_ID"], requirement_ids)
        for row in mappings["requirements-to-source.csv"]:
            self.assertIn(row["Obligation_ID"], obligations)
            self.assertTrue((ROOT / row["Path"]).exists(), row["Path"])
        for row in mappings["requirements-to-tests.csv"]:
            self.assertIn(row["Obligation_ID"], obligations)
            if row["Kind"] in {"CANDIDATE_TEST_PATH", "WORKFLOW_TEST_REF"}:
                self.assertTrue((ROOT / row["Value"]).exists(), row["Value"])
            elif row["Value"].startswith(NATIVE_SELECTOR_PREFIXES):
                self._native_selector_resolves(row["Obligation_ID"], row["Value"], linked)
            else:
                self._selector_exists(row["Value"])
        for row in mappings["requirements-to-architecture.csv"]:
            self.assertIn(row["Obligation_ID"], obligations)

    @staticmethod
    def _expanded_carrier_text(text):
        """CMake text with one level of literal `foreach` bodies re-emitted per item.

        Deliberately cruder than the generator's block walker: it appends substituted copies
        instead of evaluating the script, so the two paths only agree when the declaration is
        really there. A `${var}` that survives is unresolved and is skipped by the caller.
        """
        expanded = [text]
        for block in re.finditer(r"foreach\(([^)]*)\)(.*?)endforeach", text, re.S):
            tokens = block.group(1).split()
            if len(tokens) < 2 or "RANGE" in tokens or "ZIP_LISTS" in tokens:
                continue
            for item in tokens[1:]:
                expanded.append(block.group(2).replace("${" + tokens[0] + "}", item))
        return "\n".join(expanded)

    @staticmethod
    def _carrier_sources(text, cmake_dir, target, paths):
        """Repo-relative native sources a CMake target compiles, from raw command text."""
        declared = re.findall(r"(?:add_executable|target_sources)\(\s*" + re.escape(target)
                              + r"\b([^)]*)\)", MasterRtmDanglingReferenceTests
                              ._expanded_carrier_text(text))
        tokens = re.findall(r"[\w./$\{}-]+\.(?:cpp|cc|cxx|c|hpp|h)\b", " ".join(declared))
        resolved = set()
        for token in tokens:
            token = token.replace("${ZARC_NATIVE_BASE}", "src/runtime/core")
            token = token.replace("${CMAKE_CURRENT_SOURCE_DIR}", cmake_dir)
            if "$" in token:
                continue
            resolved.add(posixpath.normpath(posixpath.join(cmake_dir, token))
                         if "/" not in token else posixpath.normpath(token))
        # A credited `.h` is compiled into the target by an `#include`, not by CMake, so the
        # textual include line is followed once here as well.
        for depth in range(2):
            included = set()
            for source in resolved:
                if not source.endswith((".c", ".cc", ".cpp", ".cxx")):
                    continue
                try:
                    body = (ROOT / source).read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                for match in re.finditer(r'#\s*include\s+"([^"]+)"', body):
                    included.add(posixpath.normpath(
                        posixpath.join(posixpath.dirname(source), match.group(1))))
            if not included - resolved:
                break
            resolved |= included
        return resolved & set(paths)

    @staticmethod
    def _native_selector_resolves(obligation, selector, linked):
        """Resolve a ctest:/robot: selector from the carrier text, without the generator's parser.

        This is the independent half of the check: a plain textual scan of the file the row
        credits, requiring the named case to be declared there and the target that runs it to
        compile a test file the same row lists. The generator uses a block-structured CMake
        walker; agreement between the two is what makes the published selector meaningful.
        """
        kind, _, value = selector.partition(":")
        paths = (linked.get(obligation) or {}).get("test_paths") or []
        if kind == "robot":
            for carrier in (path for path in paths if path.endswith(".robot")):
                text = (ROOT / carrier).read_text(encoding="utf-8")
                for section in re.split(r"^[ 	]*\*\*\*", text, flags=re.MULTILINE):
                    if not section.strip().lower().startswith("test cases"):
                        continue
                    body = section.split("\n", 1)[1] if "\n" in section else ""
                    titles = [line.strip() for line in body.splitlines()
                              if line.strip() and not line[:1] in (" ", "	", "#", "|")]
                    if value in titles:
                        return
            raise AssertionError("robot selector is not a declared case title: " + selector)
        if kind != "ctest":
            raise AssertionError("unknown native selector vocabulary: " + selector)
        for carrier in (path for path in paths if path.endswith("CMakeLists.txt")):
            text = (ROOT / carrier).read_text(encoding="utf-8")
            cmake_dir = posixpath.dirname(carrier)
            search_text = MasterRtmDanglingReferenceTests._expanded_carrier_text(text)
            candidates = []
            direct = re.search(r"add_test\(\s*NAME\s+" + re.escape(value)
                               + r"\s+COMMAND\s+([^)\s]+)([^)]*)\)", search_text)
            if direct:
                candidates.append((direct.group(1), direct.group(2)))
            for block in re.finditer(r"foreach\(([^)]*)\)(.*?)endforeach", search_text, re.S):
                tokens = block.group(1).split()
                if len(tokens) < 2 or "RANGE" in tokens or "ZIP_LISTS" in tokens:
                    continue
                for template in re.finditer(
                        r"add_test\(\s*NAME\s+(\S+)\s+COMMAND\s+([^)\s]+)([^)]*)\)",
                        block.group(2)):
                    for item in tokens[1:]:
                        rendered = template.group(1).replace("${" + tokens[0] + "}", item)
                        if rendered == value:
                            candidates.append((template.group(2).replace(
                                "${" + tokens[0] + "}", item), template.group(3).replace(
                                "${" + tokens[0] + "}", item)))
            for target, arguments in candidates:
                if not MasterRtmDanglingReferenceTests._carrier_sources(
                        text, cmake_dir, target, paths):
                    continue
                for argument in arguments.split():
                    if argument.startswith("$<") or "." in argument or "$" in argument:
                        continue
                    defined = any(
                        re.search(r"^[A-Za-z_][A-Za-z0-9_ 	*]*\b" + re.escape(argument)
                                  + r"\s*\(", (ROOT / path).read_text(
                                      encoding="utf-8", errors="replace"), re.M)
                        for path in paths if path.endswith((".c", ".h", ".cpp", ".cc")))
                    if not defined:
                        break
                else:
                    return
        raise AssertionError("ctest selector is not declared by a linked CMake carrier: "
                             + selector)

    @staticmethod
    def _selector_exists(selector):
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromName(selector)
        if loader.errors or suite.countTestCases() != 1:
            raise AssertionError("unit selector does not resolve to exactly one test: " + selector)

    def test_nonexistent_test_selector_is_rejected(self):
        with self.assertRaises(AssertionError):
            self._selector_exists("tests.test_master_rtm.MasterRtmSchemaTests.test_nonexistent_method")


class MasterRtmPointerTests(unittest.TestCase):
    """G4-02: baseline rows are pointer records, transcribed verbatim or '-'.

    Every populated pointer must equal the controlled-input value set for that
    obligation, every '-' must mean the inputs record nothing, and anchors the
    inputs do not carry (symbols, line ranges, commits, executed identities)
    must stay '-'.
    """

    def setUp(self):
        self.data = collect(ROOT)
        self.rows = rows_of(self.data)
        self.baseline = [row for row in self.rows
                         if row["row_class"] in BASELINE_CLASSES]
        self.requirement_rows = [row for row in self.baseline
                                 if row["row_class"] == "BASELINE_REQUIREMENT"]
        self.clause_rows = [row for row in self.baseline
                            if row["row_class"] == "BASELINE_CLAUSE"]

    @staticmethod
    def cell(row, column):
        return [] if row[column] == "-" else row[column].split(";")

    def test_the_full_stakeholder_need_set_renders_verbatim_per_requirement_row(self):
        declared = {row["ID"]: row["Stakeholder_needs"] for row in self.data["requirements"]}
        for row in self.requirement_rows:
            self.assertEqual(row["stakeholder_need_id"], declared[row["obligation_id"]])
        for row in self.clause_rows + [r for r in self.rows
                                       if r["row_class"] == "CROSS_REPO_CANDIDATE"]:
            self.assertEqual(row["stakeholder_need_id"], "-")

    def test_every_declared_need_appears_in_the_rtm_need_column(self):
        declared = {row["ID"] for row in self.data["needs"]}
        referenced = {token for row in self.rows
                      for token in row["stakeholder_need_id"].split(";")
                      if token != "-"}
        self.assertEqual(len(declared), 54)
        self.assertEqual(referenced, declared)
        # The three needs that only ever followed a first entry (audit G4-03)
        # must now be reachable from the matrix column alone.
        for late_need in ("N44", "N48", "N49"):
            self.assertIn(late_need, referenced)

    def test_source_file_pointers_mirror_the_candidate_link_exactly(self):
        linked = {link["requirement_id"]: link for link in self.data["links"]}
        for row in self.baseline:
            expected = sorted(linked[row["obligation_id"]].get("source_paths") or [])
            actual = self.cell(row, "source_file")
            self.assertEqual(actual, expected, row["obligation_id"])
            for path in actual:
                self.assertTrue((ROOT / path).exists(), path)
        counts = Counter(row["row_class"] for row in self.baseline
                         if row["source_file"] != "-")
        # Census snapshot, re-measured 2026-12-21 under D-16
        # (DELEGATED_AGENT_DECISIONS_2026-12-21). ZARC-HOST-010 was bound to its
        # real native contract surface, correcting the Wave 2 measurement failure
        # that had recorded it as a gap; the mirroring invariant above is
        # unchanged and still fails on any unexplained drift.
        self.assertEqual(counts["BASELINE_REQUIREMENT"], 378)
        self.assertEqual(counts["BASELINE_CLAUSE"], 42)
        self.assertEqual(sum(counts.values()), 420)

    def test_test_file_pointers_mirror_the_mapping_register_exactly(self):
        expected = {}
        for row in self.data["mapping_tests"]:
            if row["Kind"] in master_rtm.TEST_POINTER_KINDS:
                value = (row["Value"] or "").strip()
                if value and value != "-":
                    expected.setdefault(row["Obligation_ID"], set()).add(value)
        for row in self.baseline:
            want = sorted(expected.get(row["obligation_id"], []))
            actual = self.cell(row, "test_file")
            self.assertEqual(actual, want, row["obligation_id"])
            for path in actual:
                self.assertTrue((ROOT / path).exists(), path)
        counts = Counter(row["row_class"] for row in self.baseline
                         if row["test_file"] != "-")
        # Re-measured 2026-12-21 under D-16: four previously untraced
        # obligations (ZARC-PL-014, ZARC-SAF-002, ZARC-STD-036, ZARC-STD-063)
        # bind a test that genuinely exercises them, and ZARC-HOST-010 binds its
        # proven native contract tests (DELEGATED_AGENT_DECISIONS_2026-12-21),
        # correcting the Wave 2 measurement failure.
        self.assertEqual(counts["BASELINE_REQUIREMENT"], 378)
        self.assertEqual(counts["BASELINE_CLAUSE"], 44)
        self.assertEqual(sum(counts.values()), 422)

    def test_cross_repo_rows_carry_no_in_tree_pointers(self):
        for row in self.rows:
            if row["row_class"] == "CROSS_REPO_CANDIDATE":
                self.assertEqual(row["source_file"], "-")
                self.assertEqual(row["test_file"], "-")

    def test_anchors_the_inputs_do_not_record_stay_hyphen(self):
        for row in self.rows:
            for column in ("source_symbol", "source_start_line", "source_end_line",
                           "implementation_commit_sha", "source_permalink",
                           "test_case_id", "test_symbol", "test_assertion"):
                self.assertEqual(row[column], "-", f"{row['obligation_id']}.{column}")

    def test_the_test_mapping_is_derived_and_no_self_produced_file_is_an_input(self):
        # Retargeted, not deleted: this test asserted `assertIn(MAPPING_TESTS, INPUT_PATHS)` and
        # so pinned the self-reference that made one render pass report its own fresh output
        # STALE (issue #1861). The invariant now pinned is strictly stronger -- no file this
        # module writes is a declared input, and the mapping the matrix transcribes is the one
        # the registers produce. Positive control beside it: the published CSV is still the
        # derived rows, byte for byte, so the digest did not simply stop covering the mapping.
        self.assertNotIn(master_rtm.MAPPING_TESTS, master_rtm.INPUT_PATHS)
        manifest = json.loads((ROOT / OUTPUT / "manifest.json").read_text(encoding="utf-8"))
        self.assertNotIn(master_rtm.MAPPING_TESTS.as_posix(), manifest["inputs"])
        produced = set(expected_artifacts(ROOT))
        self.assertFalse(produced & {path.as_posix() for path in master_rtm.INPUT_PATHS},
                         "the published input digest covers a file this module writes")
        self.assertIn(master_rtm.LINKS, master_rtm.INPUT_PATHS)
        self.assertEqual(self.data["mapping_tests"],
                         build_mappings(self.data)["requirements-to-tests.csv"])
        self.assertEqual(render_mapping(self.data["mapping_tests"]),
                         (ROOT / master_rtm.MAPPING_TESTS).read_text(encoding="utf-8"))

    def test_a_link_without_source_paths_renders_hyphen(self):
        # Synthetic input: pointers never fabricate a value the link omits.
        mutated = json.loads(json.dumps(self.data))
        for link in mutated["links"]:
            link["source_paths"] = []
        rows = build_rows(mutated)
        for row in rows:
            if row["row_class"] in BASELINE_CLASSES:
                self.assertEqual(row["source_file"], "-", row["obligation_id"])

    def test_dropping_mapping_rows_hyphens_only_the_affected_rows(self):
        mutated = json.loads(json.dumps(self.data))
        victim = next(row["obligation_id"] for row in self.clause_rows
                      if row["test_file"] != "-")
        mutated["mapping_tests"] = [entry for entry in mutated["mapping_tests"]
                                    if entry["Obligation_ID"] != victim]
        rendered = {row["obligation_id"]: row for row in build_rows(mutated)}
        self.assertEqual(rendered[victim]["test_file"], "-")
        for row in self.baseline:
            if row["obligation_id"] != victim:
                self.assertEqual(rendered[row["obligation_id"]]["test_file"],
                                 row["test_file"], row["obligation_id"])

    def test_a_multi_need_requirement_keeps_its_full_cell_after_mutation(self):
        mutated = json.loads(json.dumps(self.data))
        target = next(row for row in mutated["requirements"]
                      if ";" in row["Stakeholder_needs"])
        target["Stakeholder_needs"] = target["Stakeholder_needs"] + ";N01"
        rendered = {row["obligation_id"]: row for row in build_rows(mutated)}
        self.assertEqual(rendered[target["ID"]]["stakeholder_need_id"],
                         target["Stakeholder_needs"])


class MasterRtmMetricTests(unittest.TestCase):
    def setUp(self):
        self.data = collect(ROOT)
        self.rows = rows_of(self.data)
        self.metrics = compute_metrics(self.data, self.rows)
        self.by_name = {entry["name"]: entry for entry in self.metrics["metrics"]}

    def test_every_metric_publishes_its_formula_and_denominator(self):
        for entry in self.metrics["metrics"]:
            for key in ("name", "numerator", "denominator", "formula",
                        "exclusions", "exclusion_justification", "value",
                        "baseline"):
                self.assertIn(key, entry)
            self.assertGreaterEqual(entry["numerator"], 0)
            if entry["name"] == "cross_repo_mirror_coverage_oaif":
                self.assertIsNone(entry["denominator"])
                self.assertIsNone(entry["value"])
            else:
                self.assertGreater(entry["denominator"], 0)

    def test_census_metrics_match_the_independent_tr_censuses(self):
        # Re-measured 2026-12-29 at ef9da30e65: the links register carries 1,832
        # unit_test_ids over 428 rows, which lifts 13 requirements out of the
        # selector gap since the 2026-12-21 reading (324 + 58 = 382 = 337 + 45,
        # so the numerator/gap partition of the denominator still closes).
        # Reproduce with:
        #   PYTHONPATH=".;src" python -m unittest tests.test_master_rtm.MasterRtmMetricTests
        # The ZARC-HOST-010 binding moves test_path_traceability 421 -> 422.
        # Re-measured 2026-12-29 under #1857 against that 337 baseline: `ctest:`/`robot:`
        # selectors are now valid, adding 38 more obligations (337 + 38 = 375; the old
        # 2026-12-21 reading was 324). Exact equality is retained, not relaxed.
        self.assertEqual(self.by_name["unit_selector_traceability"]["numerator"], 375)
        self.assertEqual(self.by_name["unit_selector_traceability"]["denominator"], 382)
        self.assertEqual(self.by_name["test_path_traceability"]["numerator"], 422)
        self.assertEqual(self.by_name["test_path_traceability"]["denominator"], 428)
        self.assertEqual(self.by_name["unreviewed_blanket_allocations"]["numerator"], 0)
        self.assertEqual(self.by_name["cross_repo_mirror_coverage_studio"]["numerator"],
                         STUDIO_EXTERNAL_TOTAL)

    def test_execution_and_evidence_metrics_report_the_zero_state(self):
        for name in ("executed_verification_coverage", "evidence_integrity",
                     "integration_verification_coverage"):
            self.assertEqual(self.by_name[name]["numerator"], 0)
            self.assertEqual(self.by_name[name]["denominator"], 382)

    def test_reconciliation_records_both_unlinked_denominators(self):
        gap = self.metrics["reconciliation"]["unlinked_requirement_denominators"]
        # Re-measured 2026-12-21 under D-16: the ZARC-HOST-010 binding removes
        # one requirement from the test-path gap (5 -> 4). The 2026-12-29 re-measure at
        # ef9da30e65 moved the selector gap 58 -> 45; under #1857 native selectors lift the
        # same 38 obligations the numerator gained, so 45 -> 7.
        # Still an exact equality, and `test_path_gap` below is unchanged at 4.
        self.assertEqual(gap["unit_selector_gap"]["count"], 7)
        self.assertEqual(gap["test_path_gap"]["count"], 4)
        self.assertTrue(gap["test_path_gap_subset_of_selector_gap"])
        self.assertIn("strict subset", gap["resolution"])

    def test_definition_of_done_blocks_any_completion_claim(self):
        done = self.metrics["definition_of_done"]
        self.assertEqual(done["baseline_approval_status"], "PENDING")
        self.assertEqual(done["executed_evidence_rows"], 0)
        self.assertFalse(done["program_completion_claim_supported"])

    def test_pointer_reconciliation_reports_the_exact_population(self):
        entry = self.metrics["reconciliation"]["rtm_pointer_columns"]
        self.assertEqual(entry["distinct_needs_referenced_in_rtm"], 54)
        self.assertEqual(entry["distinct_needs_declared"], 54)
        self.assertEqual(entry["populated_rows_by_class"]["stakeholder_need_id"],
                         {"BASELINE_REQUIREMENT": 382, "BASELINE_CLAUSE": 0,
                          "CROSS_REPO_CANDIDATE": 0})
        # Re-measured 2026-12-21 under D-14/D-16; the ZARC-HOST-010 binding
        # moves both requirement counts 377 -> 378.
        self.assertEqual(entry["populated_rows_by_class"]["source_file"],
                         {"BASELINE_REQUIREMENT": 378, "BASELINE_CLAUSE": 42,
                          "CROSS_REPO_CANDIDATE": 0})
        self.assertEqual(entry["populated_rows_by_class"]["test_file"],
                         {"BASELINE_REQUIREMENT": 378, "BASELINE_CLAUSE": 44,
                          "CROSS_REPO_CANDIDATE": 0})


class MasterRtmFreshnessTests(unittest.TestCase):
    @staticmethod
    def _registers_only(root):
        """A tree holding the declared inputs and none of this module's generated files."""
        for relative in master_rtm.INPUT_PATHS:
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative, target)
        return root

    def test_one_render_pass_leaves_every_artifact_current(self):
        # Issue #1861, the invariant this restores: ONE pass is a fixed point. The input edited
        # here is the one that moves the mapping -- the candidate link register renders it -- and
        # that is precisely the state where the base reported FOUR artifacts STALE after a single
        # pass (transcript in the lane findings file): the digest covered the mapping's pre-write
        # bytes, and `test_file` transcribed them. So this fails on the base for two independent
        # reasons and passes only when neither self-reference survives.
        with TemporaryDirectory() as directory:
            root = self._registers_only(Path(directory))
            links = root / master_rtm.LINKS
            before = links.read_text(encoding="utf-8")
            moved = before.replace('"src/runtime/core/tests/test_cbor_schema.h",',
                                   '"tests/test_master_rtm.py",', 1)
            self.assertNotEqual(moved, before, "the edited link is no longer in the register")
            links.write_text(moved, encoding="utf-8", newline="")
            self.assertEqual(master_rtm.main(["--root", str(root)]), 0)
            self.assertEqual(master_rtm.main(["--root", str(root), "--check"]), 0)
            # Anti-vacuity: that single pass really rewrote the mapping, and the matrix followed
            # it in the same pass rather than lagging one run behind.
            self.assertNotEqual((root / master_rtm.MAPPING_TESTS).read_text(encoding="utf-8"),
                                (ROOT / master_rtm.MAPPING_TESTS).read_text(encoding="utf-8"))
            self.assertNotEqual(
                (root / OUTPUT / "reports" / "master-rtm.csv").read_text(encoding="utf-8"),
                (ROOT / OUTPUT / "reports" / "master-rtm.csv").read_text(encoding="utf-8"))

    def test_the_published_digest_still_moves_when_an_input_moves(self):
        # Positive control beside the one-pass invariant: taking the self-produced mapping out of
        # the input set must not have turned the published digest into a constant. One byte that
        # no renderer reads, added to a file the digest does read, still has to make `--check`
        # refuse, and the re-render must converge -- in one pass, in both directions.
        with TemporaryDirectory() as directory:
            root = self._registers_only(Path(directory))
            self.assertEqual(master_rtm.main(["--root", str(root)]), 0)
            self.assertEqual(master_rtm.main(["--root", str(root), "--check"]), 0)
            first = json.loads((root / OUTPUT / "manifest.json").read_text(encoding="utf-8"))
            with (root / master_rtm.EVIDENCE_CLAIMS).open("ab") as handle:
                handle.write(b"\n")
            self.assertEqual(master_rtm.main(["--root", str(root), "--check"]), 1)
            self.assertEqual(master_rtm.main(["--root", str(root)]), 0)
            second = json.loads((root / OUTPUT / "manifest.json").read_text(encoding="utf-8"))
            self.assertNotEqual(first["input_digest"], second["input_digest"])
            self.assertEqual(master_rtm.main(["--root", str(root), "--check"]), 0)

    def test_a_hand_edited_mapping_is_refused_and_cannot_reach_the_matrix(self):
        # The mapping left the input set, so the gate polices it the other way round: a hand-edit
        # is reported STALE against the derived bytes, and -- unlike the behaviour at the base,
        # where the tampered row was transcribed into the matrix -- an invented test path cannot
        # enter master-rtm.csv unless the candidate link register records it.
        with TemporaryDirectory() as directory:
            root = self._registers_only(Path(directory))
            self.assertEqual(master_rtm.main(["--root", str(root)]), 0)
            matrix = root / OUTPUT / "reports" / "master-rtm.csv"
            published = matrix.read_text(encoding="utf-8")
            mapping = root / master_rtm.MAPPING_TESTS
            mapping.write_text(mapping.read_text(encoding="utf-8")
                               + "ZARC-CON-023,CANDIDATE_TEST_PATH,tests/invented_by_hand.py,-\n",
                               encoding="utf-8", newline="")
            self.assertEqual(master_rtm.main(["--root", str(root), "--check"]), 1)
            self.assertEqual(master_rtm.main(["--root", str(root)]), 0)
            self.assertEqual(master_rtm.main(["--root", str(root), "--check"]), 0)
            self.assertEqual(matrix.read_text(encoding="utf-8"), published)
            self.assertNotIn("tests/invented_by_hand.py",
                             matrix.read_text(encoding="utf-8"))

    def test_the_committed_artifacts_match_the_registers(self):
        artifacts = expected_artifacts(ROOT)
        self.assertEqual(len(artifacts), 10)
        for rel, text in artifacts.items():
            self.assertEqual(compare(ROOT / rel, text), "CURRENT", rel)

    def test_a_tampered_matrix_is_reported_stale(self):
        text = expected_artifacts(ROOT)[(OUTPUT / "reports" / "master-rtm.csv").as_posix()]
        tampered = text.replace("NOT_EXECUTED", "FULLY_VERIFIED", 1)
        self.assertEqual(compare(ROOT / OUTPUT / "reports" / "master-rtm.csv",
                                 tampered), "STALE")

    def test_a_missing_artifact_is_reported_missing(self):
        with TemporaryDirectory() as empty:
            self.assertEqual(compare(Path(empty) / OUTPUT / "reports" / "master-rtm.csv",
                                     "anything"), "MISSING")

    def test_check_mode_fails_when_an_artifact_drifts(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for relative in master_rtm.INPUT_PATHS:
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / relative, target)
            # Distinct but semantically equivalent bytes exercise alternate-root hashing.
            relative = master_rtm.EVIDENCE_CLAIMS
            with (root / relative).open("ab") as handle:
                handle.write(b"\n")
            self.assertEqual(master_rtm.main(["--root", str(root)]), 0)
            manifest = json.loads((root / OUTPUT / "manifest.json").read_text(encoding="utf-8"))
            # Computed independently of the module under test: the assertion must not
            # inherit master_rtm's own helper, or a wrong digest would satisfy itself.
            self.assertEqual(manifest["inputs"][relative.as_posix()],
                             hashlib.sha256((root / relative).read_bytes()).hexdigest())
            self.assertEqual(master_rtm.main(["--root", str(root), "--check"]), 0)
            (root / OUTPUT / "reports" / "coverage.json").write_text("{}", encoding="utf-8")
            self.assertEqual(master_rtm.main(["--root", str(root), "--check"]), 1)

    def test_generation_is_deterministic(self):
        first = expected_artifacts(ROOT)
        second = expected_artifacts(ROOT)
        self.assertEqual(first, second)

    def test_the_cli_dispatch_entry_point_exists(self):
        from engineering.tooling.catalog import TOOLS
        self.assertIn("master_rtm", TOOLS)


class MasterRtmDuplicateKeyTests(unittest.TestCase):
    """Issue #1660: duplicate JSON keys must not silently drop trace links.

    The ZARC-TEC-001.1 candidate record carried a second ``workflow``,
    ``scope`` and ``workflow_test_refs`` trio inside one object. Plain JSON
    loading keeps only the last value per key, so the three workflow test
    references under the first ``workflow_test_refs`` (host decode boundary,
    host CBOR schema, native_sim generated-descriptor Zephyr test) were lost
    from every derived register while the record still looked traceable.
    """

    ZARC_TEC_001_1 = "ZARC-TEC-001.1"
    RECORDED_SELECTORS = {
        "CHECK(zarc_decode(b,sizeof b-1,&decoded)==ZARC_INVALID);",
        "void test_cbor_schema(void)",
        "ZTEST(rt002,test_generated_descriptor_drives_real_thread)",
        ("CHECK(zarc_invocation_open(&v,7,11,10,&f,invoke_clock,"
         "invoke_policy,invoke_handler)==ZARC_OK);"),
    }

    def setUp(self):
        self.data = collect(ROOT)

    def _link(self, data=None):
        link = {(link["requirement_id"]): link
                for link in (data or self.data)["links"]}[self.ZARC_TEC_001_1]
        return link

    def test_the_candidate_links_register_carries_no_duplicate_keys(self):
        # Byte-level check on the record itself: a last-value-wins parse would
        # read the same dict for a file with or without duplicated keys, so the
        # pairs are inspected directly.
        repeats = []

        def watch(pairs):
            seen = set()
            for key, _value in pairs:
                if key in seen:
                    repeats.append(key)
                seen.add(key)
            return dict(pairs)

        json.loads((ROOT / master_rtm.LINKS).read_text(encoding="utf-8"),
                   object_pairs_hook=watch)
        self.assertEqual(repeats, [], "duplicate JSON keys in the candidate link register")

    def test_ingestion_refuses_a_duplicate_key_register(self):
        # Negative fixture on purpose: this is the defect shape, reproduced in
        # a temporary copy, not a claim that the committed register repeats it.
        text = (ROOT / master_rtm.LINKS).read_text(encoding="utf-8")
        marker = '"requirement_id": "ZARC-TEC-001.1",'
        self.assertEqual(text.count(marker), 1)
        tampered = text.replace(marker,
                                marker + '\n      "workflow": "a",\n      "workflow": "b",', 1)
        with TemporaryDirectory() as directory:
            broken = Path(directory) / "links.json"
            broken.write_text(tampered, encoding="utf-8")
            with self.assertRaises(ValueError) as caught:
                master_rtm.read_json(broken)
            self.assertIn("duplicate JSON key 'workflow'", str(caught.exception))

    def test_zarc_tec_001_1_retains_every_recorded_workflow_test_ref(self):
        link = self._link()
        selectors = [ref["selector"] for ref in link["workflow_test_refs"]]
        self.assertEqual(len(selectors), len(set(selectors)),
                         "workflow_test_refs must hold each recorded reference")
        self.assertEqual(set(selectors), self.RECORDED_SELECTORS)

    def test_previously_discarded_refs_reach_the_derived_registers(self):
        # The three references that collapsed away under the duplicate key must
        # appear in the derived test-mapping population, not just in the link.
        mappings = build_mappings(self.data)
        ref_rows = [row for row in mappings["requirements-to-tests.csv"]
                    if row["Obligation_ID"] == self.ZARC_TEC_001_1
                    and row["Kind"] == "WORKFLOW_TEST_REF"]
        self.assertEqual(len(ref_rows), 4)
        self.assertEqual({row["Value"] for row in ref_rows},
                         set(self._link()["test_paths"]))
        committed = [row for row in self.data["mapping_tests"]
                     if row["Obligation_ID"] == self.ZARC_TEC_001_1
                     and row["Kind"] == "WORKFLOW_TEST_REF"]
        self.assertEqual(len(committed), 4,
                         "the published mapping register dropped refs that the "
                         "candidate record carries; regenerate with "
                         "`python -m engineering evidence master-rtm`")
        for path in ("src/runtime/core/tests/test_cbor_schema.h",
                     "src/runtime/core/zephyr-tests/rt-002/src/main.c"):
            self.assertIn(path, {row["Value"] for row in committed})


class MasterRtmEvidenceBindingTests(unittest.TestCase):
    """A retained artifact binding is linkage; it can never read as a verified requirement.

    `evidence_cells` used to write `verification_status = "SOFTWARE_VERIFIED"` for every
    obligation holding a verified binding, whatever the artifact's own verdict field said.
    A retained run that recorded FAIL would therefore have published `actual_result` FAIL
    next to `verification_status` SOFTWARE_VERIFIED -- a verdict inversion on the public
    matrix. Zero bindings exist at this revision (see
    MasterRtmHonestyTests.test_no_row_claims_executed_results_or_evidence), so the defect
    was latent and is proven here synthetically rather than from a committed artifact.
    """

    OBLIGATION = "ZARC-CON-013"

    def setUp(self):
        self.data = collect(ROOT)
        self.assertIn(self.OBLIGATION, {row["ID"] for row in self.data["requirements"]})

    def rendered_with_binding(self, verdict):
        data = json.loads(json.dumps(self.data))
        data["evidence_bindings"] = {self.OBLIGATION: {
            "binding_id": "SYNTHETIC-1", "obligation_id": self.OBLIGATION,
            "verdict": verdict, "verdict_field": "verdict",
            "executed_at": "2026-12-29T00:00:00Z",
            "execution_environment": "synthetic-fixture",
            "artifact": {"path": "docs/requirements/requirements.csv",
                         "sha256": "a" * 64, "bytes": 1, "git_blob": "b" * 40},
            "produced_by": {"workflow": "synthetic.yml", "run_id": "1",
                            "url": "https://github.com/zarc-labs/ZARC/actions/runs/1",
                            "revision": "c" * 40}}}
        return {row["obligation_id"]: row
                for row in build_rows(data)}[self.OBLIGATION]

    def test_no_binding_verdict_promotes_the_row_to_software_verified(self):
        for verdict in ("PASS", "FAIL", "BLOCKED", "ERROR", "NOT RUN"):
            with self.subTest(verdict=verdict):
                row = self.rendered_with_binding(verdict)
                self.assertEqual(row["actual_result"], verdict)
                self.assertNotEqual(row["verification_status"], "SOFTWARE_VERIFIED")
                self.assertNotIn(row["verification_status"],
                                 {"PARTIALLY_VERIFIED", "FULLY_VERIFIED"})

    def test_a_failed_binding_states_the_failure_instead_of_a_verification(self):
        failed = self.rendered_with_binding("FAIL")
        self.assertEqual(failed["verification_status"], "FAILED")
        self.assertEqual(failed["evidence_status"], "VALID")
        self.assertEqual(failed["actual_result"], "FAIL")
        errored = self.rendered_with_binding("ERROR")
        self.assertEqual(errored["verification_status"], "FAILED")
        self.assertNotEqual(failed["verification_status"], "NOT_EXECUTED",
                            "an executed failure must not stay at the unexecuted token")

    def test_a_passing_binding_stays_at_the_register_recorded_state(self):
        row = self.rendered_with_binding("PASS")
        self.assertEqual(row["verification_status"], "NOT_EXECUTED")
        self.assertEqual(self.rendered_with_binding("NOT RUN")["verification_status"],
                         "NOT_EXECUTED")

    def test_the_unbound_row_keeps_its_fail_closed_tokens(self):
        unbound = {row["obligation_id"]: row for row in build_rows(self.data)}[self.OBLIGATION]
        self.assertEqual(unbound["verification_status"], "NOT_EXECUTED")
        self.assertEqual(unbound["actual_result"], "NOT RUN")
        self.assertEqual(unbound["evidence_status"], "MISSING")


class MasterRtmRegisterValidationTests(unittest.TestCase):
    def test_validation_refuses_a_drifted_baseline(self):
        data = collect(ROOT)
        validate(data)  # the committed registers pass
        drifted = json.loads(json.dumps(data))
        drifted["trace"][0]["Evidence"] = "PASSED"
        with self.assertRaises(ValueError):
            validate(drifted)
        drifted = json.loads(json.dumps(data))
        drifted["requirements"][0]["Status"] = "APPROVED"
        with self.assertRaises(ValueError):
            validate(drifted)

    def test_the_studio_mirror_reference_must_still_hold(self):
        data = collect(ROOT)
        shrunk = json.loads(json.dumps(data))
        shrunk["tasks"] = [task for task in shrunk["tasks"]
                           if not task.get("Source ID", "").startswith("STU-3D-")]
        with self.assertRaises(ValueError):
            build_rows(shrunk)

    def test_an_unlinked_or_unassessed_obligation_is_reported_not_crashed(self):
        # MD-D2A-03 regression: an obligation with no candidate link (or no
        # assessment) used to crash rendering with a KeyError; the traceability
        # chain must name the omission as a register validation failure.
        data = collect(ROOT)
        orphan = data["links"][0]["requirement_id"]
        broken = json.loads(json.dumps(data))
        broken["links"] = [link for link in broken["links"]
                           if link["requirement_id"] != orphan]
        with self.assertRaises(ValueError) as caught:
            build_rows(broken)
        self.assertIn("obligations without a candidate link", str(caught.exception))
        self.assertIn(orphan, str(caught.exception))
        broken = json.loads(json.dumps(data))
        broken["assessments"] = [record for record in broken["assessments"]
                                 if record["requirement_id"] != orphan]
        with self.assertRaises(ValueError) as caught:
            build_rows(broken)
        self.assertIn("obligations without an assessment", str(caught.exception))
        self.assertIn(orphan, str(caught.exception))


class MasterRtmMeasuredNotAssertedTests(unittest.TestCase):
    """Deep-review 2026-12-29, lane Z4: the artifact must measure, or refuse, not restate.

    Three published values used to be constants wearing the clothes of a measurement: the Studio
    mirror denominator (a module literal divided by the same literal's row count), the
    "unmirrored" gap set (a hardcoded empty list nothing computed), and the definition-of-done
    implementation/verification counts (literal zeros beside rows the function held). Each is now
    derived, and the derivation is what these tests pin — including the case the old count guard
    could not see.
    """

    def setUp(self):
        self.data = collect(ROOT)
        self.rows = rows_of(self.data)
        self.metrics = compute_metrics(self.data, self.rows)
        self.by_name = {m["name"]: m for m in self.metrics["metrics"]}
        self.reference = json.loads(
            (ROOT / master_rtm.STUDIO_EXTERNAL_REFERENCE_PATH).read_text(encoding="utf-8"))
        self.gap = self.metrics["reconciliation"]["studio_mirror_gap"]

    def test_studio_denominator_is_the_pinned_inventory_not_the_module_literal(self):
        metric = self.by_name["cross_repo_mirror_coverage_studio"]
        self.assertEqual(metric["denominator"], len(self.reference["requirement_ids"]))
        self.assertEqual(metric["numerator"],
                         len(set(self.data["studio_mirror_ids"])
                             & set(self.reference["requirement_ids"])))
        self.assertIn(str(master_rtm.STUDIO_EXTERNAL_REFERENCE_PATH.as_posix()),
                      metric["exclusion_justification"])
        self.assertEqual(self.gap["measured_against"]["source_revision"],
                         self.reference["source_revision"])
        self.assertEqual(self.gap["unmirrored_ids"],
                         sorted(set(self.reference["requirement_ids"])
                                - set(self.data["studio_mirror_ids"])))

    def test_mirror_set_drift_without_count_drift_is_caught(self):
        # The old guard compared a row count with a recorded constant, so a mirror that loses one
        # Studio identifier and gains a different one stayed at 71/71 = 100%. Build exactly that
        # case in memory and require both directions to report it.
        missing = self.reference["requirement_ids"][0]
        invented = "STU-XX-999"
        self.assertNotIn(invented, self.reference["requirement_ids"])
        drifted = [sid for sid in self.data["studio_mirror_ids"] if sid != missing] + [invented]
        self.assertEqual(len(drifted), STUDIO_EXTERNAL_TOTAL)
        data = dict(self.data, studio_mirror_ids=drifted)
        gap = master_rtm.mirror_reconciliation(data)
        self.assertEqual(gap["unmirrored_ids"], [missing])
        self.assertEqual(gap["mirror_ids_absent_from_studio_reference"], [invented])
        moved = compute_metrics(data, self.rows)
        metric = {m["name"]: m for m in moved["metrics"]}["cross_repo_mirror_coverage_studio"]
        self.assertLess(metric["numerator"], metric["denominator"])
        self.assertLess(metric["value"], 100.0)

    def test_unmirrored_gap_is_reported_as_measured_even_when_empty(self):
        # An empty list is only honest if the reader can see what it was measured against.
        self.assertIsInstance(self.gap["unmirrored_ids"], list)
        for key in ("inventory", "source_revision", "recorded_at", "external_total"):
            self.assertIn(key, self.gap["measured_against"])
        self.assertTrue(self.gap["unmirrored_ids_direction"])

    def test_studio_reference_is_required_not_defaulted(self):
        # Removing the inventory must stop the run, not restore the old literal behaviour.
        from unittest import mock
        with mock.patch.object(master_rtm, "STUDIO_EXTERNAL_REFERENCE_PATH",
                               Path("nowhere/studio-ids.json")):
            with self.assertRaises(ValueError) as caught:
                master_rtm.studio_external_reference(ROOT)
        self.assertIn("Refusing to publish a mirror-coverage figure", str(caught.exception))

    def test_executed_verification_metric_states_its_own_constraint(self):
        metric = self.by_name["executed_verification_coverage"]
        self.assertEqual(metric["numerator"], 0)
        self.assertTrue(metric["constraint"],
                        "a numerator pinned by validate() must say so in the artifact")
        self.assertIn("validate()", metric["constraint"])

    def test_baseline_text_follows_the_live_approval_record(self):
        flipped = json.loads(json.dumps(self.data))
        flipped["approval"]["decision"]["status"] = "APPROVED_BY_SYNTHETIC_TEST"
        flipped_rows = rows_of(flipped)
        metrics = compute_metrics(flipped, flipped_rows)
        for entry in metrics["metrics"]:
            self.assertIn("APPROVED_BY_SYNTHETIC_TEST", entry["baseline"], entry["name"])
            self.assertNotIn("approval PENDING", entry["baseline"])
        self.assertIn("APPROVED_BY_SYNTHETIC_TEST",
                      metrics["definition_of_done"]["statement"])

    def test_definition_of_done_counts_the_rows_it_holds(self):
        dod = self.metrics["definition_of_done"]
        self.assertEqual(dod["requirements_fully_implemented"],
                         sum(1 for r in self.rows if r["implementation_status"] == "IMPLEMENTED"))
        self.assertEqual(dod["requirements_fully_verified"],
                         sum(1 for r in self.rows if r["verification_status"] == "SOFTWARE_VERIFIED"))
        moved = [dict(r, implementation_status="IMPLEMENTED", verification_status="SOFTWARE_VERIFIED")
                 for r in self.rows[:3]] + self.rows[3:]
        counted = compute_metrics(self.data, moved)["definition_of_done"]
        self.assertEqual(counted["requirements_fully_implemented"], 3)
        self.assertEqual(counted["requirements_fully_verified"], 3)

    def test_refusal_exits_one_without_a_traceback_or_a_write(self):
        # The generator used to abort from expected_artifacts() with an unhandled ValueError, which
        # read as a crash. A refusal must now be a stated result and must touch nothing.
        from unittest import mock
        with mock.patch.object(master_rtm, "expected_artifacts",
                               side_effect=ValueError("trace evidence drifted from NOT RUN")):
            with mock.patch("sys.stdout", new_callable=__import__("io").StringIO) as out:
                code = master_rtm.main(["--check"])
        self.assertEqual(code, 1)
        self.assertIn("REFUSED:", out.getvalue())
        self.assertIn("trace evidence drifted", out.getvalue())
        self.assertIn("No artifact was read back", out.getvalue())
        self.assertNotIn("Traceback", out.getvalue())


if __name__ == "__main__":
    unittest.main()