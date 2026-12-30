# SPDX-License-Identifier: Apache-2.0
"""Refuse a new 1000+-line module and refuse any growth of the five that exist [Z1-008].

Six as re-measured 2026-12-28 in this lane (`oaif6_vendor.py` crossed with f5046dd6); five before
that (four until `master_rtm.py` crossed with 34714de6); the register row this gate was written
against counted five at its own audit revision, and the 5.0.0 consolidation retired three of those
while `model.py` crossed upward.

The register row measures five modules over 1000 lines at the audit revision and asks for two
things: split each one into claim-data versus logic units, and track file size in a hygiene gate
so the count cannot regrow. The splits are a campaign, not a lane -- each of these files carries
revision-bound observation records or a pinned generation contract, so moving code out of them
without re-running the gates that read them would be worse than leaving them long. This test
delivers the second half, in the ledger style the repository already uses for its other
size-shaped debt (`tests/test_tooling_layout.py::BoundedProcessTests`): the measured numbers are
compared against a reviewed ledger, so adding a module, lengthening one, or shortening one all
force a visible diff.

The ledger equality is deliberate. A ceiling that only refuses growth still lets a file shrink
below its recorded number and leave a stale excuse behind; requiring an exact match means the
next person who splits one of these files tightens the ratchet in the same commit.
"""
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
THRESHOLD = 1000

