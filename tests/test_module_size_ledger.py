# SPDX-License-Identifier: Apache-2.0
"""Refuse a new 1000+-line module and refuse any growth of the six that exist [Z1-008].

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
    "src/engineering/tooling/verification/oaif200_cross_repo_inventory.py": (
        1098, "generation", "walks the vendored OAIF candidate and emits the cross-repo "
        "inventory; the claim data it compares against (DECLARED_FLOOR, DECLARED_SITES, the "
        "record paths and the census floors) moved to "
        "tooling/verification/oaif200_inventory/claims.py at the PRD-186 seam, which took this "
        "from 1532 measured lines; the remainder is the derivation and the gate"),
    "src/engineering/local_exchange/studio_desktop.py": (
        1477, "surface", "the H0 desktop surface; the row calls for per-concern seams, not a move"),
    "src/engineering/tooling/verification/aggregate_verification.py": (
        1267, "generation", "aggregates the verification record set into the committed aggregate"),
    "src/engineering/integration/oaif_candidate/pin.py": (
        1149, "claim-data", "carries the pinned candidate identity and vendor subset the "
        "consumer gate reads"),
    "src/engineering/tooling/publication/check_terminology.py": (
        1118, "generation", "publishes the terminology register and the PDF extraction surface"),
    "src/engineering/tooling/verification/oaif_format_tokens.py": (
        1100, "generation", "--write publishes the format-token coverage register from the "
        "vendored authority"),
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
        # Measured at this revision: oaif2/model.py 992, website/overview_pages.py 979,
        # tooling/evidence/master_rtm.py 978, integration/oaif_candidate/contract.py 961.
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
