# Programme E — Track E04 report: ZARC–Studio integration (shared project identity)

Branch `prog-e/e04-zarc-studio-integration`, base `8101c5bd` (origin/main).
Worktree `C:\workspace\prog-e-wt\e04`. Ownership declared in
`docs/governance/prog-e/e04-ownership.json`, committed first (`9154f0ef`).
Wave-1 scope: design plus read-only verification of existing behavior. No
production code was added or changed; the Studio sibling checkout
`C:/workspace/ZARC-Studio` was used strictly read-only (no branches, commits
or PRs there).

## 1. Plan target audit (§7.4)

Target: complete a shared project identity throughout configuration, build,
deployment, execution, debugging, recording, replay and verification, so the
user never manually moves unrelated files between disconnected tools.

Full stage-by-stage audit (target → current state → implemented → remaining
with PENDING prerequisites) is in
`docs/governance/prog-e/e04-project-identity.md` §2. Summary of what this
track delivered:

- **Design** (`e04-project-identity.md`): the identity chain (project anchors
  `workspace_id`/`configuration_id` + 40-hex `source_commit`; canonical
  SHA-256 digest carriers; externally pinned manifests; the five-stage
  `intended → configured → built → deployed → observed` chain; scope markers
  `acceptance="NOT RUN"` / `conformance="C0"` / `deployment_authority=False`
  sealed into every record), nine cross-repo handshake points H0–H8 between
  ZARC artifacts and Studio project persistence, and the explicit
  no-manual-file-moving workflow contract (address by identity not path;
  exclusive creation never overwrite; fail-closed refusal with explicit
  codes; no tool relocates files for the user; scope markers travel with the
  identity).
- **Verification** (`tests/test_e04_project_identity.py`, 17 tests): read-only
  checks of EXISTING ZARC identity/artifact-chain behavior — workspace
  manifest pins and tamper refusal, schema registry byte/major pinning, trace
  and provenance cleanliness of the pinned supplier fixture, verification
  record sealing, five-stage identity chain match/hold and report
  self-pinning, built-stage digests computed from local bytes, H0 exchange
  manifest correspondence, provider-bridge advertisement/negotiation, host
  readiness, recording seal/footer/revision pin, capture-view identity modes,
  reproduction/replay pins, and studio-project identity validation. The
  module also carries the gap register (H0–H8 → implemented/partial/missing)
  and a consistency test enforcing register ↔ design-document agreement.

## 2. Gap register summary (full register in the test module)

| Handshake | Status | Why |
|---|---|---|
| H0 provider-bridge protocol handshake | implemented | version-only advertisement/negotiation verified |
| H1 Studio project carries ZARC workspace pin | missing | PENDING merged C02 #634 |
| H2 built-stage identity in Studio | missing | PENDING merged C13 #639 |
| H3 deployed-stage identity in Studio | missing | PENDING merged C13 #639 |
| H4 execution handshake identity echo | partial | protocol version only; PENDING merged B09 #1354 |
| H5 trace/provenance in Studio diagnostics | partial | ZARC side implemented; Studio not bound; PENDING merged C13 #639 |
| H6 recording seal consumption in Studio | partial | ZARC seal implemented; Studio not verifying; PENDING merged C02 #634 + C13 #639 |
| H7 replay bound to reproduction pin | missing | PENDING merged C13 #639 |
| H8 verification envelopes in Studio | missing | PENDING merged C13 #639 |

## 3. Gate results (verbatim)

Targeted run (from the worktree root, `PYTHONPATH=src python -m pytest
tests/test_e04_project_identity.py -v`), final line verbatim:

```
==================== 17 passed, 5 subtests passed in 5.55s ====================
```

Full suite (background run, from the worktree root,
`PYTHONPATH=src python -m pytest tests -q`), final lines verbatim:

```
FAILED tests/test_tooling_layout.py::ToolingLayoutTests::test_inventory - Ass...
FAILED tests/test_tooling_layout.py::ToolingLayoutTests::test_no_legacy_imports_or_script_references
2 failed, 2621 passed, 134 skipped, 3 warnings, 2606 subtests passed in 518.09s (0:08:38)
```

The 2 failures are exactly the pre-existing baseline set; no failure
occurred in or outside any E04-owned file, so no load-flake re-run was
needed. Disclosure: the first background attempt at the full suite hit the
25-minute background-task cap while 17 agents were running concurrently and
was killed before producing totals; it was re-run once and completed in
8m38s. No totals were taken from the killed run.

Baseline disclosure: pristine `8101c5bd` has exactly 2 pre-existing failures
(`tests/test_tooling_layout.py::test_inventory` and
`tests/test_tooling_layout.py::test_no_legacy_imports_or_script_references`).
Any failure outside E04-owned files was re-run standalone before attribution
(load-flake rule); both runs are recorded verbatim below if they occur.

## 4. Honest gaps / NOT RUN

- The full cross-repo workflow (Studio project opening a ZARC-pinned
  workspace, identity-echo handshake, replay/verification surfacing) was NOT
  executed — it does not exist yet (Wave-1 design scope). All such steps are
  PENDING on merged C02 #634, C13 #639 and B09 #1354.
- No Studio-side code, tests or branches were created (read-only reference
  only); every Studio-side need is an integration item below.
- Native/emulator-dependent behavior (renode execution, hardware) remains
  NOT RUN in the underlying ZARC modules; this track verifies identity
  mechanics only and asserts no acceptance, conformance beyond C0,
  authentication or deployment authority.
- No schemas were added: `interfaces/schemas/**` digests are pinned by
  `coverage-manifest.json` for ZARC–Studio parity; schema evolution for H1–H8
  is routed to the B02/integrator owners.

## 5. Integration items

- **E04-II-01 (Studio / C02 owner, PR #634 open):** add a `zarc_identity`
  pin block (`workspace_id`, `configuration_id`, `workspace_manifest_sha256`,
  `source_commit`) to the Studio project manifest schema and persistence
  codec.
- **E04-II-02 (B09 owner, PR #1354 open + Studio coordination):** extend the
  provider-bridge handshake beyond protocol version to a project identity
  echo with pin verification on both sides.
- **E04-II-03 (C13 owner, PR #639 open):** surface built/deployed-stage
  identity records, trace/provenance findings and verification envelopes in
  Studio panels.
- **E04-II-04 (B09 owner, PR #1354 open):** align the Studio sharing package
  (`tools/project-sharing-package.mjs`) round trip with the H0 exchange
  package contract (`interfaces/schemas/engineering-exchange/delivery.json`).
- **E04-II-05 (B02 owner / integrator):** any new schema required by H1–H8
  must go through `interfaces/schemas/coverage-manifest.json` owners.

## 6. Never-merged / owner-gate statement

This track never merged anything. Approval, acceptance, certification,
marketplace participation and physical qualification remain owner-gated.