# Every module over the threshold, with the reason it is still one file. `claim-data` means the
# module embeds the revision-bound records a gate compares against; `generation` means it is the
# generator of a committed artifact; `surface` means the module is the surface itself.
LEDGER = {
    "src/engineering/local_exchange/studio_desktop.py": (
        1478, "surface", "the H0 desktop surface; the row calls for per-concern seams, not a move. "
        "Re-measured 2026-12-28: the count rose by one at 75f2f7e7, which widened three already-existing "
        "provider-mode membership tests with `p01-renode-live` and `genesis-network-live` so the six-node "
        "Genesis native session is recognised rather than refused. Two mode names entered conditions that "
        "were already there and one continuation line reflowed; no new responsibility reached the module. "
        "The extraction this ceiling now owes is that mode-recognition predicate into claim data beside the "
        "provider catalogue, not a split of the surface itself"),
    "src/engineering/tooling/verification/aggregate_verification.py": (
        1270, "generation", "aggregates the verification record set into the committed aggregate; "
        "the count rose by two when the retired-suite floor and its probe control were re-measured "
        "after the 5.0.0 consolidation took eight 200-era suites out of the tree. It reached 1,272 "
        "with 6da2d1cf, which declared the three dispatch-only native gates that had landed "
        "undeclared, and came back under this ceiling in the same change that records it by taking "
        "the claim data out instead of moving the number: MANUAL_ONLY_WORKFLOWS and "
        "OFFLINE_GATE_WRAPPERS moved verbatim to "
        "src/engineering/tooling/verification/verify_workflow_actions.py (60 -> 96 lines, same "
        "package, so no edge in docs/architecture/package-layering.json moves) and are re-exported "
        "here, which is the extraction this row's own sentence asks for. Measured with "
        "`python -m unittest tests.test_module_size_ledger`; the two sets are identical objects to "
        "the pre-extraction values, checked by exec'ing the old assignments from "
        "`git show HEAD:...aggregate_verification.py` and comparing. "
        "Re-measured 2026-12-29: 1,258 -> 1,270 with ae2c90fa, which floors the verdict that the three "
        "loops above cannot state -- a suite that is neither wired nor admissible produces no finding of "
        "its own, so a tree where probing is impossible and nothing is wired returned the empty list a "
        "caller reads as clean. The +13/-1 is one `guarded` set, that refusal and the docstring sentences "
        "that bound it: it removes a silence and adds a rejection, so the module got harder to pass rather "
        "than taking a new responsibility. The extraction this row owes is unchanged."),

    "src/engineering/tooling/publication/check_terminology.py": (
        1230, "generation", "publishes the terminology register and the PDF extraction surface; "
        "the count rose by one when a lost newline that fused WORD_NS and GLB_CHUNKS into a "
        "syntax error was repaired at the 5.0.0 consolidation, and by 86 at 21e0dbc3 when the "
        "retention of pinned upstream-path citations was implemented in the module that grades "
        "them. Re-measured 2026-12-28: the 86 lines are the retention table and its lookup, which "
        "belong beside the findings vocabulary they classify rather than in a new file the gate "
        "would have to import. The extraction this ceiling now owes is that table into claim data."),
    "src/engineering/integration/oaif/model.py": (
        1003, "surface", "the document surface for the vendored OAIF grammar: every artifact kind "
        "the pinned release declares is a dataclass here, so splitting it would separate a model "
        "from the schema it is checked against. Crossed the boundary on 2026-12-28 by three lines "
        "that were a product defect, not growth: the pinned grammar's $defs.outcome declares an "
        "`outcomes` field on property, operation and action members, MEMBER_VARIANTS lists it, and "
        "the dataclass did not have it, so importing a member that states outcomes raised TypeError "
        "and projecting one raised AttributeError from to_document(). The seam it owes is the "
        "per-kind variant tables, not the classes."),
    "src/engineering/tooling/evidence/master_rtm.py": (
        1208, "generation", "publishes the committed master RTM, so its row-building is the artifact's "
        "shape and moving it out would split a generator from the register it writes. It crossed the "
        "boundary on 2026-12-28 with 34714de6, which added the in-tree CI-artifact digest binding the "
        "register had no producer for: 970 -> 1040 lines, the `CI_ARTIFACTS` input, the "
        "`evidence_cells` helper and the `verified_bindings` call, all of them fail-closed readers of "
        "retained bytes rather than new responsibilities. Recorded as the measurement, not as a "
        "licence: the extraction this row now owes is the column vocabulary into claim data beside the "
        "register schema, which is the split the register row asks for and a campaign this lane does "
        "not run. "
        "Re-measured 2026-12-29: 1,040 -> 1,064 with ac58deb0, which closed a verdict inversion in "
        "`evidence_cells` -- the helper wrote `SOFTWARE_VERIFIED` for every verified binding without "
        "reading the verdict the retained artifact carries, so a FAIL artifact would have published a "
        "verified row. The 24 lines are the `NEGATIVE_VERIFICATION_STATUS_BY_VERDICT` table and its "
        "comment, the honesty-rule bullet and the two docstring corrections that state the change; the "
        "diff is +34/-7 and every added branch refuses a promotion rather than granting one, so the "
        "module grew by being made more fail-closed, not by taking a new responsibility. Same owed "
        "extraction as above. "
        "Re-measured 2026-12-29: 1,064 -> 1,208 with 5bfeb929, which made the RTM measure the mirror, "
        "the baseline and the executed-evidence state instead of asserting them -- every literal it "
        "added back was the defect: the baseline string, the Studio denominator and the unmirrored set "
        "were assembled from module constants while the run already held the live values. The +181/-37 "
        "is two new fail-closed seams (`studio_external_reference()`, `mirror_reconciliation()`), a "
        "refusal that names which rows moved rather than aborting with an unhandled ValueError far from "
        "the cause, and the deletion of the tautological mirror-coverage numerator's source list. No new "
        "output surface: the module still writes only the committed RTM, so it grew by losing assertions "
        "it could not support, not by taking a new responsibility. The extraction this row owes is "
        "unchanged by either re-measurement."),
    "src/engineering/tooling/verification/oaif6_vendor.py": (
        1018, "generation", "the only writer of the pinned OAIF 6.0.0 bytes and of the `authority.json` "
        "record its `--check` re-derives from the pinned commit, so its row-building is the artifact's "
        "shape: splitting the generator from the record it publishes would leave a consumer holding "
        "bytes nothing pinned. Re-measured 2026-12-28: the module crossed the boundary at f5046dd6, "
        "1000 -> 1013 lines, leaving the 900-1000 tier in the same commit. The thirteen lines are the "
        "four `READER_ALLOWLIST` entries that took it from eleven to fifteen, each a reviewed claim "
        "about how one module reaches the corpus -- which of them consults `authority.artifact_bytes`, "
        "which only names a pinned path in prose -- because the Z-WP02.4 single-reader audit cannot "
        "grade a route it holds no recorded expectation for, and `reader_findings()` refuses an "
        "allowlist row that has stopped naming a real read. The table belongs beside the walk that "
        "compares it against the tree rather than in a new module the audit would have to import; the "
        "extraction this row now owes is that allowlist into claim data beside the corpus pin, the same "
        "split recorded for check_terminology.py. Re-measured 2026-12-30: 1,013 -> 1,018, the five lines "
        "being the sixteenth READER_ALLOWLIST entry (fifteen to sixteen) and its four continuation lines. "
        "The entry records how src/engineering/simulation/oaif6_binding_seam.py reaches the Edition 6 "
        "mapping register -- its docstring names the pinned path, it opens no corpus path and imports no "
        "integration module, and the register arrives only as the module a caller binds -- so the "
        "single-reader audit states a recorded expectation for the shape interoperability wave D "
        "introduced instead of refusing a prose mention. No other table in the module moved; the audit "
        "still refuses an allowlist row that stops naming a real read, which is the direction that "
        "matters."),
}


