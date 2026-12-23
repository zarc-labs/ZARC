# SPDX-License-Identifier: Apache-2.0
"""Derive ZARC's cross-repo OAIF-revision inventory and gate its currency.

Campaign residual M15 recorded that ``docs/governance/oaif-2.0.0-stale-reference-inventory-2026-12-19.json``
made a universal coverage claim -- "Every tracked file that names an OAIF revision is
named by a row in this register" -- with nothing that derived the claim from the tree and
nothing that executed it. Measured by hand afterwards (that record's own
``coverage_recheck_2026-12-19`` block, RC-1) 26 of 58 prefix-naming files at pre-main tip
appeared in no row, and the totals logged in ``sweep_scope.measured_at_repair`` did not
reproduce at the revision the record declares. This module replaces the hand sweep.

What it derives, from ``git ls-files`` at the working tree only:

* ``REVISION_PREFIX`` -- a tracked path whose bytes contain a declared OAIF revision
  prefix, taken from the explicit floor plus revisions read out of tracked authority
  records, so the set moves when authority moves instead of freezing a list;
* ``RETIRED_LAYOUT`` -- a tracked path that carries a quoted literal naming a top-level
  OAIF root the frozen candidate deletes. The root vocabulary is parsed out of
  ``src/engineering/integration/oaif_candidate/checkout.py`` -- the retirement checker
  itself -- so the class cannot silently shrink when the checker is edited (M20/RC-4:
  the committed register contains retired-layout rows the prefix sweep cannot see);
* ``OAIF_ADJACENT_REVISION`` -- a 40-hex token sharing a line with ``zarc-labs/OAIF``.
  Any such token that is in neither the floor nor the derived set is a fail-closed class
  (M21) and must be declared before the inventory will render.

Every 40-hex token that reaches the record carries ``resolves_in``: the repository the
object actually lives in, and its git object kind. That exists because residual RC-5
found a previous record attributing ``7f8a8f6c1c0f5b8771669bcde989529844f79cf4`` to
"ZARC origin/main, 105 commits ahead" when it resolves in ``zarc-labs/OAIF``. Attributing
a revision to a repository is now a field the gate reads, not a clause in prose: any
token declared ``zarc-labs/ZARC`` is re-checked against this repository's own object store
on every run, and the two ZARC commits that the declared floor was wrong about
(``b4def253...``) are recorded as ``oaif_revision: false`` rather than dropped.

Modes:

    --write   publish the derived inventory
    --check   re-derive, compare, and fail; reads only, never writes
    --print   render to stdout without touching the tree
    --verify-checkout  additionally resolve declared tokens against a sibling checkout

``--check`` exits 0 only when the committed bytes equal the derived bytes, no row is
unadjudicated, the row count equals the derived denominator, every floor token is a
lowercase 40-hex object the declared repository agrees with, every citation the
register makes to a tracked path still names a tracked path, and every authority
document the derivation read still matches the sha256 the record pins for it. It
exits 1 on a concluded gate violation and 2 when a measurement refused to conclude.
The check path runs with ``pathlib.Path.write_text``/``write_bytes``/``mkdir``
replaced by a refusal, so a future edit that adds a write to ``--check`` fails with
that message instead of silently dirtying the tree.

Two fail-closed classes exist because prose alone was demonstrably not enough:

* an OAIF-adjacent 40-hex token in neither the declared floor nor the derived
  authority set (M21) refuses the run until it is adjudicated by name;
* a "<repository> revision <40-hex>" claim in the stale-reference register that the
  measured attribution contradicts (RC-5) refuses the run unless it is adjudicated by
  pointer, token and claimed repository. One such claim is live in the committed
  record and is published as a residual rather than repaired here: SR-32 calls
  ``73d355b2482d28bbabbd282f162abfd85e93f979`` a ZARC revision; it is a commit in
  zarc-labs/OAIF and there is no such object in this repository.

Limits of this control, stated rather than implied:

* It measures ZARC's tree only. Studio's own scope is policed by
  ``tools/oaif200-stale-reference-scan.mjs`` in that repository.
* It records which repository a revision resolves in from a declaration whose evidence is
  a citation in this tree. Only ``zarc-labs/ZARC`` claims are re-verified on every run,
  because only this object store is guaranteed present. ``--verify-checkout`` re-resolves
  a supplied checkout and is the mode that proves the non-ZARC declarations.
* "Every tracked file" means every path ``git ls-files`` lists that this process can read;
  unreadable paths are counted in ``denominator.unreadable_paths`` and fail the run.
* A row's disposition is a classification of a reference, not an approval, an admission, a
  cutover or an acceptance, and no reviewer or review date is recorded here; none was supplied.
"""
from __future__ import annotations

import argparse
import ast
import contextlib
from engineering.local_exchange.serialization import sha256_bytes
import functools
import json
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
#: Repository-relative POSIX strings, not Path objects: these values are published in the record
#: and printed in gate messages, and a separator that depends on the platform that ran --write
#: would make the record drift on every other one. git ls-files speaks forward slashes; so does this.
SOURCE_REGISTER = "docs/governance/oaif-2.0.0-stale-reference-inventory-2026-12-19.json"
INVENTORY = "docs/governance/oaif-200-cross-repo-inventory-2026-12-19.json"
RETIREMENT_CHECKER = "src/engineering/integration/oaif_candidate/checkout.py"

SCHEMA = "zarc.oaif-200-cross-repo-inventory/1"

RECORD_CLASS = (
    "Derived inventory of tracked ZARC paths that name an OAIF revision or an OAIF top-level "
    "root the frozen 2.0.0 candidate deletes, with the repository each named revision resolves "
    "in. Generated; not hand-edited. It is not an approval, an admission, a qualification, a "
    "cutover or an acceptance record, and it records no reviewer, approver or review date."
)
PROVENANCE = "DELEGATED_AGENT_EXECUTED_2026-12-19"
AUTHORITY = "zarc-labs/ZARC"
ZARC = "zarc-labs/ZARC"
OAIF = "zarc-labs/OAIF"
STUDIO = "zarc-labs/ZARC-Studio"
KNOWN_REPOSITORIES = (ZARC, OAIF, STUDIO)

HEX40 = re.compile(r"\b[0-9a-f]{40}\b")
HEX8 = re.compile(r"\b[0-9a-f]{8}\b")
#: Case-insensitive and byte-based: the sweep reads blobs, and `zarc-labs/OAIF` is the only
#: slug the tracked tree uses for the OAIF repository (measured 2026-12-19: 52 tracked files,
#: 184 occurrences; the historical slug `zarc-labs/oais-central` appears in zero tracked files,
#: so widening the pattern for it would add no coverage and only noise).
OAIF_MENTION_SOURCE = r"github\.com/zarc-labs/OAIF|zarc-labs/OAIF|/OAIF\.git"
OAIF_MENTION = re.compile(OAIF_MENTION_SOURCE, re.I)
OAIF_MENTION_B = re.compile(OAIF_MENTION_SOURCE.encode(), re.I)
#: Most specific repository word first: `ZARC` is a prefix of `ZARC-Studio`, and the alternation
#: must attribute the longer name before it can mistake it for the shorter one.
PROSE_REVISION_CLAIM = re.compile(
    r"(zarc-labs/ZARC-Studio|zarc-labs/ZARC|zarc-labs/OAIF|ZARC-Studio|ZARC|OAIF)"
    r"\s+revisions?\s+([0-9a-f]{40})", re.I)
QUOTED_ROOT = re.compile(r"""["'`](?:(?:\.\./)?OAIF/|root\s*/\s*)?([A-Za-z][A-Za-z0-9._-]*)/""")

# A census that read nothing must not report a clean tree. Same shape as the positive
# control in oaif200_reference_sweep.py and oaif200_token_census.py: an earlier sweep of
# this estate silently swept 0 files and would have reported "zero findings".
MIN_TRACKED_PATHS = 1500
MIN_ROWS = 40
#: The published inventory cites the revision tokens it adjudicates, so its own bytes are one of
#: the swept inputs. A write therefore converges rather than completing in one pass; this is the
#: bound past which non-convergence is reported as a measurement failure instead of looping.
MAX_WRITE_PASSES = 4

# ---------------------------------------------------------------------------
# Revision set: declared floor + additions derived from tracked authority records
# ---------------------------------------------------------------------------

#: Explicit floor. Every revision the OAIF 2.0.0 campaign has treated as an OAIF
#: revision, including every superseded candidate revision, is listed here by name.
#: ``oaif_revision`` is false where the committed register listed the token among the
#: OAIF revision prefixes but the object does not resolve in zarc-labs/OAIF: that is the
#: RC-5 class of error, recorded in machine-readable form instead of repeated in prose.
DECLARED_FLOOR: tuple[dict, ...] = (
    {"full": "9040bd3f0000dbefe908f42ac562205a54b2f9c0", "oaif_revision": True,
     "identity": "OAIF 0.1.0-candidate.1 review candidate, the live authorized REVIEW_ONLY pin",
     "evidence": "docs/oaif-review-pin.json candidate_commit with candidate_repository zarc-labs/OAIF"},
    {"full": "3ccaa7a41f660ab4ba79da8fa35d23bc502d4b01", "oaif_revision": True,
     "identity": "OAIF revision cited by the governed-history and provider-graph consumers",
     "evidence": "docs/governance/oaif-2.0.0-stale-reference-inventory-2026-12-19.json revision_census"},
    {"full": "0741c52b534628dc2db5bd291031c0db177e5a1f", "oaif_revision": True,
     "identity": "OAIF revision cited by the numeric and consumer-review gates",
     "evidence": "docs/governance/oaif-2.0.0-stale-reference-inventory-2026-12-19.json revision_census"},
    {"full": "0ca442da3ea61d6a2673d86fd63c2f3dbef164bb", "oaif_revision": True,
     "identity": "OAIF revision bound by the component-ownership registry and zero-legacy inventory",
     "evidence": "docs/governance/oaif-2.0.0-stale-reference-inventory-2026-12-19.json revision_census"},
    {"full": "f235db18928c68dc77ad7c9b0363644cc68cb1d1", "oaif_revision": True,
     "identity": "OAIF revision reached by the owner codename cutover merge",
     "evidence": "docs/governance/zero-legacy-migration-inventory.json"},
    {"full": "1312fb79818a106117817c417e26739ad7a5cd56", "oaif_revision": True,
     "identity": "OAIF revision recorded in the 2026-12-16 pin-parity audit snapshots",
     "evidence": "docs/governance/audit-snapshots/2026-12-16-oaif-pin-parity-review.json"},
    {"full": "932cdee7d47ff94adbf844ca27daca90bb932a30", "oaif_revision": True,
     "identity": "frozen OAIF 2.0.0 review candidate, the revision this campaign measures",
     "evidence": "docs/oaif-2.0.0-candidate-pin.json candidate_commit with candidate_repository zarc-labs/OAIF"},
    {"full": "0ba23e3cd3ebc0c19d977a0f68136360b3fefd78", "oaif_revision": True,
     "identity": "upstream OAIF baseline source_revision behind the vendored 2.0.0 manifest",
     "evidence": "docs/oaif-2.0.0-candidate-pin.json upstream_declared_source_revision"},
    {"full": "49a4276d81e5dba1184b37d3e47157c99d182972", "oaif_revision": True,
     "identity": "OAIF pull-request head that was merged to make the 2.0.0 freeze commit",
     "evidence": "docs/governance/oaif-2-0-0-candidate-pin.json upstream.parents.second_pr_head"},
    {"full": "d5e841f82bcedac9b63a7b71b7390f444e53927f", "oaif_revision": True,
     "identity": "OAIF revision that ZARC's own consumption pin bound before the 2.0.0 candidate",
     "evidence": "docs/governance/oaif-2.0.0-stale-reference-inventory-2026-12-19.json revision_census"},
    {"full": "b4def253042963a69392ce7fc6810441f5b57d59", "oaif_revision": False,
     "resolves_in": ZARC, "object_kind": "commit",
     "identity": "ZARC source snapshot named by the consumer-integration review; listed among "
                 "sweep_scope.revision_prefixes_searched in the stale-reference inventory, "
                 "where it is not an OAIF revision",
     "evidence": "git cat-file -t b4def253... -> commit in zarc-labs/ZARC and absent from zarc-labs/OAIF; "
                 "src/engineering/tooling/verification/check_oaif_consumer_review.py ZARC_SOURCE"},
)

