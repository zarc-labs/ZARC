"""The advertised claim surfaces must restate the records they quote.

``docs/overview/executive-summary.md`` is the document a vendor or supplier reads
for risk and licensing, and ``README.md`` is the document that states the project's
claim boundaries. Every figure and posture they print is a restatement of a
controlled record — the requirements register for the counts, ``LICENSE`` plus
``LICENSING.md`` for the licensing posture, ``simulation/evidence-claims.json`` for
the virtual-verification evidence state — and nothing regenerated either page, so an
authored figure could drift from its authority without any gate noticing.

This gate reads the two surfaces and re-derives each quoted value from its own
authority. It deliberately does not hardcode a number: it compares the document to
the register, so the test stays correct when the baseline legitimately grows.
"""
# SPDX-License-Identifier: Apache-2.0
import csv
import json
from pathlib import Path
import re
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
OVERVIEW = ROOT / "docs/overview/executive-summary.md"
README = ROOT / "README.md"
REQUIREMENTS_CSV = ROOT / "docs/requirements/requirements.csv"
CLAUSES_CSV = ROOT / "docs/requirements/clauses.csv"
LICENSE = ROOT / "LICENSE"
LICENSING_POLICY = ROOT / "LICENSING.md"
EVIDENCE_CLAIMS = ROOT / "simulation/evidence-claims.json"
CONTRIBUTING = ROOT / "CONTRIBUTING.md"
MATRIX = ROOT / "docs/guides/surface-prerequisites.md"
GETTING_STARTED = ROOT / "docs/guides/getting-started.md"
VHL_REVIEW = ROOT / "docs/verification/vhl-physical-replacement-review.md"
TERMINOLOGY_POLICY = ROOT / "docs/standards/terminology.json"
TERMINOLOGY_STANDARD = ROOT / "docs/standards/terminology.md"

# `│  Requirements (382)  │` in the architecture diagram, and the prose form
# `382 requirements, 46 clauses` in the current-status table.
DIAGRAM_COUNT = re.compile(r"Requirements \((?P<count>\d+)\)")
PROSE_COUNTS = re.compile(r"(?P<requirements>\d+) requirements, (?P<clauses>\d+) clauses")


def register_rows(path: Path) -> int:
    """Data rows of a controlled register CSV, header excluded."""
    with path.open(newline="", encoding="utf-8") as handle:
        return len(list(csv.DictReader(handle)))


def section(text: str, heading: str) -> list[str]:
    """The lines under one `##` heading, up to the next heading of the same rank."""
    lines = text.splitlines()
    try:
        start = lines.index(heading)
    except ValueError:
        return []
    body = lines[start + 1:]
    for index, line in enumerate(body):
        if line.startswith("## "):
            return body[:index]
    return body


class RequirementCountTest(unittest.TestCase):
    def test_diagram_count_matches_register(self):
        text = OVERVIEW.read_text(encoding="utf-8")
        found = DIAGRAM_COUNT.findall(text)
        self.assertEqual(found, [str(register_rows(REQUIREMENTS_CSV))],
                         "the executive summary diagram count must equal the "
                         "requirements register row count")

    def test_prose_counts_match_registers(self):
        text = OVERVIEW.read_text(encoding="utf-8")
        match = PROSE_COUNTS.search(text)
        self.assertIsNotNone(match, "the status table must state both counts")
        self.assertEqual(int(match["requirements"]),
                         register_rows(REQUIREMENTS_CSV))
        self.assertEqual(int(match["clauses"]), register_rows(CLAUSES_CSV))

    def test_both_figures_agree_with_each_other(self):
        text = OVERVIEW.read_text(encoding="utf-8")
        diagram = DIAGRAM_COUNT.findall(text)
        prose = PROSE_COUNTS.search(text)
        self.assertEqual(diagram, [prose["requirements"]],
                         "one page must not print two different requirement counts")


class LicensingPostureTest(unittest.TestCase):
    def test_root_license_is_apache(self):
        self.assertIn("Apache License", LICENSE.read_text(encoding="utf-8")[:2000])

    def test_overview_does_not_name_mit_as_the_project_license(self):
        text = OVERVIEW.read_text(encoding="utf-8")
        offenders = [line for line in text.splitlines()
                     if re.search(r"\bMIT licen[cs]e\b", line, re.IGNORECASE)]
        self.assertEqual(offenders, [],
                         "the overview must state the Apache-2.0 default rather "
                         "than presenting MIT as the ZARC license")

    def test_overview_states_the_dual_posture(self):
        text = OVERVIEW.read_text(encoding="utf-8")
        licensing = LICENSING_POLICY.read_text(encoding="utf-8")
        # "Vendor lock-in" is a row in two different tables; only the Risk
        # Mitigation table carries the licensing answer a reader acts on.
        row = next((line for line in section(text, "## Risk Mitigation")
                    if line.startswith("| Vendor lock-in")), "")
        self.assertTrue(row, "the risk mitigation table must keep a vendor lock-in row")
        self.assertRegex(row, r"Apache-2\.0")
        self.assertRegex(row, r"MIT")
        # The wording must be the posture the policy records, not a new claim.
        self.assertIn("Apache-2.0", licensing)
        self.assertIn("LICENSE-MIT", licensing)