def measured():
    out = subprocess.run(["git", "ls-files", "src"], capture_output=True, text=True, check=True,
                         cwd=ROOT).stdout.split()
    sizes = {}
    for rel in out:
        if not rel.endswith(".py"):
            continue
        path = ROOT / rel
        if not path.is_file():
            continue
        count = len(path.read_bytes().splitlines())
        if count > THRESHOLD:
            sizes[rel] = count
    return sizes


class ModuleSizeLedgerTests(unittest.TestCase):
    def test_the_ledger_is_exactly_the_measured_set(self):
        found = measured()
        self.assertEqual({k: v for k, v in found.items()},
                         {k: value[0] for k, value in LEDGER.items()},
                         "a module crossed or moved along the 1000-line boundary: split it, or "
                         "review the new number here so the ledger stays the measured truth")

    def test_no_module_grew_past_its_recorded_length(self):
        found = measured()
        for rel, (recorded, _kind, _why) in sorted(LEDGER.items()):
            self.assertLessEqual(found.get(rel, 0), recorded,
                                 f"{rel} grew from {recorded} lines; the ledger is a ceiling, not "
                                 "an invitation, so extract the claim data or the seam instead")

    def test_the_next_tier_is_recorded_so_the_trend_is_visible(self):
        out = subprocess.run(["git", "ls-files", "src"], capture_output=True, text=True,
                             check=True, cwd=ROOT).stdout.split()
        near = sorted(((len((ROOT / rel).read_bytes().splitlines()), rel) for rel in out
                       if rel.endswith(".py") and (ROOT / rel).is_file()
                       and 900 < len((ROOT / rel).read_bytes().splitlines()) <= THRESHOLD),
                      reverse=True)
        # Measured at this revision: three modules, integration/oaif/model.py 992,
        # website/overview_pages.py 979, tooling/evidence/master_rtm.py 971. The OAIF consolidation
        # retired the larger members of this tier (`oaif2/model.py`, `oaif_candidate/pin.py`,
        # `oaif_candidate/contract.py` and the 200-era inventory generators), so the count can only go
        # up from here by a new module arriving in the band.
        # Re-measured 2026-12-28: three modules, tooling/verification/oaif6_vendor.py 1000,
        # website/overview_pages.py 979, integration/oaif/edition6_candidate.py 902. The previous
        # reading of this band is the record above; master_rtm.py left it upward at 1,040 with
        # 34714de6 and is now a ledger row, which is the transition this test exists to make visible
        # rather than silent, and `oaif6_vendor.py` arrived at the top of the band from the same
        # consolidation. A module about to cross is still cheaper to split before it does.
        # Re-measured 2026-12-28 in this lane: two modules, website/overview_pages.py 979 and
        # integration/oaif/edition6_candidate.py 902. tooling/verification/oaif6_vendor.py left this
        # band upward at 1,013 with f5046dd6, the same transition recorded above for master_rtm.py, and
        # is now a ledger row rather than a near-miss.
        self.assertLessEqual(len(near), 4, "measured four today; a fifth is a reviewable diff")
        self.assertLessEqual(len(near), 8,
                             f"the 900-1000 tier grew to {len(near)} modules: {near}; a module "
                             "about to cross the threshold should be split before it does")

    def test_every_ledger_entry_states_why_it_is_still_one_file(self):
        for rel, (_lines, kind, why) in sorted(LEDGER.items()):
            self.assertIn(kind, ("claim-data", "generation", "surface"), rel)
            self.assertGreater(len(why), 30, f"{rel} has no real reason recorded")


if __name__ == "__main__":
    unittest.main()