#: Tracked records whose 40-hex values are OAIF revisions by construction. Read structurally
#: (JSON pointer paths), not by regex over the whole file, so a hash quoted in prose cannot
#: enter the active revision set by accident.
DERIVED_POINTERS: tuple[tuple[str, str, str], ...] = (
    ("docs/oaif-review-pin.json", "candidate_commit", "live authorized OAIF review candidate"),
    ("docs/oaif-2.0.0-candidate-pin.json", "candidate_commit", "frozen OAIF 2.0.0 review candidate"),
    ("docs/oaif-2.0.0-candidate-pin.json", "upstream_declared_source_revision",
     "upstream baseline source revision behind the vendored manifest"),
    ("docs/oaif-2.0.0-candidate-pin.json", "staleness.upstream_main_commit",
     "OAIF main at the dated staleness measurement"),
    ("docs/oaif-2.0.0-candidate-pin.json", "staleness.upstream_pre_main_commit",
     "OAIF pre-main at the dated staleness measurement"),
    ("docs/governance/oaif-2-0-0-candidate-pin.json", "upstream.revision",
     "OAIF freeze merge commit declared by the governance candidate pin"),
    ("docs/governance/oaif-2-0-0-candidate-pin.json", "supersedes.oaif_revision",
     "OAIF revision the governance candidate pin records as superseded"),
)
#: Keyed revision fields inside the source register's `subject` block. Their repository comes from
#: the sibling `subject.repository` field, which this derivation requires to read zarc-labs/OAIF, so
#: the attribution is data and not a sentence. This is where RC-5 actually lives: the register
#: records `origin_main = 7f8a8f6c1c0f5b8771669bcde989529844f79cf4` under a `zarc-labs/OAIF` subject
#: and `origin_main_ahead_by: 105`, and a prior record turned that same pair of facts into the prose
#: "ZARC origin/main, 105 commits ahead". Reading the block instead of the prose is what stops the
#: next such sentence from being believed.
SUBJECT_STATE_POINTERS: tuple[tuple[str, str], ...] = (
    ("frozen_reference_commit", "OAIF frozen 2.0.0 review-candidate commit"),
    ("remote_state_measured.origin_main",
     "OAIF origin/main at the register's dated remote-state measurement"),
    ("remote_state_measured.origin_pre_main",
     "OAIF origin/pre-main at the register's dated remote-state measurement"),
)

#: A keyed bound-revision record: the field NAME states the repository, so the attribution is
#: read from a structure rather than inferred from prose. This is the structural answer to
#: RC-5 -- the reason a prior record could call an OAIF commit "ZARC origin/main" is that the
#: repository lived in the sentence, not in the data. 8-hex values are skipped: an abbreviated
#: id cannot be resolved without inventing a branch read.
BOUND_REVISION_RECORDS: tuple[tuple[str, str], ...] = (
    ("docs/governance/oaif-200-compatibility-matrix-2026-12-19.json", "bound_revisions"),
    ("docs/governance/oaif-200-candidate-migration-register-2026-12-19.json", "bound_revisions"),
)
#: Key tokens naming a repository, most specific first: a field called
#: `zarc_labs_ZARC_Studio_main` contains "zarc" twice and "studio" once, and the more specific
#: token wins. `oaif_revision` resolves to OAIF for the same reason.
REPOSITORY_KEY_TOKENS = (("studio", STUDIO), ("oaif", OAIF), ("zarc", ZARC))

#: Prefixes the stale-reference register counts in `sweep_scope.revision_prefixes_searched` that
#: this generator measures as NOT being OAIF revisions. A live instance of the RC-5 class found
#: while building this tool: `b4def253042963a69392ce7fc6810441f5b57d59` sits among ten OAIF
#: revision prefixes in that list, but it is `ZARC_SOURCE` in
#: src/engineering/tooling/verification/check_oaif_consumer_review.py -- a zarc-labs/ZARC commit
#: that is absent from the zarc-labs/OAIF object store (measured: `git cat-file -t` resolves it
#: as a commit here, and the register's own candidate-repository checks exclude it from OAIF).
#: It stays searched by this inventory only as a ZARC object, so a ZARC merge commit can never be
#: counted as evidence that a document names an OAIF revision. Any new entry here is a decision;
#: an unadjudicated one is a refusal.
REGISTER_CLAIMS_NOT_OAIF_REVISIONS: tuple[dict, ...] = (
    {"prefix": "b4def253", "full": "b4def253042963a69392ce7fc6810441f5b57d59",
     "resolves_in": ZARC, "object_kind": "commit",
     "reason": "the ZARC source snapshot the consumer-integration review measured; the register "
               "sweeps it for coverage but it is not an OAIF revision, and any claim that a row "
               "naming it evidences OAIF-revision exposure is wrong"},
)

#: Prose attributions in the dated register that this generator measures differently, adjudicated
#: by name. RC-5's defect was a repository living in the sentence rather than in the data, and that
#: defect is still live in the committed record: SR-32 says "bound to ZARC revision
#: 73d355b2482d28bbabbd282f162abfd85e93f979" while the token resolves in zarc-labs/OAIF as a commit
#: and is ABSENT from this repository's object store (measured 2026-12-19: `git cat-file -t` exits
#: 128 here, returns `commit` in the sibling OAIF checkout). This generator does not own that
#: record and does not rewrite a dated one, so the contradiction is carried here -- with the
#: correction its owner must apply -- and any *other* contradiction refuses the run.
PROSE_CLAIM_ADJUDICATIONS: tuple[dict, ...] = (
    {"pointer": "references[31].asserts", "token": "73d355b2482d28bbabbd282f162abfd85e93f979",
     "claimed_repository": ZARC, "measured_resolves_in": OAIF, "measured_object_kind": "commit",
     "register_row": "SR-32",
     "correction": "the row's `asserts` prose must read 'bound to OAIF revision 73d355b2...' -- the "
                   "token is the Source Revision of the Repository=OAIF rows in "
                   "docs/governance/master-task-register.csv, it is a commit in zarc-labs/OAIF, and "
                   "no such object exists in zarc-labs/ZARC. The sentence attributes the revision to "
                   "the wrong repository; this register records the measurement, the stale-reference "
                   "register owner applies the wording.",
     "residual": True},
)

# ---------------------------------------------------------------------------
# Adjacent 40-hex tokens: the M21 fail-closed class, adjudicated by name
# ---------------------------------------------------------------------------