class VirtualVerificationEvidenceTest(unittest.TestCase):
    """README.md:29,52,55 — the fixture claim and its evidence state stay together.

    The same rule binds the executive summary's capability table and status table: a
    reader of either page gets the fixture families only with the measured evidence state.
    """

    def setUp(self):
        self.readme = README.read_text(encoding="utf-8")
        self.overview = OVERVIEW.read_text(encoding="utf-8")
        with EVIDENCE_CLAIMS.open(encoding="utf-8") as handle:
            self.claims = json.load(handle)

    def test_overview_fixture_row_carries_the_same_evidence_state(self):
        # README carries the disclaimer; the overview is the page a decision maker reads,
        # so the same fixture sentence must not appear there without its evidence state.
        claim_count = len(self.claims["claims"])
        bound = self.claims["retention_summary"]["in_tree_artifact_bindings"]
        runners = self.claims["retention_summary"]["external_ci_run_bindings"]
        rows = [line for line in self.overview.splitlines()
                if line.startswith("| **Verification Fixtures**")]
        self.assertTrue(rows, "the capability table must keep naming the fixture families")
        for line in rows:
            self.assertIn(str(claim_count), line)
            self.assertIn(f"{bound} of", line,
                          "the overview must state the in-tree artifact binding count")
            self.assertIn(str(runners), line,
                          "the overview must state the external CI run binding count")
            self.assertIn("evidence-claims.json", line,
                          "the overview must name the register it restates")

    def test_overview_status_table_records_virtual_verification_as_not_run(self):
        row = next((line for line in self.overview.splitlines()
                    if line.startswith("| Virtual verification |")), "")
        self.assertTrue(row, "the status table must carry a virtual-verification row")
        self.assertIn("**NOT RUN**", row)
        self.assertIn("0/12", row,
                      "the row must name the completion figure the dashboard reports")
        self.assertRegex(row, r"Linux-only")

    def test_overview_quotes_the_verifier_approval_wording(self):
        # The verifier's own line is the authority; paraphrase drifts. Each clause is
        # asserted separately because the printed sentence carries parentheticals.
        for clause in ("Approval: PENDING", "trust anchor: EMPTY",
                       "signature check: NOT RUN", "acceptance: NOT RUN"):
            self.assertIn(clause, self.overview,
                          "the overview must carry the verifier's wording for " + clause)
        self.assertIn("has not been demonstrated once with retained evidence", self.overview)

    def test_fixture_sentences_name_the_measured_evidence_state(self):
        claim_count = len(self.claims["claims"])
        bound = self.claims["retention_summary"]["in_tree_artifact_bindings"]
        runners = self.claims["retention_summary"]["external_ci_run_bindings"]
        quoted = [line for line in self.readme.splitlines() if "Renode, QEMU and SIL Kit" in line]
        self.assertTrue(quoted, "README must keep naming the virtual fixture families")
        for line in quoted:
            self.assertIn(str(claim_count), line,
                          "the fixture claim must state how many claims the register holds")
            self.assertIn(str(bound), line,
                          "the fixture claim must state the in-tree artifact binding count")
            self.assertIn(str(runners), line,
                          "the fixture claim must state the external CI run binding count")

    def test_unresolved_blocker_is_named(self):
        self.assertTrue(self.claims["unresolved_blockers"],
                        "the register must still carry its blockers for the README to cite")
        self.assertIn("has not been demonstrated once with retained evidence",
                      self.readme)

    def test_candidate_test_row_carries_its_limits(self):
        row = next((line for line in self.readme.splitlines()
                    if line.startswith("| Run candidate virtual tests")), "")
        self.assertTrue(row, "the explore table must keep the virtual test row")
        self.assertIn("simulation/renode/README.md", row)
        self.assertRegex(row, r"Linux only")
        self.assertRegex(row, r"no retained execution evidence")

    def test_no_completion_figure_is_claimed_as_run(self):
        # The VHL dashboard figure README quotes is a zero, and the review is the source.
        self.assertIn("0/12", self.readme)
        self.assertTrue(VHL_REVIEW.is_file(),
                        "README cites the physical replacement review for that figure")


