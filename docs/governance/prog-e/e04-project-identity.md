# Programme E — Track E04: ZARC–Studio integration, shared project identity

Branch `prog-e/e04-zarc-studio-integration`, base `8101c5bd` (origin/main).
Ownership declared in `e04-ownership.json` (committed first, `9154f0ef`).
Wave-1 scope: design plus read-only verification of EXISTING behavior. No
production code is added or changed; the full cross-repo workflow is NOT
built here and its steps are marked PENDING below.

## 1. Plan target (§7.4)

Complete a shared project identity throughout configuration, build,
deployment, execution, debugging, recording, replay and verification. The
user should not need to manually move unrelated files between disconnected
tools to complete the ordinary engineering workflow.

## 2. Audit: target → current state → implemented → remaining

| Workflow stage | Current ZARC state (verified by `tests/test_e04_project_identity.py`) | Current Studio state (read-only reference) | Remaining (PENDING prerequisites) |
|---|---|---|---|
| Configuration | `workspace.json` manifest carries `workspace_id`, `configuration_id`, `requirement_set`, `profiles` and per-file declared SHA-256 pins; `model.load_workspace` refuses path escapes, missing sources and `DIGEST_MISMATCH`; `interfaces/schemas/local-engineering/registry.json` pins every schema by exact byte digest and major version (`registry.SchemaRegistry`) | `lab/project.mjs` `createProject` + store with `project.json` / `project.previous.json` / `project.recovery.json`; `core/portable-project-paths.mjs`; autosave `cli/project-autosave.mjs`; C02 PR #634 (open) adds restart/failure-recovery acceptance coverage, no identity bridge to ZARC manifests | H1: embed the ZARC workspace pin in the Studio project manifest (PENDING: merged C02 #634) |
| Build | `platform/configuration_identity.py` defines the stage chain `intended → configured → built → deployed → observed` with per-stage `configuration_sha256`, `image_sha256` and component digests, externally pinned by `expected_plan_sha256` / `expected_evidence_sha256`; `platform/local_build_identity.py` computes built-stage digests from actual local bytes, never copied from the pinned manifest | `cli/project-artifacts.mjs` read-only artifact ledger; no consumption of built-stage identity records | H2: Studio project surfaces built-stage identity records (PENDING: merged C13 #639) |
| Deployment | The same stage chain carries `deployed` with `deployment_authority=False` and `acceptance="NOT RUN"` in every report; `services/deployment.py` `valid_digest` + monotonic counters bound deployment state | No deployment identity consumption | H3: deployment stage identity surfacing (PENDING: merged C13 #639) |
| Execution | `local_exchange/studio_project.py` pins a full 40-hex `source_commit`; `execute` refuses unless `git rev-parse HEAD` equals the pin, writes only into a new output directory outside the checkout, and seals evidence `{record, record_sha256}`; `studio_protocol.py` publishes `interfaces/schemas/studio-bridge/provider-protocol.json` and `negotiate` returns explicit `compatible / incompatible / absent / invalid` states; `studio_sessions.host_readiness` publishes the advertisement | Studio runtime supervisor reads the same published advertisement (audit CROSS-REV-000001 closed by the single-definition module) | H4: extend the handshake to carry the project identity echo, not only the protocol version (PENDING: merged B09 #1354) |
| Debugging | `local_exchange/trace_integrity.py` enforces reciprocal need↔requirement↔design↔verification↔evidence edges scoped to one `configuration_id`; `provenance.py` resolves source/inventory/fact authorities and derivation graphs with cycle detection; `model.compute_observed_changes` diffs pinned revisions | Studio diagnostics panels exist but are not bound to ZARC trace/provenance records | H5: Studio diagnostics consume ZARC trace/provenance records by identity (PENDING: merged C13 #639) |
| Recording | `local_exchange/studio_recording.py` writes a sealed JSONL: header `{schema, source_commit, acceptance:"NOT RUN", cross_clock_order:"NOT ASSERTED", reverse_authority:false}`, footer `{rows, sha256}` over all preceding bytes, channel inventory enforcing stable metadata and strictly increasing ticks; `query` re-verifies the footer digest and refuses any corruption | `studio/recording` consumers and `tests/project*` persistence exist; no ZARC recording seal consumption | H6: Studio recording sessions open ZARC-sealed recordings by footer digest (PENDING: merged C02 #634 + C13 #639) |
| Replay | `local_exchange/observation_replay.py` rebuilds the approved export via `incident_reproduction.build_reproduction`, replays only approved scalar samples, forces `origin="fixture"` on every output row and reports `reproduction_sha256`; `studio_capture_view.CaptureView` carries an explicit `LIVE_CAPTURE`/`RECORDED_REPLAY` × `baseline`/`revised` identity and refuses mixed or wrong-mode rows | No replay session bound to ZARC reproduction pins | H7: replay sessions bound to `reproduction_sha256` (PENDING: merged C13 #639) |
| Verification | `services/evidence.py` `record`/`verify` bind a development result to `configuration_sha256`, `source_commit` and an exact artifact inventory, refusing undeclared or missing artifacts; `configuration_identity` reports self-pin via `report_sha256`; `package_integrity.check_correspondence` binds H0 exchange manifests (schema registry, evidence-to-file linkage, conformance declaration); `engineering_studio.build_preview` pins campaign, profile and recipient records with `pin_authority="LOCAL_SYNTHETIC_LOOPBACK_ONLY"` | Studio verification panels are not bound to `zarc.verification-record/1` envelopes | H8: Studio verification view consumes sealed verification envelopes by trusted digest (PENDING: merged C13 #639) |

## 3. Identity chain mechanics

One project identity is the tuple that every stage carries without re-derivation:

1. **Project anchors** — `workspace_id` + `configuration_id` (+ `requirement_set`,
   `profiles`) from the workspace manifest, and the full 40-hex `source_commit`
   pin. Both anchors are validated everywhere they appear
   (`is_valid_identifier`, 40-hex regex, `valid_digest`).
2. **Digest carriers** — canonical JSON encoding
   (`serialization.canonical_bytes`: sorted keys, compact separators, UTF-8,
   no NaN) plus `sha256_object` / `sha256_file` / `sha256_bytes`. Sealed
   envelopes are `{record, record_sha256}`; reports self-pin
   (`report["report_sha256"] = sha256_object(report-without-that-field)`).
3. **Manifest pins** — every consumer receives its inputs as externally
   pinned digests (`expected_plan_sha256`, `expected_evidence_sha256`,
   `expected_manifest_sha256`, `expected_package_sha256`, `expected_digest`)
   and recomputes rather than trusts. A pin mismatch is always a refusal,
   never a repair.
4. **Stage progression** — the `configuration_identity` stage chain binds
   each stage's `configuration_sha256` / `image_sha256` / component digests;
   image identity is required from `built` onward and forbidden before.
   Observations carry `captured_ms ± uncertainty_ms` and are checked for
   staleness, future capture and source agreement.
5. **Scope invariants that travel with identity** — `acceptance="NOT RUN"`,
   `conformance="C0"`, `deployment_authority=False`,
   `source_authentication="NOT VERIFIED"`, `reverse_authority=False`. No
   stage may silently upgrade these; they are part of the sealed identity.

Chain example (one project, no manual moves): workspace manifest pin →
built-stage record computed from local bytes under that pin → deployed-stage
observation reconciled against the pinned plan → execution pinned to
`source_commit` and sealed → recording sealed with the same `source_commit`
and a footer digest → replay bound to `reproduction_sha256` → verification
envelope verified by trusted digest. Every hop resolves the next artifact by
identity and digest, never by a human-chosen path.

## 4. Cross-repo handshake points

| ID | Handshake | ZARC side (today) | Studio side (today) | Status |
|---|---|---|---|---|
| H0 | Provider-bridge protocol advertisement and negotiation | `studio_protocol.advertisement()` / `negotiate()`; published document `interfaces/schemas/studio-bridge/provider-protocol.json` (exact-major-within-supported-range, 1.0.0) | Runtime supervisor reads the same published document | implemented (version only; no identity echo) |
| H1 | Studio project manifest carries the ZARC workspace pin (`workspace_id`, `configuration_id`, `workspace.json` SHA-256) | Manifest pins exist and are verifiable | Project persistence has its own identity; no ZARC pin fields | missing |
| H2 | Built-stage identity records (`zarc.configuration-identity-evidence/1` built rows, `local_build_identity` output) addressable from a Studio project | Implemented and verified | Not consumed | missing |
| H3 | Deployed-stage identity + deployment state surfacing | Stage chain implemented, authority denied | Not consumed | missing |
| H4 | Execution session handshake carries project identity echo | Protocol negotiation implemented; `host_readiness` publishes state | Supervisor negotiates version only | partial |
| H5 | Trace/provenance records surfaced in Studio diagnostics by `configuration_id` | `trace_integrity`, `provenance`, `change_impact` implemented | Diagnostics not bound | partial |
| H6 | Studio recording sessions open ZARC-sealed recordings (header `source_commit`, footer `sha256`) | `studio_recording.record`/`query` implemented | Recording consumers exist; no seal verification | partial |
| H7 | Replay sessions bound to `reproduction_sha256` with forced `fixture` origin | `observation_replay.replay`, `CaptureView` implemented | Not bound | missing |
| H8 | Verification view consumes `zarc.verification-record/1` envelopes by trusted digest | `services/evidence.verify`, `package_integrity`, self-pinned reports implemented | Not bound | missing |

The gap register in `tests/test_e04_project_identity.py` maps each of H0–H8
to current reality with the same statuses; the test enforces that the
register and this document stay in agreement.

## 5. No-manual-file-moving workflow contract

The ordinary engineering workflow must never require a user to copy, move or
rename files between ZARC and Studio. The contract, derived from behavior
already enforced in the codebase:

1. **Address by identity, not by path.** Every artifact is located through a
   manifest pin (`workspace.json` file entries, exchange manifests, sealed
   envelopes). Tools resolve the declared relative path inside the declared
   root and verify the digest (`model.load_workspace`, `evidence.verify`,
   `package_integrity.check_correspondence`).
2. **Exclusive creation, never overwrite.** Producers write new locations
   only: `open("x"/"xb")` for project files, recordings and reports;
   `engineering_studio.write_preview` requires a new subdirectory of `build/`;
   `studio_project.execute` requires a new output directory outside the
   checkout. Evidence is append-only by construction.
3. **Fail-closed refusal with explicit codes.** A misplaced, tampered or
   digest-mismatched artifact is refused (`DIGEST_MISMATCH`,
   `SOURCE_MISMATCH`, `IDENTITY_MISMATCH`, `DECLARATION_CORRESPONDENCE`,
   `SOURCE_AUTHORITY_UNRESOLVED`, …) and never silently accepted, repaired
   or re-homed.
4. **No tool relocates files on the user's behalf.** Integration is
   "open by identity": a tool reads the pin, resolves declared paths inside
   declared roots and verifies digests. Moving files is precisely the
   disconnected-tool behavior this contract eliminates.
5. **Scope markers travel with the identity.** `acceptance`, `conformance`,
   `deployment_authority` and authentication statements are sealed into
   every record, so no downstream stage can upgrade a claim by moving a file
   into a different folder.

## 6. Wave-2 design (PENDING — not built in this track)

Target state: a Studio project manifest gains a `zarc_identity` block
`{workspace_id, configuration_id, workspace_manifest_sha256, source_commit}`;
the provider-bridge handshake (H0) is extended so a session request echoes
the project identity and both sides verify the pins before any artifact
exchange; recordings, replays and verification envelopes are opened by their
sealed digests. Execution of this workflow is **PENDING** on:

- merged Studio C02 PR #634 (project persistence contract),
- merged Studio C13 PR #639 (Studio-side surfacing prerequisites),
- merged ZARC B09 PR #1354 (exchange increments).

Until then, every integrated-execution check is recorded as PENDING or
NOT RUN in the track report; none was fabricated.

## 7. Integration items

- **E04-II-01 (Studio / C02 owner):** add the `zarc_identity` pin block to
  the Studio project manifest schema and persistence codec; until merged
  #634, Studio projects cannot carry ZARC workspace pins.
- **E04-II-02 (B09 / Studio coordination):** extend the provider-bridge
  handshake beyond protocol version to a project identity echo with pin
  verification on both sides.
- **E04-II-03 (C13 owner):** surface built/deployed-stage identity records,
  trace/provenance findings and verification envelopes in Studio panels.
- **E04-II-04 (B09 owner):** align the Studio sharing package
  (`tools/project-sharing-package.mjs`) round trip with the H0 exchange
  package contract (`interfaces/schemas/engineering-exchange/delivery.json`).
- **E04-II-05 (B02 owner / integrator):** any new schema required by H1–H8
  must go through `interfaces/schemas/coverage-manifest.json` owners; this
  track adds no schemas (digests are pinned for ZARC–Studio parity).

## 8. Verification

`tests/test_e04_project_identity.py` verifies the EXISTING behavior cited
above read-only (fixtures and published documents are never modified; all
writes go to temporary directories): workspace pin loading and tamper
refusal, schema registry pinning, trace/provenance cleanliness of the pinned
supplier fixture, verification-record sealing, configuration identity chain
match/hold and self-pinning, built-stage digests computed from bytes,
protocol advertisement/negotiation, recording seal/footer verification,
capture-view identity modes, host readiness, reproduction/replay pinning,
and the gap register ↔ design document agreement check.