#: Every 40-hex token measured sharing a line with an OAIF mention that is neither a floor
#: entry nor a derived addition. ``resolves_in`` and ``object_kind`` are required: a git blob
#: or tree is an object identity, not a revision, and treating one as a branch head is the
#: RC-5 defect. ``note`` states what the citation is asserting.
DECLARED_ADJACENT: tuple[dict, ...] = (
    {"full": "03d5b7f976e3328ef672dcadb142975cbab56c7e", "resolves_in": OAIF, "object_kind": "tree",
     "note": "an OAIF tree object cited as a structural migration identity in "
             "docs/governance/zero-legacy-migration-inventory.json; a tree, not a revision"},
    {"full": "06a2948302943e924b780a64076124cd7983a967", "resolves_in": OAIF, "object_kind": "commit",
     "note": "the OAIF `main` branch tip as measured 2026-12-23, recorded in "
             "docs/governance/oaif-binding-catalog-delta-2026-12-23.json as the revision whose "
             "binding catalog was observed, and named again 2026-12-23 by UPSTREAM_OBSERVATION_REVISION "
             "in src/engineering/tooling/verification/oaif_format_tokens.py with its reproduction in the "
             "upstream_dialect_observation block of docs/governance/"
             "oaif-200-format-token-coverage-2026-12-19.json; it is the dialect 4.0.0 generation ZARC "
             "does NOT pin -- consumer_cutover is NOT_AUTHORIZED upstream. A branch head, so it decays: "
             "re-measure with `git ls-remote --heads origin main` rather than treating it as an authority"},
    {"full": "0ce8f09c4cec45225bcf5a1b6b49b0d67f09c5cc", "resolves_in": OAIF, "object_kind": "commit",
     "note": "OAIF commit recorded against task ZL-OA-F-d1bdb4c7 inside the immutable "
             "2026-12-16 task-register branch snapshot"},
    {"full": "1509cca0b42bbcb44c401b0cf739784654e48b88", "resolves_in": OAIF, "object_kind": "blob",
     "note": "an OAIF blob identity inside the immutable 2026-12-16 task-register branch snapshot"},
    {"full": "1d8ac911d37173dacdb1122472ed6b91315c8fb4", "resolves_in": OAIF, "object_kind": "blob",
     "note": "gh api repos/zarc-labs/OAIF/git/blobs/... digest citation in "
             "docs/governance/zero-legacy-migration-inventory.json; blob content identity"},
    {"full": "20c089c4c4a4a0a66611e7da9833aeb153c35f2c", "resolves_in": OAIF, "object_kind": "blob",
     "note": "an OAIF blob identity inside the immutable 2026-12-16 task-register branch snapshot"},
    {"full": "5fd488ef1a510f5e6ad80c6960e6c78e4d3a03e4", "resolves_in": OAIF, "object_kind": "commit",
     "note": "OAIF commit recorded against task ZL-OA-GH-56 in the immutable audit snapshot"},
    {"full": "6724cbacfdce9e04fba6f257abe58d9b85117a29", "resolves_in": OAIF, "object_kind": "commit",
     "note": "the OAIF `main` branch tip as measured 2026-12-21T15:45Z, recorded in "
             "docs/governance/delegated-decisions-2026-12-21-studio-vsim-handbacks.md as the base of "
             "that record's OAIF block; a branch head, so it decays -- re-measure with "
             "`git ls-remote --heads origin main` rather than treating it as a pinned revision"},
    {"full": "69285762bd0720a38ba51d8f2b89a501153d3cf2", "resolves_in": OAIF, "object_kind": "tree",
     "note": "the candidate tree object at 932cdee7..., recorded as candidate_tree in "
             "docs/oaif-2.0.0-candidate-pin.json and re-measured in the compatibility matrix"},
    {"full": "706d8f5c72bcad1e53f7dc3900a9f7071e8565ba", "resolves_in": OAIF, "object_kind": "commit",
     "note": "OAIF commit recorded against task ZL-OA-AUD-OA-20261216-04 in the audit snapshot"},
    {"full": "711aa5efeac5fb12594b1fc7866410d7ef9a03da", "resolves_in": OAIF, "object_kind": "commit",
     "note": "OAIF commit named in the candidate migration register's bound revisions"},
    {"full": "7329f2f7836c3fcccc81b54131b2885b65862d11", "resolves_in": OAIF, "object_kind": "commit",
     "note": "OAIF commit recorded against task ZL-ZR-GH-1231-C3 in the audit snapshot"},
    {"full": "73d355b2482d28bbabbd282f162abfd85e93f979", "resolves_in": OAIF, "object_kind": "commit",
     "note": "OAIF commit cited in master-task-register.csv and the audit snapshot"},
    {"full": "8fa0ffbf70929516c92861266d5f5f60a8729dfd", "resolves_in": OAIF, "object_kind": "commit",
     "note": "upstream's own bytes: docs/upstream/oaif-2.0.0/governance/verification.md names the "
             "exact input revision of a cited upstream CI run"},
    {"full": "97fffc2e0c8e5eef5d4238cbb52986912f7bc07c", "resolves_in": OAIF, "object_kind": "commit",
     "note": "OAIF commit recorded against the numeric boundary regression task in the audit snapshot"},
    {"full": "b284f0746d1d5e528e267bfa343258e3a6a04625", "resolves_in": OAIF, "object_kind": "commit",
     "note": "OAIF commit recorded against task ZL-OA-AUD-OA-20261216-04 in the audit snapshot"},
    {"full": "b8aed731632fd5cd01913f377340f333981b3b7f", "resolves_in": OAIF, "object_kind": "commit",
     "note": "OAIF branch tip recorded in docs/governance/branch-consolidation-2026-12-16.md"},
    {"full": "bc2ca2651c17f9b68de5eb6dfb3790eace666c37", "resolves_in": OAIF, "object_kind": "blob",
     "note": "an OAIF blob identity inside the immutable 2026-12-16 task-register branch snapshot"},
    {"full": "dcc9a54b5ea63f7aa67187367234aa5ee2483c3a", "resolves_in": OAIF, "object_kind": "commit",
     "note": "OAIF cutover branch tip recorded in docs/governance/branch-consolidation-2026-12-16.md"},
    {"full": "e47e1b8f9bd6057b4dcff59914f5a590a2d780ef", "resolves_in": OAIF, "object_kind": "commit",
     "note": "OAIF commit recorded in docs/governance/branch-consolidation-2026-12-16.md"},
    {"full": "e98b5a97e7e81e5d7fcae9c580726ab328e3ae3e", "resolves_in": OAIF, "object_kind": "commit",
     "note": "OAIF salvage checkpoint recorded in docs/governance/branch-consolidation-2026-12-16.md"},
    {"full": "ef17a66aea4815f6237a904bb613822241308108", "resolves_in": OAIF, "object_kind": "blob",
     "note": "an OAIF blob identity inside the immutable 2026-12-16 task-register branch snapshot"},
    {"full": "fbac72b76775f5001e6be798458d446cb5586ff7", "resolves_in": OAIF, "object_kind": "blob",
     "note": "an OAIF blob identity inside the immutable 2026-12-16 task-register branch snapshot"},
    {"full": "ffae808df204c18f523dfec197e0112c4e28d9f4", "resolves_in": OAIF, "object_kind": "blob",
     "note": "an OAIF blob identity cited in docs/governance/zero-legacy-migration-inventory.json"},
    {"full": "708d578848f4400a84c175481a7f8ed420773a37", "resolves_in": ZARC, "object_kind": "commit",
     "note": "ZARC main, named in the same sentence as an OAIF citation by the RC-5 finding itself"},
    {"full": "f59ae7277c2eebd45e4fe47b7fa6826c22af6a24", "resolves_in": ZARC, "object_kind": "commit",
     "note": "ZARC pre-main tip at the coverage recheck, named beside an OAIF citation"},
)

# ---------------------------------------------------------------------------
# Retired-layout vocabulary
# ---------------------------------------------------------------------------

#: Roots that are ZARC/estate paths rather than claims about an OAIF checkout. A literal like
#: `registry/` inside this repository's own prose is not an OAIF reference, so matching it
#: would inflate the denominator with prose. Declared, with a reason, and the gate asserts
#: the derived root set minus this list is what the sweep matched -- the same shape Studio's
#: scanner uses, so narrowing is visible in the record instead of invisible in a glob.
UNMATCHED_ROOTS: tuple[dict, ...] = (
    {"root": "src", "reason": "ZARC's own source root; a quoted `src/` literal is an in-repo path, not an OAIF checkout path"},
    {"root": "docs", "reason": "estate-wide documentation root; matching it is prose noise, measured at 101 of 226 rows in Studio's first pass"},
    {"root": "tests", "reason": "ZARC's own test root, not an OAIF checkout path"},
    {"root": "interfaces", "reason": "ZARC's own contract root, not an OAIF checkout path"},
    {"root": "simulation", "reason": "ZARC's own simulation root, not an OAIF checkout path"},
    {"root": "website", "reason": "ZARC's own site root, not an OAIF checkout path"},
    {"root": "docker", "reason": "ZARC's own container root, not an OAIF checkout path"},
    {"root": "examples", "reason": "shared name: ZARC keeps its own examples/ paths; the vendored OAIF copy is adjudicated by directory, not by string"},
    {"root": "schemas", "reason": "shared name: OAIF 2.0.0 RETAINS schemas/, so it is not evidence of a retired-layout reference"},
    {"root": "specification", "reason": "singular is the 2.0.0 spelling; matching it would report the candidate layout as stale"},
    {"root": "governance", "reason": "shared name: both repositories carry governance/"},
    {"root": "bindings", "reason": "OAIF 2.0.0 retains bindings/, so it is not a retired-root hit"},
    {"root": "build", "reason": "ZARC's generated output directory, not an OAIF root"},
    {"root": "scripts", "reason": "ZARC's own script root, not an OAIF checkout path"},
    {"root": "evidence", "reason": "ZARC's own evidence root, not an OAIF checkout path"},
    {"root": "requirements", "reason": "ZARC's own requirements root, not an OAIF checkout path"},
    {"root": "lab", "reason": "ZARC's own lab root, not an OAIF checkout path"},
    {"root": "core", "reason": "ZARC's own core root, not an OAIF checkout path"},
    {"root": "services", "reason": "ZARC's own services root, not an OAIF checkout path"},
    {"root": "tools", "reason": "a quoted `tools/` literal is an estate path; PR #1563 removed the root tools/ directory this would otherwise name"},
    {"root": "contracts", "reason": "ZARC's own contract root, not an OAIF checkout path"},
    {"root": "architecture", "reason": "ZARC's own architecture root, not an OAIF checkout path"},
    {"root": "sdk", "reason": "a generated mirror root in the sibling repository, not an OAIF checkout path"},
    {"root": "runtime", "reason": "ZARC's own runtime root, not an OAIF checkout path"},
    {"root": "engineeringservices", "reason": "prose token, not a path"},
)

# ---------------------------------------------------------------------------
# Explicit adjudication
# ---------------------------------------------------------------------------