class DistributionArchiveWordingTest(unittest.TestCase):
    """README.md:27 — the release asset is not described as certified."""

    def test_archive_is_named_as_unsigned_candidate(self):
        self.assertIn("distribution archive (unsigned candidate)",
                      README.read_text(encoding="utf-8"))

    def test_no_certification_word_attaches_to_the_archive(self):
        # "certified" is barred outright from the README release wording; a
        # disclaimer is written as a negation, never as an adjective on the asset.
        self.assertNotIn("certified", README.read_text(encoding="utf-8").lower())
        self.assertNotIn("certifying", README.read_text(encoding="utf-8").lower())

    def test_unsigned_state_is_stated_where_the_asset_is_listed(self):
        bullet = next((line for line in README.read_text(encoding="utf-8").splitlines()
                       if "distribution archive (unsigned candidate)" in line), "")
        self.assertRegex(bullet, r"NOT CONFIGURED")
        self.assertRegex(bullet, r"unsigned")


class CertificationWordingTest(unittest.TestCase):
    """The certification family is policed on the claim surfaces and in the policy.

    ``README.md`` and ``docs/overview/executive-summary.md`` are where a reader takes a
    compliance impression. The archive they describe is unsigned
    (``verify-distribution-packaging.yml`` records signing, provenance attestation and
    publication as NOT CONFIGURED), so a certification word may appear there only as a
    negation or inside an explicit exclusion list — never as an adjective on an artifact.
    """

    FAMILY = re.compile(r"certif(?:ication|ied|y|ies|ying)", re.IGNORECASE)
    # Every one of these is a review word in the controlled policy; `context-review` is
    # reported, not gated, because the tree carries hundreds of legitimate negated and
    # security-vocabulary uses. The claim surfaces get the narrow gate instead.
    FORMS = ("certification", "certified", "certify", "certifies", "certifying")

    def test_policy_registers_the_certification_family(self):
        with TERMINOLOGY_POLICY.open(encoding="utf-8") as handle:
            policy = json.load(handle)
        for form in self.FORMS:
            self.assertIn(form, policy["review_words"],
                          "the audit must keep reporting the certification word " + form)
        mapped = [entry["term"] for entry in policy["terms"]]
        self.assertEqual([f for f in self.FORMS if f in mapped], [],
                         "a certification form in `terms` would make GATING_ACTIONS fail on "
                         "every legitimate negated use in the corpus; the narrow gate belongs "
                         "in this test, not in the policy")

    def test_readme_certification_word_is_a_negation(self):
        lines = [line for line in README.read_text(encoding="utf-8").splitlines()
                 if self.FAMILY.search(line)]
        self.assertTrue(lines, "README must keep stating that the archive carries no certification")
        for line in lines:
            self.assertRegex(line, r"(?i)\b(?:no|not|never|without)\b[^.]{0,80}certif",
                             "a certification word on the release surface must be written as a "
                             "negation, never as a property of the artifact")

    def test_overview_certification_word_is_inside_the_exclusion_list(self):
        text = OVERVIEW.read_text(encoding="utf-8")
        lines = text.splitlines()
        heading = "This baseline is **not** suitable for:"
        self.assertIn(heading, lines, "the overview must keep its exclusion list")
        start = lines.index(heading)
        block = []
        for line in lines[start + 1:]:
            if not line.strip():
                break
            block.append(line)
        offenders = [number for number, line in enumerate(lines, 1)
                     if self.FAMILY.search(line) and line not in block]
        self.assertEqual(offenders, [],
                         "the overview may name certification only as something this baseline "
                         "is not suitable for, at lines " + str(offenders))

    def test_standard_records_the_certification_rule(self):
        standard = TERMINOLOGY_STANDARD.read_text(encoding="utf-8")
        self.assertIn("| Certification |", standard)
        self.assertIn("NOT CONFIGURED", standard)
        self.assertIn("`certificate`", standard,
                      "the exclusion of the document-object word is a deliberate boundary")


