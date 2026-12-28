# SPDX-License-Identifier: Apache-2.0
"""The WP13 recount of the pinned reference corpus, pinned a second time -- in this file.

`docs/governance/oaif6-reference-corpus-census-2026-12-28.json` records how many cases the vendored
OAIF 6.0.0 corpus actually carries and which of them ZARC executes. `oaif6_corpus_census --check`
recomputes it from the bytes. These tests hold the same line from the other side: the census itself is
checked against an independent re-derivation, so a tool bug cannot certify a record the bytes do not
support.

The point of the file is not the numbers, it is that they are not assumptions. The mandate said
"Recount at source"; three of the tests here change the source in a throwaway copy and show the count
moves and the check fails, which is the only proof that a passing check means anything. Nothing in this
module asserts conformance, admission or approval: a count is a denominator, and OAIF 6.0.0 remains a
CANDIDATE with release authorization NOT_GRANTED.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from engineering.tooling.verification import oaif6_corpus_census as census  # noqa: E402

RECORD = REPO / census.RECORD_REL
CONTRACT = REPO / census.CONTRACT_REL

#: What WP13 claims, and what this recount says. Equal here, and the equality is re-derived below.
MANDATE = {"canonicalization_vectors": 35, "semantic_cases": 38, "evolution_cases": 7,
           "projection_cases": 57}


def _rederive_digest(paths: list[str]) -> str:
    """The digest recipe, written out again on purpose.

    Reusing `census._digest` would make this test a tautology. This is the naive reading of the recipe
    the record publishes: sort the paths, hash the bytes of each, join `path NUL sha` with LF, hash.
    """
    lines = []
    for rel in sorted(paths):
        blob = (CONTRACT / rel).read_bytes()
        lines.append(f"{rel}\0{hashlib.sha256(blob).hexdigest()}")
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def _snapshot() -> dict[str, tuple[int, int]]:
    """(mtime, size) of every byte the census is allowed to read, plus the record it is allowed to read."""
    watched = [REPO / census.AUTHORITY_REL, RECORD]
    watched += [p for p in sorted(CONTRACT.rglob("*")) if p.is_file()]
    return {str(p): (p.stat().st_mtime_ns, p.stat().st_size) for p in watched}


def _scratch_root(tmp: Path) -> Path:
    """A throwaway tree holding only what a census reads; scratch never lands in the repository."""
    for rel in (census.AUTHORITY_REL, census.RECORD_REL):
        src = REPO / rel
        dst = tmp / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    shutil.copytree(CONTRACT, tmp / census.CONTRACT_REL)
    return tmp


class CensusAgreesWithRecordTests(unittest.TestCase):
    """The committed record and the recount over the committed bytes say the same thing."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.live = census.census(REPO)
        cls.record = json.loads(RECORD.read_text(encoding="utf-8"))

    def test_the_recount_equals_the_committed_record(self) -> None:
        findings, _ = census.check(REPO, RECORD)
        self.assertEqual([], findings,
                         "the census disagrees with the committed recount:\n" + "\n".join(findings))

    def test_the_four_mandate_numbers_reproduce(self) -> None:
        for family_id, claimed in MANDATE.items():
            with self.subTest(family=family_id):
                self.assertEqual(claimed, self.live["families"][family_id]["count"],
                                 f"the mandate's {claimed} is not what {census.CONTRACT_REL} carries")
                entry = self.record["mandate_comparison"][family_id]
                self.assertEqual(claimed, entry["claimed"])
                self.assertEqual(entry["recount"], self.live["families"][family_id]["count"])
                self.assertEqual("MATCH", entry["verdict"])

    def test_the_input_digest_equals_the_committed_digest(self) -> None:
        paths = sorted({rel for family in self.live["families"].values() for rel in family["inputs"]})
        want = _rederive_digest(paths)
        self.assertEqual(want, self.live["input_digest"], "the census digest is not the published recipe")
        self.assertEqual(want, self.record["input_digest"], "the committed digest does not match the bytes")
        self.assertEqual(len(paths), self.record["inputs"]["paths"])
        self.assertEqual(len(paths), self.live["inputs"]["paths"])
        octets = sum((CONTRACT / rel).stat().st_size for rel in paths)
        self.assertEqual(octets, self.record["inputs"]["bytes"])
        self.assertGreater(octets, 0, "an empty input set also digests cleanly, so bound the denominator")

    def test_the_record_is_not_a_second_digest_register(self) -> None:
        """Only the census' own aggregate digests appear: one top-level plus one per counted family.

        Per-file digests belong to `src/engineering/integration/oaif/authority.json`. If this count
        grows, somebody started maintaining a second copy of a register this repository already owns.
        """
        blob = RECORD.read_text(encoding="utf-8")
        self.assertNotIn("files", self.record, "the census record grew a per-file digest map")
        self.assertEqual(1 + len(self.record["families"]), len(re.findall(r"\b[0-9a-f]{64}\b", blob)))

    def test_the_census_reads_and_writes_nothing(self) -> None:
        """Two read-only modes; a census that could "fix" the corpus would certify its own edits."""
        before = _snapshot()
        census.census(REPO)
        census.check(REPO, RECORD)
        self.assertEqual(before, _snapshot(), "the census touched a vendored byte or the pin record")