#: Sites the retired-layout class finds that no location rule may judge. The two entries
#: residual M20 names by path are here deliberately: `checkout.py` is the retirement checker
#: and `tests/test_e02_oaif_contract_surface.py` asserts against the retired layout. Neither
#: is excluded; each carries a disposition and the instrument class that says why.
DECLARED_SITES: dict[str, dict] = {
    "src/engineering/integration/oaif_candidate/checkout.py": {
        "disposition": "RETIRE_AFTER_AUTHORIZATION",
        "instrument": "RETIRED_LAYOUT_CHECKER",
        "reason": "This module is the retirement checker: LEGACY_MARKERS, RETIRED_PATHS and "
                  "LAYOUT_LEGACY are the vocabulary it tests a checkout against, consumed at "
                  "classify_checkout(). The literals are load-bearing, so the site stays until "
                  "Milestone B authorises retiring the legacy surface, and it is named here "
                  "because no location rule may infer a disposition for it.",
    },
    "tests/test_e02_oaif_contract_surface.py": {
        "disposition": "RETIRE_AFTER_AUTHORIZATION",
        "instrument": "RETIRED_LAYOUT_ASSERTION",
        "reason": "10 sites in this suite carry quoted retired-layout path literals as negative "
                  "fixtures: they assert that a 2.0.0 checkout does NOT carry specifications/, "
                  "test-vectors/, registry/, conformance/ or candidates/0.1.0-candidate.1, and "
                  "that the five-state refusal taxonomy cannot claim 'retired' while "
                  "specifications/ exists. The retired names are the content of the assertion, "
                  "so the suite is not stale prose; it retires with the legacy surface. The fifth "
                  "state, 'unpinned-generation', is the defect #1662 repair: a checkout in the "
                  "candidate layout that attests a generation this repository does not pin is "
                  "refused on its own facts, and no retired-path assertion is evaluated against it.",
    },
    "tests/test_oaif2_conformance_corpus.py": {
        "disposition": "PRESERVE_AUTHORIZED_PATH",
        "instrument": "UPSTREAM_CORPUS_OBSERVATION",
        "reason": "This suite names conformance/ because it scores ZARC's canonical core against "
                  "OAIF's published canonicalisation corpus, read from the observed sibling "
                  "revision's object store at test time. It is not a stale reference and it is "
                  "not a pin: no vector byte is vendored, copied into docs/upstream/oaif-2.0.0/ or "
                  "added to docs/governance/oaif-2-0-0-candidate-pin.json, so the site survives a "
                  "cutover unchanged and refusing it here would delete the only evidence that "
                  "ZARC reproduces upstream's shipped canonical bytes.",
    },
    # The five sites below are named by neither register. They were found by this sweep, which is
    # the evidence that the committed register's coverage claim could not be verified before it:
    # each one is a live, current reference to the frozen candidate revision, recorded here with
    # the line measured rather than asserted.
    "NOTICE": {
        "disposition": "MIGRATED_CANDIDATE",
        "instrument": "VENDORED_COPY_PROVENANCE",
        "reason": "NOTICE:49 states the vendored docs/upstream/oaif-2.0.0/ subset is taken at the "
                  "frozen review-candidate revision 932cdee7d47ff94adbf844ca27daca90bb932a30 and "
                  "is byte-fixed by governance/baseline-2.0.0.json. That is the current revision, "
                  "not a superseded one: the reference is the attribution itself, so it is kept. "
                  "No register named this site.",
    },
    "REUSE.toml": {
        "disposition": "MIGRATED_CANDIDATE",
        "instrument": "VENDORED_COPY_PROVENANCE",
        "reason": "REUSE.toml:57 annotates docs/upstream/oaif-2.0.0/** with "
                  "'zarc-labs/OAIF contributors (upstream states no explicit copyright line at "
                  "932cdee7)'. The revision is the licensing measurement's input, so the line is "
                  "current and load-bearing for the REUSE gate. No register named this site.",
    },
    "docs/standards/naming-exceptions.json": {
        "disposition": "MIGRATED_CANDIDATE",
        "instrument": "VENDORED_COPY_PROVENANCE",
        "reason": "29 naming-exception rationales (measured 2026-12-19; first at line 192) each "
                  "record that the file is 'Vendored byte-for-byte from the pinned OAIF 2.0.0 "
                  "candidate (932cdee7...)' and that the filename is fixed by the upstream "
                  "integrity record. The revision names the authority for the exception; changing "
                  "it would falsify the justification. No register named this site.",
    },
    "src/engineering/tooling/governance/reconcile_master_task_register.py": {
        "disposition": "CANDIDATE_REPOINT",
        "instrument": "MEASUREMENT_TOOL_SOURCE_PIN",
        "reason": "Line 743 writes source_pins.OAIF = \"73d355b2\" into the reconciliation "
                  "analysis, an 8-hex abbreviation of the pre-2.0.0 OAIF revision "
                  "73d355b2482d28bbabbd282f162abfd85e93f979 -- the same stale anchor SR-32 counts "
                  "96 mentions of in master-task-register.csv, which this tool reconciles. The "
                  "constant is a value the tool emits, not a fixture, so it repoints to the "
                  "frozen candidate together with the register re-derivation the register owner "
                  "authorises; this register does not perform that step. No register named this "
                  "source file.",
    },
    "tests/test_e02_oaif_consumer.py": {
        "disposition": "MIGRATED_CANDIDATE",
        "instrument": "AUTHORITY_SHAPE_FIXTURE",
        "reason": "Line 625 defines PIN_REVISION = \"932cdee7...\" for write_pin(), which builds a "
                  "synthetic authority record so the consumer resolver is tested against the "
                  "2.0.0 pin shape; the file's own docstring states the real pin lives elsewhere. "
                  "The constant names the current candidate and asserts nothing about which "
                  "revision is authorised, so it is kept. No register named this site.",
    },
    # This one is named by the candidate-migration register's RI-03 discussion but by no row of
    # either register, so no rule could adopt a disposition for it and the sweep found it unadjudicated.
    # This record is a row of itself once it is tracked: it names every token it adjudicates. The
    # DATED_RECORD rule would classify it HISTORICAL_IMMUTABLE, which is false -- --write rewrites
    # it -- so it is adjudicated here instead.
    INVENTORY: {
        "disposition": "MIGRATED_CANDIDATE",
        "instrument": "SELF_DERIVED_RECORD",
        "reason": "The derived inventory cites each revision token it adjudicates, so the sweep "
                  "matches its own bytes. It is regenerated by --write and gated by --check, never "
                  "hand-edited; the authority_digests block it publishes states which bytes the "
                  "revision set was read from.",
    },
    "src/engineering/tooling/governance/ownership_registry.py": {
        "disposition": "MIGRATED_CANDIDATE",
        "instrument": "BOUND_REVISION_AUTHORITY_MAP",
        "reason": "This is the only consumer of docs/governance/component-ownership-registry.json "
                  "and it names two OAIF bands deliberately: line 78 records that `specification/` "
                  "is absent at 0ca442da and present at 932cdee7 (the measurement migration-register "
                  "row RI-03 was corrected against on 2026-12-19), and BOUND_REVISION_REPOSITORIES "
                  "at line 81 maps both `oaif` and `oaif_2_0_0_frozen_review_candidate` to "
                  "zarc-labs/OAIF so a foreign path is resolved at every band citing that repository. "
                  "Its own comment states the gate never rewrites the historical anchor. Naming the "
                  "candidate band is a current attribution, not a stale reference, and no row of "
                  "either register adjudicates this file.",
    },
    # Added 2026-12-19 by the cross-repository duplication baseline extension (PR #1589). The
    # sweep flagged this path only after that extension wrote the vendoring measurement into it;
    # the file itself is a live gate input, not a dated capture, so no location rule may classify it.
    "docs/governance/prog-e/duplication-cross-repo-baseline.json": {
        "disposition": "MIGRATED_CANDIDATE",
        "instrument": "VENDORED_COPY_PROVENANCE",
        "reason": "Line 13 -- the extension.verification string -- carries all 3 mentions of "
                  "932cdee7 (two full 40-hex, one bare prefix), each stating which OAIF revision "
                  "the accounted vendored bytes were measured against: 43 docs/upstream/oaif-2.0.0 "
                  "paths whose HEAD blobs equal the candidate blobs at 932cdee7d47ff94adbf844ca27"
                  "daca90bb932a30, and 42 oaif_candidate/vectors/oaif200-candidate paths whose "
                  "vendor-manifest origin_commit is the same revision. This file is the baseline "
                  "consumed by .github/scripts/check_duplication_baseline.py and gated by "
                  "tests/test_duplication_baseline_gate.py, so the revision is the authority for a "
                  "live accounting claim rather than stale prose: changing it would falsify which "
                  "bytes the 134 zarc_paths describe. The token resolves in zarc-labs/OAIF (object "
                  "kind commit, source declared floor, i.e. docs/oaif-2.0.0-candidate-pin.json), "
                  "which is the current candidate, so nothing here supersedes or repoints. No row "
                  "of either register names this path.",
    },
    # Added 2026-12-23 by the dialect-refusal lane, which wrote one unpinned upstream revision into a
    # live source file for the first time. Location rules cannot reach it: the DATED_RECORD rule that
    # absorbs the coverage register does not match a module path, and CANDIDATE_PATH matches only
    # oaif200_-prefixed files in this directory, so the sweep returned UNCLASSIFIED and refused.
    "src/engineering/tooling/verification/oaif_format_tokens.py": {
        "disposition": "PRESERVE_AUTHORIZED_PATH",
        "instrument": "UPSTREAM_DIALECT_OBSERVATION",
        "reason": "Line 135 binds UPSTREAM_OBSERVATION_REVISION to "
                  "06a2948302943e924b780a64076124cd7983a967, and the module is the instrument that "
                  "measures what that revision publishes as OAIF format tokens; the coverage register "
                  "reproduces the constant it reads back. The token is an observation identity, not a "
                  "repoint: it names no authority, accepts no dialect (the contract validator still "
                  "accepts only oaif/2.0.0 and refuses the observed band under rule OAIF2-005) and "
                  "advances no pin. Editing the constant would falsify a committed measurement rather "
                  "than correct stale prose, so the site is preserved and the decay risk is stated in "
                  "the DECLARED_ADJACENT note for this revision. It is not in the candidate authority "
                  "set, so no floor token changes.",
    },
}

#: The instrument classes this module's own adjudications declare. Derived from DECLARED_SITES
#: rather than typed out, so an adjudication cannot be added without its instrument appearing in
#: the published record, and the record states which checker each named site is tested by.
INSTRUMENT_CLASSES = tuple(sorted({site["instrument"] for site in DECLARED_SITES.values()}))

DISPOSITIONS = (
    "MIGRATED_CANDIDATE",
    "PRESERVE_AUTHORIZED_PATH",
    "HISTORICAL_IMMUTABLE",
    "RETIRE_AFTER_AUTHORIZATION",
    "CANDIDATE_REPOINT",
    "BLOCKED_PENDING_APPROVAL",
    "UNCLASSIFIED",
)

# Locations whose disposition is a measurement of this repository, not a guess.
CANDIDATE_PATH = re.compile(
    r"^(src/engineering/integration/oaif_candidate/|src/engineering/tooling/verification/oaif200_"
    r"|docs/upstream/oaif-2\.0\.0/|tests/fixtures/oaif-200/)"
)
CANDIDATE_TEST = re.compile(r"^tests/test_(oaif200_|oaif_candidate_authority)")
RECORD_PATH = re.compile(r"^(docs/governance/|docs/design/|requirements/|\.github/workflows/)")
DATED_RECORD = re.compile(r"-2026-[0-9]{2}-[0-9]{2}")
AUTHORITY_FILES = {
    "docs/oaif-review-pin.json",
    "docs/oaif-review-manifest.json",
    "docs/oaif-2.0.0-candidate-pin.json",
    "docs/governance/oaif-2-0-0-candidate-pin.json",
}


def classify(path: str, hits: dict, named: list[dict]) -> dict:
    """Return {disposition, reason, basis, ...} for one swept path.

    Authority order: an explicit adjudication in this module, then the disposition the
    stale-reference register already recorded for the row(s) naming this path (the citation, not
    a guess, is what makes adopting it defensible), then a measurement of this repository such as
    "this path is vendored upstream bytes". Only then UNCLASSIFIED. Where a rule would be a guess
    the result is UNCLASSIFIED and the gate fails, so a new file that names an OAIF revision
    cannot be absorbed by the nearest location glob. This is the shape Studio's scanner uses and
    the reason it exists: a catch-all that claims a live file reads like a clean sweep.
    """
    declared = DECLARED_SITES.get(path)
    if declared:
        return {"disposition": declared["disposition"], "reason": declared["reason"],
                "basis": "explicit adjudication", "instrument": declared["instrument"]}
    if named:
        dispositions = sorted({entry["disposition"] for entry in named})
        if len(dispositions) > 1:
            return {"disposition": "UNCLASSIFIED",
                    "reason": "the stale-reference rows naming this path disagree about its "
                              "disposition (" + ", ".join(
                                  f"{entry['row']}={entry['disposition']}" for entry in named)
                              + "); reconcile the register instead of letting this generator pick",
                    "basis": "none"}
        return {"disposition": dispositions[0],
                "reason": f"adopted from {', '.join(sorted(e['row'] for e in named))} in "
                          f"{SOURCE_REGISTER}, which adjudicates this site; the citation, its "
                          "status and its resolution are carried in that record",
                "basis": "stale-reference register disposition"}
    if path in AUTHORITY_FILES:
        return {"disposition": "PRESERVE_AUTHORIZED_PATH",
                "reason": "a candidate/review pin record; editing it is the cutover decision, "
                          "which this register does not hold authority to make",
                "basis": "rule"}
    if path.startswith("docs/upstream/oaif-2.0.0/"):
        return {"disposition": "HISTORICAL_IMMUTABLE",
                "reason": "vendored upstream bytes reproduced verbatim under the pinned "
                          "candidate; changing them breaks the vendor digest gate",
                "basis": "rule"}
    if CANDIDATE_PATH.match(path) or CANDIDATE_TEST.match(path):
        return {"disposition": "MIGRATED_CANDIDATE",
                "reason": "part of the additive OAIF 2.0.0 candidate consumption surface; it "
                          "names the frozen revision deliberately and supersedes nothing",
                "basis": "rule"}
    if path.startswith("tests/fixtures/oaif-200/"):
        return {"disposition": "MIGRATED_CANDIDATE",
                "reason": "byte-identical cross-repo candidate fixture", "basis": "rule"}
    if DATED_RECORD.search(path) or path.startswith("docs/governance/audit-snapshots/"):
        return {"disposition": "HISTORICAL_IMMUTABLE",
                "reason": "dated governance or evidence capture, kept verbatim for the revision "
                          "it was taken at; rewriting it would falsify the record",
                "basis": "rule"}
    if CANDIDATE_PATH.match(path):
        return {"disposition": "MIGRATED_CANDIDATE", "reason": "candidate surface", "basis": "rule"}
    if RECORD_PATH.match(path):
        return {"disposition": "UNCLASSIFIED",
                "reason": "names an OAIF revision or a retired root from a governance, design or "
                          "workflow path that no rule above covers; adjudicate it explicitly",
                "basis": "none"}
    return {"disposition": "UNCLASSIFIED",
            "reason": "names an OAIF revision or a retired root and matches no rule; a live "
                      "surface has to be adjudicated by a person, not by the nearest glob",
            "basis": "none"}