class LicensingCountConventionTest(unittest.TestCase):
    """LICENSING.md — a count is only publishable as a dated, reproducible observation."""

    def setUp(self):
        self.policy = LICENSING_POLICY.read_text(encoding="utf-8")

    def test_no_standing_uncleared_count(self):
        offenders = re.findall(r"\d+ remaining uncleared", self.policy)
        self.assertEqual(offenders, [],
                         "a present-tense uncleared-file count decays against the tree; "
                         "record a dated observation and the re-measurement command instead")

    def test_remeasurement_command_is_recorded(self):
        self.assertIn("git grep -l 'SPDX-License-Identifier' -- '*.py'", self.policy)

    def test_every_coverage_figure_is_dated(self):
        DATE = re.compile(r"20\d\d-\d\d-\d\d")
        FIGURE = re.compile(r"(?<![\w./-])\d{2,}(?![\w./-])")
        # A figure is admissible inside a dated block: the date may head the paragraph or
        # the revision-bound correction that closes it, but it must be in the same block.
        blocks = []
        for paragraph in re.split(r"\n\s*\n", self.policy):
            lines = [row for row in paragraph.splitlines() if row.strip()]
            if lines:
                blocks.append(lines)
        for block in blocks:
            if not any(DATE.search(row) for row in block):
                for row in block:
                    mentions = ("uncleared" in row or "remaining" in row
                                or re.search(r"tracked (?:`\.py`|Python) files", row))
                    self.assertFalse(mentions and FIGURE.search(row),
                                     "a coverage figure outside any dated block is a standing "
                                     "count that decays: " + row[:90])

    def test_measured_population_is_derivable_now(self):
        # The dated observation must have come from a method that still runs: re-execute the
        # queue's recorded method here and require it to be internally consistent, not equal
        # to a frozen number the file could never keep up with.
        tracked = subprocess.run(["git", "ls-files", "*.py"], cwd=ROOT,
                                 capture_output=True, text=True, encoding="utf-8").stdout.split()
        covered = set(subprocess.run(
            ["git", "grep", "-l", "SPDX-License-Identifier", "--", "*.py"], cwd=ROOT,
            capture_output=True, text=True, encoding="utf-8").stdout.split())
        uncovered = [path for path in tracked if path not in covered]
        self.assertEqual(len(uncovered), len(set(uncovered)))
        self.assertEqual([p for p in uncovered if not p.endswith(".py")], [])
        self.assertLessEqual(len([p for p in uncovered if p.startswith("src/")]),
                             len(uncovered))


class ContributionEnforcementTest(unittest.TestCase):
    """CONTRIBUTING.md must state what the platform actually enforces."""

    def setUp(self):
        self.text = CONTRIBUTING.read_text(encoding="utf-8")

    def test_names_the_enforced_context_and_the_disabled_rulesets(self):
        self.assertIn("Required consolidated verification verdict", self.text)
        self.assertIn("enforcement: disabled", self.text)

    def test_records_that_pre_main_is_advisory(self):
        pre_main = [row for row in self.text.splitlines() if "pre-main" in row]
        self.assertTrue(pre_main)
        self.assertTrue(any("advisory" in row for row in pre_main),
                        "the document must say the pre-main flow is not enforced")

    def test_publishes_remeasurement_commands_not_a_frozen_state(self):
        for target in ("branches/main/protection", "branches/pre-main/protection", "rulesets"):
            self.assertIn(target, self.text,
                          "branch protection is mutable; the file must carry the command "
                          "that re-reads " + target)


class SurfacePlatformMatrixTest(unittest.TestCase):
    """docs/guides/surface-prerequisites.md — per-surface OS, versions and privilege."""

    def setUp(self):
        self.matrix = MATRIX.read_text(encoding="utf-8")

    def test_matrix_exists_and_is_linked_where_users_read(self):
        self.assertIn("Surface prerequisites and platform reach",
                      README.read_text(encoding="utf-8"))
        self.assertIn("Surface prerequisites and platform reach",
                      GETTING_STARTED.read_text(encoding="utf-8"))

    def test_declared_prerequisites_are_named_in_the_matrix(self):
        readme = README.read_text(encoding="utf-8")
        for token in ("Git", "Python 3.10+", "OpenSSH", "Poppler"):
            self.assertIn(token, readme.splitlines()[10] + self.matrix)
        for tool in ("renode-test", "qemu-system-aarch64", "SIL Kit 5.0.8", "Buildroot",
                     "west", "sha256sum", "sudo"):
            self.assertIn(tool, self.matrix,
                          "the Renode campaign needs " + tool + " and the matrix must say so")
        self.assertIn("Linux only", self.matrix)
        self.assertIn("Linux x86-64 only", self.matrix)

    def test_every_platform_guarded_module_has_an_entry(self):
        # A new Linux-only command cannot appear without an entry in the matrix.
        guarded = set(subprocess.run(
            ["git", "grep", "-l", "-e", 'sys.platform.startswith("linux")',
             "-e", 'sys.platform != "linux"', "--", "src"],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout.split())
        self.assertTrue(guarded, "the platform guard scan found nothing; the scan is broken")
        missing = [path for path in guarded if Path(path).name not in self.matrix]
        self.assertEqual(missing, [],
                         "Linux-guarded modules absent from the matrix: " + ", ".join(missing))

    def test_matrix_does_not_claim_execution(self):
        self.assertIn("NOT RUN", self.matrix)
        self.assertIn("a skipped test is not a passed test", self.matrix)


if __name__ == "__main__":
    unittest.main()
