"""The claim data `oaif200_cross_repo_inventory` gates, lifted out of the derivation.

Every value in this module is an assertion the published inventory record makes: the
repository-relative paths of the records it derives and publishes, the OAIF revision
identities it treats as an OAIF revision (and the ones the register wrongly called one),
the adjudicated disposition of each named site, the pointers whose subject state it
restates, the census floors below which a sweep that read nothing must refuse, and the
vocabulary those claims are matched with. None of it is measurement logic -- this module
defines no function and reads nothing, so what is claimed can be reviewed without reading
how it is derived, and a claim change is a visible diff instead of an edit buried in the
generator that compares against it.

Lifted verbatim out of `src/engineering/tooling/verification/oaif200_cross_repo_inventory.py`
(PRD-186 claim-data/logic seam) with no value changed; that module re-exports these names,
so its derivation, its published bytes and every existing test behave as before.
"""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import re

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
    "src/engineering/tooling/verification/oaif200_inventory/claims.py": {
        "disposition": "MIGRATED_CANDIDATE",
        "instrument": "CROSS_REPO_INVENTORY_CLAIM_DATA",
        "reason": "The claim data lifted verbatim out of oaif200_cross_repo_inventory.py for the "
                  "PRD-186 claim/logic seam: DECLARED_FLOOR, DECLARED_ADJACENT, "
                  "PROSE_CLAIM_ADJUDICATIONS, UNMATCHED_ROOTS, SUBJECT_STATE_POINTERS and the "
                  "retired-root vocabulary are the revision identities and layout names this gate "
                  "adjudicates, so the file names them on purpose and derives nothing on its own. "
                  "It is the generator's own input, not stale prose: the inventory reads these "
                  "bytes through the importing module. Adjudicated by name here rather than left "
                  "to the oaif200_ location rule, because a claim-data file is exactly the site a "
                  "glob must not be trusted to classify.",
    },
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