class Refused(Exception):
    """A derivation that cannot be trusted to describe the tree."""


@contextlib.contextmanager
def read_only_tree():
    """Make every Python-level write in this process a hard failure.

    This exists because `--check` is a claim about the tool, not a property of it: at least one
    gate in this estate accepts `--check` and writes anyway, which turns a verification run into an
    uncommitted mutation nobody asked for. Rather than assert the absence of a write path, the
    check path runs with the write primitives replaced, so a future edit that adds one fails with
    this message instead of dirtying the tree.
    """
    def refuse(*_args, **_kwargs):
        raise Refused("--check performed a write; the check path must not mutate the tree")

    original = (Path.write_text, Path.write_bytes, Path.mkdir)
    Path.write_text = Path.write_bytes = Path.mkdir = refuse
    try:
        yield
    finally:
        Path.write_text, Path.write_bytes, Path.mkdir = original


def run_git(root: Path, *args: str) -> bytes:
    done = subprocess.run(["git", "-C", str(root), *args], stdin=subprocess.DEVNULL,
                          capture_output=True)
    if done.returncode != 0:
        raise Refused("git " + " ".join(args) + " failed: "
                      + done.stderr.decode("utf-8", "replace").strip()[:300])
    return done.stdout


def tracked_files(root: Path) -> list[str]:
    out = run_git(root, "ls-files", "-z").split(b"\0")
    return sorted(p.decode("utf-8", "replace") for p in out if p)


def load_json(root: Path, rel: str):
    """Parse a tracked authority document. An authority that will not parse is a refusal.

    Found while demonstrating the digest class: the first version let json.JSONDecodeError escape,
    so a truncated register produced a traceback whose exit code was an accident of the interpreter
    rather than a verdict. A gate that crashes cannot distinguish itself from one that failed.
    """
    text = (root / rel).read_text(encoding="utf-8", errors="replace")
    try:
        return json.loads(text)
    except ValueError as error:
        raise Refused(f"authority document {rel} is not valid JSON ({error}); the derivation cannot "
                      "conclude against a record it cannot read") from error


def pointer(document, dotted: str):
    """Read a dotted JSON pointer, integer segments indexing lists. None when absent."""
    node = document
    for part in dotted.split("."):
        if isinstance(node, list):
            if not part.isdigit() or int(part) >= len(node):
                return None
            node = node[int(part)]
        elif isinstance(node, dict):
            if part not in node:
                return None
            node = node[part]
        else:
            return None
    return node


def _repository_of_key(key: str) -> str | None:
    """Resolve a field name to the repository it names; the most specific token wins."""
    tokens = {t for t in re.split(r"[^a-z0-9]+", key.lower()) if t}
    for token, repo in REPOSITORY_KEY_TOKENS:
        if token in tokens:
            return repo
    return None


def _repository_of_value(value) -> str | None:
    """Resolve a `repository`-shaped value such as https://github.com/zarc-labs/ZARC-Studio."""
    if not isinstance(value, str):
        return None
    norm = value.lower()
    hits = [repo for repo in (STUDIO, ZARC, OAIF) if repo.lower() in norm]
    return max(hits, key=len) if hits else None


def _object_kind_of_key(key: str) -> str:
    parts = key.lower().replace("-", "_").split("_")
    for kind in ("tree", "blob", "tag"):
        if kind in parts:
            return kind
    return "commit"


def derive_bound_revisions(root: Path) -> list[dict]:
    """Read keyed bound-revision records and carry the repository out of the key path.

    RC-5's shape was a revision named in prose, where the sentence could be wrong about the
    repository and nothing could check it. These records state the repository in the field name
    or in a sibling `repository` value, so the attribution arrives with the id instead of being
    guessed from the surrounding text. Values are matched whole (`fullmatch`): a hash quoted
    inside a sentence is not a bound revision, and prose can never widen the active set.
    """
    out: list[dict] = []
    for rel, section in BOUND_REVISION_RECORDS:
        document = pointer(load_json(root, rel), section)
        if document is None:
            raise Refused(f"{rel} no longer has a {section} section; the bound-revision "
                          "derivation cannot conclude against it")

        def walk(node, dotted: str, repo: str | None, kind: str) -> None:
            if isinstance(node, dict):
                own = _repository_of_value(node.get("repository"))
                here = own or repo
                for key, value in node.items():
                    if isinstance(value, str) and "repo" in key.lower():
                        here = _repository_of_value(value) or here
                    walk(value, f"{dotted}.{key}" if dotted else key,
                         _repository_of_key(key) or here, _object_kind_of_key(key))
            elif isinstance(node, list):
                for index, value in enumerate(node):
                    walk(value, f"{dotted}[{index}]", repo, kind)
            elif isinstance(node, str) and re.fullmatch(r"[0-9a-f]{40}", node):
                if repo is None:
                    # No attribution: it cannot be claimed as this repository's revision, so it
                    # is left out of the searched set and the same-line rule below forces it into
                    # the fail-closed class if it ever sits beside an OAIF citation.
                    return
                out.append({"full": node, "resolves_in": repo, "object_kind": kind,
                            "oaif_revision": repo == OAIF and kind == "commit",
                            "identity": f"bound revision at {section}.{dotted}",
                            "source": f"derived from {rel} {section}.{dotted}"})

        walk(document, "", None, "commit")
    return out


def derive_subject_state(root: Path) -> list[dict]:
    """Read the register's own `subject` block, whose repository is a field and not a sentence.

    The block is what makes RC-5 checkable: it declares repository zarc-labs/OAIF, names the frozen
    commit, and records the measured origin/main and origin/pre-main heads alongside how far ahead
    they were. A claim about those revisions can now be tested against this structure. If the block
    ever declares a repository other than OAIF, the derivation refuses rather than inheriting the
    assumption.
    """
    subject = pointer(load_json(root, SOURCE_REGISTER), "subject")
    if not isinstance(subject, dict):
        raise Refused(f"{SOURCE_REGISTER} has no subject block; the remote-state revisions this "
                      "campaign measures cannot be read from it")
    declared = _repository_of_value(subject.get("repository"))
    if declared != OAIF:
        raise Refused(f"{SOURCE_REGISTER} subject.repository reads {subject.get('repository')!r}, "
                      f"not {OAIF}; the OAIF remote-state derivation cannot conclude")
    out = []
    for dotted, identity in SUBJECT_STATE_POINTERS:
        value = pointer(subject, dotted)
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{40}", value):
            raise Refused(f"{SOURCE_REGISTER} subject.{dotted} is not a 40-hex id")
        out.append({"full": value, "resolves_in": OAIF, "object_kind": "commit",
                    "oaif_revision": True, "identity": identity,
                    "source": f"derived from {SOURCE_REGISTER} subject.{dotted}"})
    if not isinstance(pointer(subject, "remote_state_measured.origin_main_ahead_by"), int):
        raise Refused(f"{SOURCE_REGISTER} no longer carries origin_main_ahead_by as a count; the "
                      "prose that quotes it as '105 commits ahead' cannot be checked against it")
    return out


def revision_set(root: Path) -> dict:
    """Floor entries plus additions read from tracked authority records."""
    entries: dict[str, dict] = {}

    def add(entry: dict) -> None:
        full = entry["full"]
        if not re.fullmatch(r"[0-9a-f]{40}", full or ""):
            raise Refused(f"revision entry is not a lowercase 40-hex object id: {full!r}")
        prefix = full[:8]
        current = entries.get(prefix)
        if current is None:
            entries[prefix] = dict(entry)
            return
        # Same prefix declared twice: keep the first (floor beats derived) but never let a
        # disagreement about repository membership pass silently.
        for key in ("resolves_in", "object_kind", "oaif_revision"):
            if key in entry and current.get(key) != entry.get(key):
                if current.get(key) is not None:
                    raise Refused(f"{prefix}: derived record and declared floor disagree about {key}")
                current[key] = entry[key]

    for entry in DECLARED_FLOOR:
        add(dict(entry, source="declared floor"))
    for rel, dotted, identity in DERIVED_POINTERS:
        value = pointer(load_json(root, rel), dotted)
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{40}", value):
            raise Refused(f"derived authority pointer {rel}:{dotted} is not a 40-hex id")
        add({"full": value, "oaif_revision": True, "identity": identity,
             "source": f"derived from {rel} {dotted}"})
    for derived in derive_bound_revisions(root):
        add(derived)
    for derived in derive_subject_state(root):
        add(derived)
    for entry in DECLARED_ADJACENT:
        add(dict(entry, source="declared adjacent token", identity=entry["note"]))
    for prefix, entry in sorted(entries.items()):
        entry.setdefault("resolves_in", OAIF)
        entry.setdefault("object_kind", "commit")
        # `oaif_revision` is a consequence of the attribution, not a separate opinion: only a
        # commit in the OAIF repository is a revision of it. Where a record declares the flag,
        # the declaration must agree with what the same record says about the object.
        computed = entry["resolves_in"] == OAIF and entry["object_kind"] == "commit"
        if "oaif_revision" in entry and bool(entry["oaif_revision"]) != computed:
            raise Refused(f"{prefix}: declares oaif_revision={entry['oaif_revision']} while "
                          f"resolving in {entry['resolves_in']} as a {entry['object_kind']}")
        entry["oaif_revision"] = computed
    # The searched revision vocabulary is exactly the OAIF commits. A ZARC or Studio object, or
    # an OAIF tree or blob, is never a revision of OAIF: sweeping it as one is the RC-5 error,
    # and it would have inflated this inventory with every ZARC merge commit in the tree.
    prefixes = sorted(p for p, e in entries.items() if e["oaif_revision"])
    return {"entries": entries, "prefixes": prefixes,
            "all_prefixes": sorted(entries),
            "search_bytes": [p.encode() for p in prefixes],
            "full_bytes": [entries[p]["full"].encode() for p in prefixes]}