class CountsAreParsedNotGuessedTests(unittest.TestCase):
    """Each count is the length of a collection that exists in the bytes, re-derived independently."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.live = census.census(REPO)

    def _count(self, family_id: str) -> int:
        return self.live["families"][family_id]["count"]

    def test_canonicalization_vectors_are_manifest_rows_and_files_agree(self) -> None:
        manifest = json.loads((CONTRACT / "conformance/manifest.json").read_text(encoding="utf-8"))
        rows = manifest["vectors"]
        self.assertEqual(len(rows), self._count("canonicalization_vectors"))
        # The directory holds exactly the files the rows name: no orphan either way, so there was no
        # predicate to choose between "rows" and "files" -- they are the same 35 documents.
        on_disk = sorted(p.name for p in (CONTRACT / "conformance/vectors").iterdir() if p.suffix == ".json")
        self.assertEqual(on_disk, sorted(Path(str(row["path"])).name for row in rows))
        for row in rows:
            body = (CONTRACT / f"conformance/{row['path']}").read_bytes()
            self.assertEqual(row["sha256"], hashlib.sha256(body).hexdigest())

    def test_the_other_three_case_families_are_array_lengths(self) -> None:
        for rel, family_id in (("conformance/semantic-cases.json", "semantic_cases"),
                               ("conformance/evolution-cases.json", "evolution_cases")):
            doc = json.loads((CONTRACT / rel).read_text(encoding="utf-8"))
            self.assertIsInstance(doc, list)
            self.assertEqual(len(doc), self._count(family_id), rel)
        proj = json.loads((CONTRACT / "conformance/projection-cases.json").read_text(encoding="utf-8"))
        self.assertEqual("oaif.projection-cases/1", proj["format"])
        self.assertEqual(len(proj["cases"]), self._count("projection_cases"))
        # There is no `counts` block to trust, so the split is re-tallied from the rows here: 25
        # positives, 32 negatives. A predicate counting only the positives would report 25 and the
        # mandate's 57 would look like a mismatch it is not.
        by_result: dict[str, int] = {}
        for case in proj["cases"]:
            by_result[case["result"]] = by_result.get(case["result"], 0) + 1
        self.assertEqual({"ACCEPT_METADATA": 25, "REFUSE_METADATA": 32}, by_result)
        self.assertEqual(by_result, self.live["families"]["projection_cases"]["subcounts"]["by_result"])

    def test_the_binding_families_are_the_catalog_and_the_projection_rows(self) -> None:
        catalog = json.loads((CONTRACT / "bindings/catalog.json").read_text(encoding="utf-8"))
        self.assertEqual("oaif.binding-catalog/4.0.0", catalog["format"])
        self.assertEqual(len(catalog["entries"]), self._count("binding_catalog_entries"))
        rows = json.loads((CONTRACT / "bindings/projections.json").read_text(encoding="utf-8"))
        self.assertIsInstance(rows, list)
        self.assertEqual(len(rows), self._count("binding_projection_rows"))
        self.assertEqual(len(rows), len({row["target"] for row in rows}), "a target is published twice")

    def test_extension_rule_cases_are_found_by_format_not_by_directory(self) -> None:
        total = 0
        for path in sorted((CONTRACT / "extensions/vectors").glob("*.json")):
            doc = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(str(doc.get("format", "")).startswith("oaif.extension-vectors/"), str(path))
            total += len(doc["cases"])
        self.assertEqual(total, self._count("extension_rule_cases"))


class PerturbedCorpusTests(unittest.TestCase):
    """Invert the assertion in a scratch copy: a real change must move the count and fail the check."""

    def test_dropping_a_semantic_case_moves_the_count_and_fails_the_check(self) -> None:
        with tempfile.TemporaryDirectory(prefix="oaif6-census-") as raw:
            root = _scratch_root(Path(raw))
            path = root / census.CONTRACT_REL / "conformance" / "semantic-cases.json"
            cases = json.loads(path.read_text(encoding="utf-8"))
            path.write_text(json.dumps(cases[:-1]), encoding="utf-8", newline="\n")
            live = census.census(root)
            self.assertEqual(len(cases) - 1, live["families"]["semantic_cases"]["count"],
                             "a smaller array did not change the recount, so the count was never parsed")
            # The scratch tree carries corpus bytes only, so its locator lines are expected noise; what
            # matters is that the count, the digest and the row coverage all refuse to agree.
            findings, _ = census.check(root, root / census.RECORD_REL)
            self.assertTrue([f for f in findings if f.startswith("semantic_cases.count")], findings)
            self.assertTrue([f for f in findings
                             if f.startswith("disposition row semantic_cases")
                             and "no case parsed from the bytes" in f], findings)
            self.assertTrue([f for f in findings if "input digest differs" in f], findings)
            self.assertTrue([f for f in findings if "semantic_cases.cases differ" in f], findings)
            self.assertTrue([f for f in findings if "mandate comparison semantic_cases" in f], findings)

    def test_renaming_a_projection_case_fails_the_row_coverage_rule(self) -> None:
        with tempfile.TemporaryDirectory(prefix="oaif6-census-") as raw:
            root = _scratch_root(Path(raw))
            path = root / census.CONTRACT_REL / "conformance" / "projection-cases.json"
            doc = json.loads(path.read_text(encoding="utf-8"))
            doc["cases"][0]["id"] = "PROJECTION-999-invented"
            path.write_text(json.dumps(doc), encoding="utf-8", newline="\n")
            live = census.census(root)
            self.assertEqual(MANDATE["projection_cases"], live["families"]["projection_cases"]["count"])
            findings, _ = census.check(root, root / census.RECORD_REL)
            self.assertIn("projection_cases#PROJECTION-999-invented has no disposition row", findings)
            self.assertTrue([f for f in findings if "disposition row projection_cases" in f], findings)

    def test_a_byte_change_moves_the_digest_without_moving_a_count(self) -> None:
        with tempfile.TemporaryDirectory(prefix="oaif6-census-") as raw:
            root = _scratch_root(Path(raw))
            path = root / census.CONTRACT_REL / "conformance" / "projection-cases.json"
            path.write_bytes(path.read_bytes() + b"\n")
            live = census.census(root)
            self.assertEqual(MANDATE["projection_cases"], live["families"]["projection_cases"]["count"])
            findings, _ = census.check(root, root / census.RECORD_REL)
            self.assertTrue([f for f in findings if "input digest differs" in f], findings)
            self.assertTrue([f for f in findings if "input byte count differs" in f], findings)
            self.assertEqual([], [f for f in findings if ".count is" in f])

    def test_editing_a_vector_document_is_a_measurement_failure_not_a_count(self) -> None:
        """The manifest self-digests are verified, so a tampered vector aborts the census outright."""
        with tempfile.TemporaryDirectory(prefix="oaif6-census-") as raw:
            root = _scratch_root(Path(raw))
            path = root / census.CONTRACT_REL / "conformance" / "vectors" / "OAIF-CAN-001.json"
            path.write_bytes(path.read_bytes().replace(b"\"outcome\"", b"\"outcume\"", 1))
            with self.assertRaises(census.MeasurementError):
                census.census(root)

    def test_a_missing_pinned_file_is_a_measurement_failure(self) -> None:
        """A row that names no file is a disagreement, so the census refuses rather than counting 34."""
        with tempfile.TemporaryDirectory(prefix="oaif6-census-") as raw:
            root = _scratch_root(Path(raw))
            (root / census.CONTRACT_REL / "conformance" / "vectors" / "OAIF-CAN-001.json").unlink()
            with self.assertRaises(census.MeasurementError):
                census.census(root)

    def test_an_unpinned_file_addition_changes_no_count(self) -> None:
        """Only paths `authority.json` pins are read, so a stray document cannot inflate the corpus."""
        with tempfile.TemporaryDirectory(prefix="oaif6-census-") as raw:
            live = census.census(REPO)
            root = _scratch_root(Path(raw))
            stray = root / census.CONTRACT_REL / "conformance" / "vectors" / "OAIF-CAN-099.json"
            stray.write_text("{\"vector\": \"OAIF-CAN-099\"}\n", encoding="utf-8", newline="\n")
            moved = census.census(root)
            self.assertEqual(live["families"]["canonicalization_vectors"]["count"],
                             moved["families"]["canonicalization_vectors"]["count"])
            self.assertEqual(live["input_digest"], moved["input_digest"])

    def test_a_different_pinned_release_is_refused(self) -> None:
        """The census describes one byte-pinned release; another pin must not answer for it."""
        with tempfile.TemporaryDirectory(prefix="oaif6-census-") as raw:
            root = _scratch_root(Path(raw))
            authority = root / census.AUTHORITY_REL
            doc = json.loads(authority.read_text(encoding="utf-8"))
            doc["release"] = "4.0.0"
            authority.write_text(json.dumps(doc), encoding="utf-8", newline="\n")
            with self.assertRaises(census.MeasurementError):
                census.census(root)


class CommandLineTests(unittest.TestCase):
    @staticmethod
    def _main(argv: list[str]) -> int:
        """Run one mode with its chatter swallowed: a check is judged by its exit code, not its prose."""
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return census.main(argv)

    def test_the_check_mode_exits_zero_on_the_committed_tree(self) -> None:
        self.assertEqual(0, self._main(["--check", "--root", str(REPO), "--record", str(RECORD)]))

    def test_the_show_mode_exits_zero_and_writes_nothing(self) -> None:
        before = _snapshot()
        with contextlib.redirect_stdout(io.StringIO()) as sink:
            self.assertEqual(0, census.main(["--show", "--root", str(REPO)]))
        self.assertIn("canonicalization_vectors", sink.getvalue())
        self.assertEqual(before, _snapshot())

    def test_exit_one_on_a_disagreement_and_two_when_unmeasurable(self) -> None:
        with tempfile.TemporaryDirectory(prefix="oaif6-census-") as raw:
            root = _scratch_root(Path(raw))
            record = root / census.RECORD_REL
            doc = json.loads(record.read_text(encoding="utf-8"))
            doc["families"]["evolution_cases"]["count"] = 99
            record.write_text(json.dumps(doc), encoding="utf-8", newline="\n")
            self.assertEqual(1, self._main(["--check", "--root", str(root), "--record", str(record)]))
            (root / census.CONTRACT_REL / "conformance" / "evolution-cases.json").unlink()
            self.assertEqual(2, self._main(["--check", "--root", str(root), "--record", str(record)]))

    def test_a_missing_committed_record_is_a_disagreement_not_a_clean_run(self) -> None:
        with tempfile.TemporaryDirectory(prefix="oaif6-census-") as raw:
            root = _scratch_root(Path(raw))
            (root / census.RECORD_REL).unlink()
            self.assertEqual(1, self._main(["--check", "--root", str(root)]))

    def test_the_modes_are_exclusive_and_one_is_required(self) -> None:
        for argv in ([], ["--check", "--show"]):
            with self.subTest(argv=argv):
                with self.assertRaises(SystemExit) as caught:
                    self._main(argv)
                self.assertEqual(2, caught.exception.code)


if __name__ == "__main__":
    unittest.main()