def retired_roots(root: Path) -> list[str]:
    """Parse the retirement checker for the retired-path vocabulary it tests against.

    Derived from the module's own AST so the sweep moves when the checker moves. Reading it
    here is why M20's `checkout.py` case is a register-scope miss rather than an exclusion:
    the same constants that make the file a false positive for a naive prefix sweep are the
    vocabulary the sweep needs.
    """
    tree = ast.parse((root / RETIREMENT_CHECKER).read_text(encoding="utf-8"),
                     filename=RETIREMENT_CHECKER)
    values: dict[str, object] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            name = node.targets[0]
            if isinstance(name, ast.Name):
                try:
                    values[name.id] = ast.literal_eval(node.value)
                except ValueError:
                    continue
    missing = [k for k in ("RETIRED_PATHS", "LEGACY_MARKERS") if k not in values]
    if missing:
        raise Refused(f"{RETIREMENT_CHECKER} no longer defines {missing}; the retired-layout "
                      "vocabulary cannot be derived, so the sweep must not conclude")
    collected = set()
    for key in ("RETIRED_PATHS", "LEGACY_MARKERS"):
        for literal in values[key]:  # type: ignore[operator]
            if isinstance(literal, str) and "/" in literal:
                collected.add(literal.split("/", 1)[0])
            elif isinstance(literal, str) and literal and "/" not in literal:
                collected.add(literal)
    return sorted(collected)


def _read(root: Path, rel: str) -> bytes | None:
    try:
        return (root / rel).read_bytes()
    except OSError:
        return None


def authority_paths() -> tuple[str, ...]:
    """Every tracked document this derivation reads, assembled from its own declaration tables.

    Taken from the tables rather than typed out a second time: an authority cannot be added to the
    revision derivation without its digest appearing in the published record.
    """
    paths = [SOURCE_REGISTER, RETIREMENT_CHECKER]
    paths += [rel for rel, _dotted, _ident in DERIVED_POINTERS]
    paths += [rel for rel, _section in BOUND_REVISION_RECORDS]
    return tuple(dict.fromkeys(paths))


def authority_digests(root: Path) -> list[dict]:
    """sha256 of each authority document, measured from the bytes on disk.

    The revision set is read out of these documents, so the record has to say which bytes it was
    read from. A digest pin is what catches the case byte-drift cannot see: an authority edit that
    leaves every derived row identical -- prose in a bound-revision section, a reordered key, a
    changed comment -- moves what the inventory *means* while leaving the inventory's own bytes
    alone, so a comparison of the record against itself would pass.
    """
    out = []
    for rel in authority_paths():
        blob = _read(root, rel)
        if blob is None:
            raise Refused(f"authority document {rel} is unreadable; its digest cannot be measured")
        out.append({"path": rel, "algorithm": "sha256",
                    "digest": "sha256:" + sha256_bytes(blob), "bytes": len(blob)})
    return out


def sr_row_index(root: Path) -> dict[str, list[dict]]:
    """Map each tracked path the committed register's rows already name to those rows.

    The register groups several sites under one row (SR-30 carries four review documents),
    which RC-1 measured as the source of three naive false misses. The rule below is the one
    that record states: a file counts as named when a row's path string contains the full
    relative path, or contains both its parent directory and its basename. A path may be named
    by several rows, so every naming row is collected: adopting an adjudication is only sound
    when the rows agree.
    """
    document = load_json(root, str(SOURCE_REGISTER))
    rows = document.get("references")
    if not isinstance(rows, list) or not rows:
        raise Refused(f"{SOURCE_REGISTER} carries no references array; nothing to cross-check")
    index: dict[str, list[dict]] = {}
    paths = tracked_files(root)
    for row in rows:
        row_id, path = row.get("id"), row.get("path")
        if not row_id or not path:
            raise Refused(f"register row without an id or path: {row_id!r}")
        disposition = row.get("disposition")
        if disposition not in DISPOSITIONS:
            raise Refused(f"{row_id} carries disposition {disposition!r}, outside the vocabulary "
                          f"{DISPOSITIONS}; the two registers would not mean the same thing")
        for rel in paths:
            parent, _, base = rel.rpartition("/")
            if path == rel or rel in path or (parent and base and parent in path and base in path):
                entry = {"row": row_id, "disposition": disposition}
                bucket = index.setdefault(rel, [])
                if entry not in bucket:
                    bucket.append(entry)
    return index


@functools.lru_cache(maxsize=None)
def _object_measure(root: Path, token: str) -> str:
    """This repository's own verdict on an object id: commit, tree, blob, tag, or absent."""
    done = subprocess.run(["git", "-C", str(root), "cat-file", "-t", token],
                          stdin=subprocess.DEVNULL, capture_output=True)
    return done.stdout.decode().strip() or "absent"


def _claim_repository(word: str) -> str | None:
    """Resolve a prose repository word (`ZARC`, `ZARC-Studio`, `zarc-labs/OAIF`) to a repository.

    Most specific first: the bare word ZARC is a prefix of ZARC-Studio, and getting that wrong
    attributes a Studio revision to the wrong repository -- the defect this function exists to
    catch, so it is not itself allowed to make it.
    """
    for name, repo in ((STUDIO, STUDIO), (ZARC, ZARC), (OAIF, OAIF)):
        if name.lower() == word.lower() or word.lower().endswith("/" + name.lower()):
            return repo
    short = {"zarc-studio": STUDIO, "studio": STUDIO, "zarc": ZARC, "oaif": OAIF}
    return short.get(word.lower())


def prose_revision_claims(root: Path, entries: dict) -> list[dict]:
    """Find every "<repository> revision <40-hex>" sentence in the register and test it.

    RC-5 was a prose attribution that no structure contradicted. This turns the prose back into
    data and checks it against the measured attribution: a claim is a finding when the register
    names a repository this generator's revision set does not support, or when it calls a ZARC
    revision an object this repository's own object store does not contain. The claims are
    reported, not silently corrected -- the register is a dated record this generator does not
    own -- and because they are part of the derived bytes, editing that prose without
    re-deriving this inventory shows up as drift.
    """
    document = load_json(root, str(SOURCE_REGISTER))
    claims: list[dict] = []

    def walk(node, dotted: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                walk(value, f"{dotted}.{key}" if dotted else key)
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, f"{dotted}[{index}]")
        elif isinstance(node, str):
            for word, token in PROSE_REVISION_CLAIM.findall(node):
                claimed = _claim_repository(word)
                if claimed is None:
                    raise Refused(f"{dotted}: prose names {word!r} beside a revision id and this "
                                  "generator cannot resolve that repository word; add it to "
                                  "_claim_repository rather than guess")
                entry = entries.get(token[:8])
                record = {"pointer": dotted, "claim": f"{word} revision {token}",
                          "claimed_repository": claimed, "token": token,
                          "derived_resolves_in": entry["resolves_in"] if entry else None,
                          "derived_object_kind": entry["object_kind"] if entry else None,
                          "in_derived_revision_set": entry is not None,
                          "derived_source": entry["source"] if entry else None}
                if claimed == ZARC:
                    done = _object_measure(root, token)
                    record["zarc_object_measured"] = done
                    record["contradiction"] = (
                        "the register attributes it to a ZARC revision, but this repository's "
                        "object store does not contain the object"
                        if record["zarc_object_measured"] == "absent"
                        else (None if entry and entry["resolves_in"] == ZARC else
                              "measured in ZARC, attributed elsewhere"))
                else:
                    record["zarc_object_measured"] = None
                    record["contradiction"] = (
                        None if entry and entry["resolves_in"] == claimed
                        else "attributed to a repository this generator's revision set does not "
                             "support for this object")
                claims.append(record)

    walk(document, "")
    return claims


def build(root: Path) -> dict:
    root = Path(root).resolve()
    _object_measure.cache_clear()
    files = tracked_files(root)
    if len(files) < MIN_TRACKED_PATHS:
        raise Refused(f"{root} lists only {len(files)} tracked paths (floor "
                      f"{MIN_TRACKED_PATHS}); refusing to conclude")
    revisions = revision_set(root)
    roots = retired_roots(root)
    matched = [r for r in roots if r not in {e["root"] for e in UNMATCHED_ROOTS}]
    root_pattern = re.compile(
        br"""["'`](?:(?:\.\./)?OAIF/|root\s*/\s*)?("""
        + b"|".join(re.escape(r.encode()) for r in matched) + br""")/""")
    sr_rows = sr_row_index(root)
    prefix_map = {p: revisions["entries"][p]["full"] for p in revisions["all_prefixes"]}
    full_map = {e["full"]: p for p, e in revisions["entries"].items()}
    register = load_json(root, str(SOURCE_REGISTER))
    claimed = (register.get("sweep_scope") or {}).get("revision_prefixes_searched")
    if not isinstance(claimed, list) or not claimed:
        raise Refused(f"{SOURCE_REGISTER} sweep_scope.revision_prefixes_searched is absent or "
                      "empty; the register's own denominator cannot be reconciled")
    adjudicated = {e["prefix"]: e for e in REGISTER_CLAIMS_NOT_OAIF_REVISIONS}
    register_revision_claims = []
    for prefix in sorted(claimed):
        if not re.fullmatch(r"[0-9a-f]{8}", prefix):
            raise Refused(f"{SOURCE_REGISTER} claims a non-8-hex revision prefix {prefix!r}")
        entry = revisions["entries"].get(prefix)
        if entry is None:
            raise Refused(f"the stale-reference register claims to search {prefix}, which is in "
                          "neither the declared floor nor any derived authority record; the two "
                          "denominators disagree and neither claim may stand")
        register_revision_claims.append({
            "prefix": prefix, "full": entry["full"], "oaif_revision": entry["oaif_revision"],
            "resolves_in": entry["resolves_in"], "object_kind": entry["object_kind"],
            "adjudicated_as_outside_the_oaif_revision_set": prefix in adjudicated,
        })
    undisclosed = [c["prefix"] for c in register_revision_claims
                   if not c["oaif_revision"] and not c["adjudicated_as_outside_the_oaif_revision_set"]]
    if undisclosed:
        raise Refused(
            "RC-5 class: the stale-reference register lists "
            + ", ".join(undisclosed)
            + " among revision_prefixes_searched, but that object does not resolve in "
            f"{OAIF} as a commit. Adjudicate it in REGISTER_CLAIMS_NOT_OAIF_REVISIONS with the "
            "repository it does resolve in; do not let a revision claim rest on prose.")
    for adjudication in REGISTER_CLAIMS_NOT_OAIF_REVISIONS:
        claim = next((c for c in register_revision_claims if c["prefix"] == adjudication["prefix"]), None)
        if claim is None:
            raise Refused(f"REGISTER_CLAIMS_NOT_OAIF_REVISIONS still adjudicates "
                          f"{adjudication['prefix']}, which the register no longer claims; a stale "
                          "exception would silently license the next misattribution")
        if adjudication["full"] != claim["full"] or adjudication["resolves_in"] != claim["resolves_in"]:
            raise Refused(f"{adjudication['prefix']}: the adjudication and the derived record "
                          "disagree about the object or its repository")

    prose_claims = prose_revision_claims(root, revisions["entries"])
    adjudicated_claims = {(a["pointer"], a["token"], a["claimed_repository"]): a
                          for a in PROSE_CLAIM_ADJUDICATIONS}
    live_pointers = {(c["pointer"], c["token"], c["claimed_repository"]) for c in prose_claims}
    stale_adjudications = sorted(str(k) for k in adjudicated_claims if k not in live_pointers)
    if stale_adjudications:
        raise Refused("PROSE_CLAIM_ADJUDICATIONS still adjudicates "
                      + ", ".join(stale_adjudications)
                      + ", which the register no longer states; a stale exception would license the "
                        "next misattribution, so remove it once the register is corrected")
    unadjudicated = [c for c in prose_claims if c["contradiction"]
                     and (c["pointer"], c["token"], c["claimed_repository"]) not in adjudicated_claims]
    if unadjudicated:
        raise Refused(
            "RC-5 class: the committed register attributes a revision to a repository this "
            "generator's measurement contradicts, and it is not adjudicated. "
            + "; ".join(f"{c['pointer']} claims {c['claim'][:19]}... in {c['claimed_repository']}, "
                        f"derived resolves_in={c['derived_resolves_in']} "
                        f"kind={c['derived_object_kind']} "
                        f"zarc_object_measured={c['zarc_object_measured']} "
                        f"({c['contradiction']})" for c in unadjudicated)
            + " -- correct the register's prose or adjudicate it in PROSE_CLAIM_ADJUDICATIONS with "
              "the repository the object actually resolves in; a revision claim may not rest on a "
              "sentence.")
    for adjudication in PROSE_CLAIM_ADJUDICATIONS:
        if adjudication["measured_resolves_in"] != ZARC and not adjudication["residual"]:
            raise Refused(f"{adjudication['pointer']}: a prose adjudication must be marked residual, "
                          "since it records that the register wording is wrong")

    rows: list[dict] = []
    unreadable: list[str] = []
    adjacent_hits: dict[str, set[str]] = {}
    # Measured, not asserted: how much wider the class would be if adjacency were decided by the
    # bare word OAIF on a line rather than by the repository slug. Published as an out-of-scope
    # residual so the boundary of this denominator is a number in the record instead of a claim.
    word_context: dict[str, set[str]] = {}
    OAIF_WORD = re.compile(r"\bOAIF\b")
    class_counts = {"REVISION_PREFIX": 0, "RETIRED_LAYOUT": 0, "OAIF_ADJACENT_REVISION": 0}
    # RC-1's question, re-measured with RC-1's own method: the register's declared prefix list as
    # bare 8-hex substrings, against the register's own row-naming rule. Held separately from
    # `rows` so the two denominators are never confused for one another.
    register_prefix_bytes = [p.encode() for p in claimed]
    register_method_files: list[tuple[str, bool]] = []

    for rel in files:
        blob = _read(root, rel)
        if blob is None:
            if (root / rel).exists():
                unreadable.append(rel)
            continue
        if any(pb in blob for pb in register_prefix_bytes):
            register_method_files.append((rel, bool(sr_rows.get(rel))))
        classes: list[str] = []
        found: list[str] = []
        for prefix in revisions["prefixes"]:
            if prefix.encode() in blob or prefix_map[prefix].encode() in blob:
                found.append(prefix)
        if found:
            classes.append("REVISION_PREFIX")
        retired = sorted({m.group(1).decode() for m in root_pattern.finditer(blob)})
        if retired:
            classes.append("RETIRED_LAYOUT")
        adjacent: list[str] = []
        for line in blob.split(b"\n"):
            decoded = line.decode("utf-8", "replace")
            slug_line = bool(OAIF_MENTION_B.search(line))
            if not slug_line and not OAIF_WORD.search(decoded):
                continue
            for token in HEX40.findall(decoded):
                prefix = full_map.get(token) or (token[:8] if token[:8] in prefix_map else None)
                if prefix is None:
                    word_context.setdefault(token, set()).add(rel)
                    if slug_line:
                        adjacent_hits.setdefault(token, set()).add(rel)
                elif slug_line and prefix not in found and prefix not in adjacent:
                    adjacent.append(prefix)
        if adjacent:
            classes.append("OAIF_ADJACENT_REVISION")
            found = sorted(set(found) | set(adjacent))
        if not classes:
            continue
        for c in classes:
            class_counts[c] += 1
        rows.append({"path": rel, "hit_classes": classes, "revisions": sorted(found),
                     "retired_roots": retired,
                     "stale_reference_rows": sorted({entry["row"] for entry in sr_rows.get(rel, [])}),
                     "named_by_stale_reference_row": bool(sr_rows.get(rel)),
                     **classify(rel, {"classes": classes, "revisions": found,
                                      "retired_roots": retired}, sr_rows.get(rel, []))})

    if adjacent_hits:
        raise Refused(
            "M21 fail-closed class: 40-hex token(s) naming zarc-labs/OAIF on the same line "
            "are in neither the declared floor nor the derived authority set. Declare each in "
            "DECLARED_ADJACENT with the repository it resolves in and its git object kind, or "
            "add the authority pointer that makes it a revision: "
            + ", ".join(sorted(f"{t} (at {', '.join(sorted(fs)[:3])})"
                               for t, fs in adjacent_hits.items())))
    if unreadable:
        raise Refused("unreadable tracked path(s) would make the denominator a fiction: "
                      + ", ".join(sorted(unreadable)[:10]))
    if len(rows) < MIN_ROWS:
        raise Refused(f"the sweep derived only {len(rows)} rows (floor {MIN_ROWS}); a matcher "
                      "that never fires reads exactly like a clean tree")

    unclassified = [r["path"] for r in rows if r["disposition"] == "UNCLASSIFIED"]
    counts = {d: sum(1 for r in rows if r["disposition"] == d) for d in DISPOSITIONS}
    if sum(counts.values()) != len(rows):
        raise Refused(f"disposition tally {sum(counts.values())} disagrees with {len(rows)} rows")

    for row in rows:
        entries = []
        for prefix in row["revisions"]:
            entry = revisions["entries"][prefix]
            declared = {"prefix": prefix, "full": entry["full"],
                        "oaif_revision": entry["oaif_revision"],
                        "resolves_in": entry["resolves_in"],
                        "object_kind": entry["object_kind"],
                        "source": entry["source"]}
            if declared["resolves_in"] == ZARC:
                measured = _object_measure(root, entry["full"])
                declared["zarc_object_measured"] = measured
                if measured != declared["object_kind"]:
                    raise Refused(f"{prefix}: declared to resolve in {ZARC} as "
                                  f"{declared['object_kind']}, but this repository reports "
                                  f"{measured!r}")
            entries.append(declared)
        row["revisions"] = entries

    citations = []
    tracked = set(files)
    for citation in load_json(root, str(SOURCE_REGISTER))["references"]:
        lead = re.match(r"^([^(;:,\s]+)", citation["path"]).group(1)
        citations.append({"row": citation["id"], "citation": citation["path"],
                          "tracked": lead in tracked})
    broken = [c["row"] for c in citations if not c["tracked"]]
    named_register_method = sum(1 for _, hit in register_method_files if hit)
    rc1_remeasurement = {
        "question": "RC-1 measured 58 tracked files naming one of the eleven declared prefixes "
                    "at tip f59ae727 with 26 named by no row; the register's "
                    "sweep_scope.coverage_claim_after_repair asserts that every tracked file "
                    "naming an OAIF revision is named by a row",
        "method": "the register's own: git ls-files, each declared 8-hex prefix searched as a "
                  "byte substring of the file, and the register's own rule for 'named' (the full "
                  "path, or its parent directory and basename inside one row)",
        "declared_prefixes": sorted(claimed),
        "files_naming_a_declared_prefix": len(register_method_files),
        "of_those_named_by_a_row": named_register_method,
        "of_those_named_by_no_row": len(register_method_files) - named_register_method,
        "unnamed_paths": sorted(rel for rel, hit in register_method_files if not hit),
    }

    return {
        "schema": SCHEMA,
        "record_class": RECORD_CLASS,
        "provenance": PROVENANCE,
        "authority": AUTHORITY,
        "generated_by": "src/engineering/tooling/verification/" + Path(__file__).name,
        "regenerate": "python -m engineering verification oaif200-cross-repo-inventory --write",
        "check_command": "python -m engineering verification oaif200-cross-repo-inventory --check",
        "cross_reference": SOURCE_REGISTER,
        "authority_digests": authority_digests(root),
        "non_claims": [
            "This register is not an approval, an admission, a qualification, a cutover, a "
            "release authorisation or an independent review, and it becomes none of those by "
            "being committed. No reviewer, approver or review date is recorded; none was supplied.",
            "It measures ZARC's tracked tree. Studio's own scope is gated by "
            "tools/oaif200-stale-reference-scan.mjs in that repository, not by this file.",
            "A disposition classifies why a reference is present. It does not say the reference "
            "is correct, and CANDIDATE_REPOINT names follow-up work that this register did not perform.",
            "The frozen candidate this register measures is not qualified by it: "
            "normative_admission NOT_APPROVED and consumer_cutover NOT_AUTHORIZED stand as measured "
            "on 2026-12-19, and nothing here changes either. A record that counts references at "
            "932cdee7 is not a statement that the candidate mirrors ZARC or that any consumer "
            "cutover is authorised, scheduled or agreed.",
            "This register makes no universal coverage claim. What it covers is exactly what "
            "denominator.method derives: tracked, readable paths that contain a revision prefix or "
            "full id from revision_set, a quoted literal naming a root from "
            "retired_layout.matched_roots, or a 40-hex token sharing a line with the zarc-labs/OAIF "
            "slug. Classes it deliberately does not police are counted in "
            "denominator.out_of_scope_classes_measured rather than omitted, and it says nothing "
            "about untracked files, git object content, or an OAIF revision no token here names.",
        ],
        "denominator": {
            "method": "enumerate git ls-files; read each tracked path as bytes; a path is a row "
                      "when it contains a revision prefix or full id from revision_set, or a "
                      "quoted literal naming a root from retired_layout.matched_roots, or a "
                      "40-hex token sharing a line with an OAIF mention. row_count equals the "
                      "number of rows by construction: the rows are the enumeration, not a "
                      "count taken from elsewhere.",
            "tracked_paths": len(files),
            "paths_read": len(files) - len(unreadable),
            "unreadable_paths": len(unreadable),
            "class_counts": class_counts,
            "row_count": len(rows),
            "named_by_a_stale_reference_row": sum(1 for r in rows if r["named_by_stale_reference_row"]),
            "closed_by_this_inventory": sum(1 for r in rows if not r["named_by_stale_reference_row"]),
            # Published rather than only checked: a register that cites a path which is no longer
            # tracked has to say so in its own bytes, not only in a gate that reads them.
            "stale_reference_rows_citing_untracked_paths": sorted(broken),
            "out_of_scope_classes_measured": [
                {"class": "OAIF_WORD_ADJACENT_REVISION",
                 "rule": "a 40-hex token sharing a line with the bare word OAIF, without the "
                         "repository slug, that is in neither the declared floor nor the derived set",
                 "tokens_measured": len(word_context),
                 "paths_measured": len({p for ps in word_context.values() for p in ps}),
                 "why_out_of_scope": "Measured on this run: the word OAIF names a subject, not a "
                                     "repository, and the token set is dominated by per-task blob and "
                                     "commit identities in docs/governance/master-task-register.csv and "
                                     "the dated audit snapshots, which are ZARC-side and third-repo "
                                     "objects rather than OAIF revisions. Adjudicating them as OAIF "
                                     "revisions would be the RC-5 error in the opposite direction. The "
                                     "enforced class requires the slug on the same line. This is a "
                                     "declared residual, not a claim of completeness.",
                 "sample_tokens": sorted(word_context)[:12]},
            ],
        },
        "coverage_remeasurement": rc1_remeasurement,
        "revision_set": {
            "declared_floor": [dict(e) for e in DECLARED_FLOOR],
            "derived_pointers": [{"path": rel, "pointer": dotted, "identity": ident}
                                 for rel, dotted, ident in DERIVED_POINTERS],
            "derived_bound_revision_records": [
                {"path": rel, "section": section} for rel, section in BOUND_REVISION_RECORDS],
            "derived_subject_state": [
                {"path": SOURCE_REGISTER, "pointer": f"subject.{dotted}", "identity": ident}
                for dotted, ident in SUBJECT_STATE_POINTERS],
            "declared_adjacent": [dict(e) for e in DECLARED_ADJACENT],
            "entries": {p: {"full": e["full"], "identity": e["identity"], "source": e["source"],
                            "oaif_revision": e["oaif_revision"],
                            "resolves_in": e["resolves_in"],
                            "object_kind": e["object_kind"]}
                        for p, e in sorted(revisions["entries"].items())},
            "count": len(revisions["entries"]),
            "oaif_revisions": sum(1 for e in revisions["entries"].values() if e["oaif_revision"]),
            "non_oaif_revisions": sorted(p for p, e in revisions["entries"].items()
                                         if not e["oaif_revision"]),
            "searched": revisions["prefixes"],
            "stale_reference_register": register_revision_claims,
            "register_revision_prose_claims": prose_claims,
            "register_prose_claims_adjudicated_as_wrong": [
                dict(a) for a in PROSE_CLAIM_ADJUDICATIONS],
            "register_claims_adjudicated_not_oaif_revisions": [
                dict(e) for e in REGISTER_CLAIMS_NOT_OAIF_REVISIONS],
        },
        "retired_layout": {
            "derived_from": f"{RETIREMENT_CHECKER} (RETIRED_PATHS, LEGACY_MARKERS)",
            "roots": roots,
            "matched_roots": matched,
            "roots_not_string_matched": list(UNMATCHED_ROOTS),
            "note": "The retired-layout class exists because the committed register carries "
                    "retired-layout rows that no revision-prefix sweep can find (RC-4), and "
                    "because residual M20 measured checkout.py and the E02 contract-surface "
                    "suite naming the retired layout while named by neither register. Both are "
                    "named above by path with an instrument class; neither is excluded.",
            "declared_instruments": list(INSTRUMENT_CLASSES),
        },
        "disposition_vocabulary": list(DISPOSITIONS),
        "counts": counts,
        "unclassified_paths": unclassified,
        "stale_reference_citations": citations,
        "rows": rows,
        "limitations": [
            "Adjacency is decided by the repository slug (zarc-labs/OAIF), not by the word OAIF. "
            "The count in denominator.out_of_scope_classes_measured is measured on this run, not "
            "remembered: it is the size of the class this gate does NOT police, so no reader can "
            "take the row count as an adjudication of every OAIF-adjacent hash in the estate.",
            "resolves_in is a declaration whose evidence is a citation in this tree. Only "
            "zarc-labs/ZARC claims are re-verified on every run, from this repository's own "
            "object store; zarc-labs/OAIF and zarc-labs/ZARC-Studio claims are re-resolved by "
            "--verify-checkout against a supplied checkout and are otherwise unverified here.",
            "The retired-root vocabulary is derived from the retirement checker's own constants. "
            "A retired root it does not name is outside this class, so the vocabulary is a "
            "declared floor rather than an enumeration of upstream history.",
            "Cross-repository: a ZARC path naming an OAIF revision that upstream later moves "
            "still resolves; this register records identities, not their continued branch membership.",
        ],
    }


def render(document: dict) -> str:
    return json.dumps(document, indent=2, sort_keys=True) + "\n"


def check(root: Path) -> int:
    """Re-derive and compare. Reads only, and fails loudly if a write is attempted.

    Exit codes: 0 current, 1 a concluded gate violation, 2 a measurement that refused to conclude
    (absent inventory, unreadable authority, unadjudicated token or contradicted attribution).
    """
    root = Path(root).resolve()
    path = root / INVENTORY
    if not path.is_file():
        print(f"FAIL: derived inventory is absent at {INVENTORY}; run --write", file=sys.stderr)
        return 2
    try:
        with read_only_tree():
            derived = build(root)
            text = render(derived)
            committed = path.read_text(encoding="utf-8")
    except Refused as error:
        print(f"MEASUREMENT FAILURE: {error}", file=sys.stderr)
        return 2
    problems: list[str] = []
    if committed != text:
        problems.append(f"inventory drift: {INVENTORY} does not equal the derived bytes "
                        "(run --write and read the diff)")
    try:
        committed_document = json.loads(committed)
    except ValueError as error:
        problems.append(f"committed inventory is not valid JSON: {error}")
        committed_document = None
    if committed_document is not None:
        recorded = {e.get("path"): e.get("digest")
                    for e in committed_document.get("authority_digests") or []}
        if not recorded:
            problems.append("committed inventory pins no authority digests, so nothing in it shows "
                            "which bytes the revision set was derived from")
        for entry in derived["authority_digests"]:
            if entry["path"] not in recorded:
                problems.append(f"authority {entry['path']} is read by this derivation but the "
                                "committed record pins no digest for it")
            elif recorded[entry["path"]] != entry["digest"]:
                problems.append(f"digest no longer matches: {entry['path']} is recorded as "
                                f"{recorded[entry['path']]} and measures {entry['digest']} "
                                "(an authority moved without the inventory being re-derived)")
    if derived["unclassified_paths"]:
        problems.append(f"{len(derived['unclassified_paths'])} unadjudicated row(s); adjudicate "
                        "them, do not regenerate past them: "
                        + ", ".join(derived["unclassified_paths"][:8]))
    derived_count = derived["denominator"]["row_count"]
    if derived_count != len(derived["rows"]):
        problems.append(f"declared row_count {derived_count} disagrees with {len(derived['rows'])} rows")
    broken = [c["row"] for c in derived["stale_reference_citations"] if not c["tracked"]]
    if broken:
        problems.append("stale-reference register row(s) cite a path that is no longer tracked: "
                        + ", ".join(broken))
    for problem in problems:
        print("FAIL:", problem)
    if problems:
        return 1
    print(f"cross-repo inventory current: {derived_count} rows, "
          f"{derived['denominator']['named_by_a_stale_reference_row']} named by a "
          f"stale-reference row, {derived['counts']['UNCLASSIFIED']} unadjudicated, "
          f"{derived['revision_set']['count']} revision tokens, "
          f"{len(derived['authority_digests'])} authority digests pinned")
    return 0


def verify_checkout(root: Path, checkout: Path, repository: str) -> int:
    """Resolve every token declared for `repository` against a real checkout."""
    derived = build(root)
    missing, wrong, checked = [], [], 0
    for prefix, entry in derived["revision_set"]["entries"].items():
        if entry.get("resolves_in") != repository:
            continue
        checked += 1
        full = entry["full"]
        done = subprocess.run(["git", "-C", str(checkout), "cat-file", "-t", full],
                              stdin=subprocess.DEVNULL, capture_output=True)
        kind = done.stdout.decode().strip() or "absent"
        if kind == "absent":
            missing.append(prefix)
        elif kind != entry["object_kind"]:
            wrong.append(f"{prefix}: declared {entry['object_kind']}, resolved {kind}")
    print(json.dumps({"repository": repository, "declared_tokens": checked,
                      "absent": missing, "kind_mismatch": wrong}, indent=2, sort_keys=True))
    if missing or wrong:
        print(f"FAIL: {repository} resolution declarations do not hold", file=sys.stderr)
        return 1
    print(f"{repository}: all {checked} declared tokens resolve as declared")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="publish the derived inventory")
    mode.add_argument("--check", action="store_true",
                      help="re-derive, compare and fail on drift; performs no write")
    mode.add_argument("--print", action="store_true", dest="stdout_only",
                      help="render to stdout without touching the tree")
    mode.add_argument("--verify-checkout", nargs=2, metavar=("REPOSITORY", "PATH"),
                      help="resolve the tokens declared for REPOSITORY against PATH")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if args.check:
        return check(root)
    if args.verify_checkout:
        repository, path = args.verify_checkout
        if repository not in KNOWN_REPOSITORIES:
            print(f"unknown repository {repository!r}; expected one of {KNOWN_REPOSITORIES}",
                  file=sys.stderr)
            return 2
        return verify_checkout(root, Path(path), repository)
    try:
        if args.stdout_only:
            print(render(build(root)), end="")
            return 0
        target = root / INVENTORY
        target.parent.mkdir(parents=True, exist_ok=True)
        # The inventory is a row of itself: it cites every token it adjudicates, so a derivation
        # whose token set grew sweeps its own previous bytes and disagrees with the record it just
        # wrote. One pass is therefore not a fixed point, and a single --write left a tree that
        # --check immediately called drift. Re-derive against the bytes just published and stop when
        # they repeat; a record that never repeats is a measurement failure, not a slow write.
        previous = None
        for attempt in range(1, MAX_WRITE_PASSES + 1):
            text = render(build(root))
            target.write_text(text, encoding="utf-8", newline="\n")
            if text == previous:
                print(f"wrote {INVENTORY}: {json.loads(text)['denominator']['row_count']} rows "
                      f"after {attempt} passes (fixed point)")
                return 0
            previous = text
        print(f"MEASUREMENT FAILURE: the inventory did not reach a fixed point in "
              f"{MAX_WRITE_PASSES} passes; its own bytes feed its derivation", file=sys.stderr)
        return 2
    except Refused as error:
        print(f"MEASUREMENT FAILURE: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
