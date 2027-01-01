# Changelog

All notable changes to this project are documented in this file. The format
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); the software
package version follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html)
and is declared in `pyproject.toml`.

Development changes and requirements baselines are tracked separately. The
authoritative history is the repository commit and release history.

## [Unreleased]

Post-1.0.0 maintenance on `pre-main`: a dependency wave and the runtime guards and generated
prose it stranded, now followed through at every site that restates a pin.

### Added

- **Vendored OAIF 6.0.0 link navigation, dated 2026-12-30.** The full-estate review of 2026-12-30 left one
  finding open: twenty inline Markdown links inside `docs/upstream/oaif-6.0.0/` name a path the mirror does
  not carry. Measured at `dc5b26d8e9a` with `python -m unittest tests.test_oaif6_vendor_navigation`, fourteen
  of the twenty resolve to bytes this build already holds and digest-pins in
  `src/engineering/integration/oaif/contract/` — the vendor splits the release by use, so the prose mirrors
  under `docs/upstream/` and the payloads it cites live beside the consumer — and six name an upstream path
  that `docs/upstream/oaif-6.0.0/VENDOR-MANIFEST.json` inventories without mirroring: four `informative`
  edition-6 sample leaves the vendor tool excludes by design, and upstream's own release checklist. No
  mirrored byte was edited, because editing one would make `authority.json` describe bytes that do not exist
  at the commit it names. `docs/governance/oaif6-vendored-link-navigation-2026-12-30.md` states, per link,
  where the target is or why it is not vendored, and `tests/test_oaif6_vendor_navigation.py` (11 tests)
  re-derives that table from the tree in both directions: a new dangling link fails, a stale row fails, an
  executed row must land on bytes whose SHA-256 reproduces the pin, and an un-vendored row must link the
  commit `authority.json` actually pins. Perturbation control: one appended link in a mirrored document
  turned the gate red with two named findings, and the restored file left `git status --porcelain
  docs/upstream/` empty, so no pinned byte moved.

- **Edition 6 interoperability wave A: six scoped-subset ledger rows over twenty new codec modules,
  dated 2026-12-30.** The owner directive of 2026-12-30 asked for the Edition 6 interoperability surface
  to be implemented rather than declared. Measured against `b9269c6a261`, this branch adds 20 modules
  under `src/engineering` and 19 under `tests/` (`git diff --name-status b9269c6a261 -- src tests |
  grep -c '^A'`), spanning MQTT, DoIP, LIN, DBC, MDF 4.20, DDS-XTypes CDR, protobuf, Sparkplug B, AMQP
  0-9-1, UDS, FMI model descriptions, the GraphQL SDL projection, OpenAPI/AsyncAPI document projection
  and the OPC UA binary Variant subset, and records six of them as evidence in
  `docs/governance/oaif6-interop-capability-ledger-2026-12-28.json`: `E6I-S-MQTT-FWD`, `E6I-S-DBC-FWD`
  and `E6I-S-GRAPHQL-FWD` at METADATA_PROJECTION, `E6I-S-ASAM-MDF-FWD`, `E6I-S-DDS-XTYPES-FWD` and
  `E6I-S-OPC-UA-FWD` at SYNTHETIC_EXCHANGE. Rows went *up* from 50 to 56 and the tier census to
  `DECLARATION 32 / SYNTHETIC_EXCHANGE 9 / METADATA_PROJECTION 9 / VIRTUAL_WIRE_EVIDENCE 3 / NONE 3`,
  which still satisfies the ledger's own dominance law (DECLARATION + NONE outrank the tiered
  population). Every citation was written by measuring it: the row authoring script re-derives each
  row's tier through the gate's own `derived_ceiling` and `executing_tests` and refuses to emit a row
  the gate cannot reproduce, so the recorded line numbers are the declaration lines at the commit that
  ships them.
  No `kind: catalogue` row was promoted. The ledger caps every catalogue row at DECLARATION
  (`tests/test_oaif6_interop_ledger.py:70` `CATALOGUE_CEILING`, refusing above it in `validate`), because
  LANGUAGE.md:46 says mapping acceptance confers no native protocol support; the credit for real code
  therefore lands in new scoped-subset rows beside them, and the ten falsified `scope_limitation`
  sentences were corrected by dated clause rather than rewrite. Ten targets stay at DECLARATION with a
  written reason -- UDS, DoIP, LIN, protobuf, Sparkplug, AMQP, OpenAPI, AsyncAPI, FMI and DDS 1.4 have
  modules whose entrypoints do not resolve an Edition 6 mapping row, and the honest repair is to change
  that code, not the tier field; the per-target cap is recorded in the ledger's
  `implementation_wave_a_2026-12-30` block with the modules, line counts, test files and test methods
  measured for each.
  CORRECTION 2026-12-30 (integration): the 20/19 in the first sentence was measured before the 
  integrator's three repair commits and its predicate was the unfiltered `grep -c '^A'` over `src tests`, which counts C and header files too. Re-measured on the integrated tree with a suffix filter -- `git diff --name-status b9269c6a261 -- src tests | grep '^A' | awk '{print $2}' | grep -cE '^src/engineering/.*\.py$'` gives 21, and the same predicate over `^tests/.*\.py$` gives 20, with 49 added rows in total across `src` and `tests`. The twenty-first `src/engineering` module is `src/engineering/simulation/oaif6_lin_projection.py`, created by the LIN split that this branch owes `tests/test_module_size_ledger.py`: the frame module had been carried from 871 to 909 lines by the identifier-domain repair and became the fifth member of the 900-1000 tier, whose bound the gate refuses to raise.
  Two gate censuses in `tests/test_oaif6_interop_ledger.py` grew because the population grew, not because
  a threshold moved: the tiered-src-cited census from 15 rows over 7 symbols to 21 over 13, and the
  fail-closed-token census from 4 row ids to 11, each superset of the previous list and asserted to be
  one. The refusal-surface class was rewritten from a transcribed list of five refusing tuples to a
  derivation -- every one of the 32 catalogue tuples is asked live, and the assertion is that admission
  agrees with the presence of a tiered row for that tuple, pinned at 11 admitting and 21 refusing so an
  empty partition still fails.

- **Edition 6 interoperability wave B: 327 new test methods make 185 refusal laws falsifiable, dated
  2026-12-30.** Wave A shipped the codecs; this wave made their stated refusals falsifiable, tests-only by
  construction. Eleven lanes, one per codec family, each in a detached worktree off the wave-A tip, with no
  lane allowed to edit `src/`, `docs/`, `.github/` or a generated artifact and none running a generator. The
  integration run re-measured every claim on the merged tree instead of transcribing a lane report: 15 test
  files touched, one of them new (`tests/simulation/test_oaif6_uds_transport.py`, 30 methods where the
  transport module had previously been tested only through the UDS service suite), and test methods across
  those files 614 to 941 under the repository's own predicate `re.findall(r'def (test_[a-z0-9_]+)', blob)`.
  The battery over all 415 tracked test modules at the merged tip is 405 green and 10 red, and the ten are
  host-conditional and untouched by this wave -- `git diff --name-only 05551e01b..HEAD` returns fifteen paths
  all beginning `tests/`, and the failures are an unsupported PyTorch runtime, `WinError 1314` for symlink
  privilege, and missing native/reference-host fixtures.
- **The measured residue that wave C now owns.** A new instrument, `refusal-census-waveb.py`, resolves every
  raisable machine token (AST: a string literal call argument, or a module-level `UPPER_SNAKE` constant
  passed to a call) against `tests/` under two predicates -- textual, so the wave-A baseline is directly
  comparable, and asserted, meaning the token appears in a non-docstring constant inside a `def test_*` that
  dereferences the refusal itself (`.reason`/`.detail`/`.token`, `assertRaises`, or a `refus*`/`reason*`/
  `require*` helper, with one hop of indirection for the table-driven idiom). Raisable codes 959 to 964 (the
  delta is the LIN projection split plus a wider constant rule, recorded rather than smoothed); tokens with
  no mention in any test 201 occurrences to 3, which are 195 distinct tokens to 3, the six shared by two
  modules named in the record. Of those 195: 185 are now asserted with a dereference, 7 are named without
  one, and 3 remain absent because their guard cannot be false for any input its module accepts --
  `PRESERVATION_FAILED` at `src/engineering/simulation/oaif6_amqp_session.py:892`, `DESCRIPTOR_DIGEST` at
  `src/engineering/simulation/oaif6_fmi_description.py:757`, `EXPANDED_NODE_ID_MASK` at
  `src/engineering/simulation/oaif6_opcua_binary.py:573-576`. Three lanes proved that independently and,
  under their brief, reported instead of faking a passing test; the repair wave carries them.
- **What wave B does not claim.** No catalogue row moved tier and none could: adding a test that makes an
  existing law falsifiable is not evidence of a new capability, it is the precondition for ever claiming the
  old one. The ledger gained a `test_hardening_wave_b_2026-12-30` block carrying the counts above with the
  predicate that produced each, and its `tiers_after` is read from the wave-A block rather than restated.

- **Edition 6 interoperability wave C: eighteen modules hardened to real codecs, and the instrument that
  keeps a wave record from rotting, dated 2026-12-30.** Eleven lanes (`mqtt`, `lin`, `uds-transport`,
  `uds-service`, `doip`, `opcua-binary`, `protobuf-sparkplug`, `amqp-fmi`, `document`, `mdf`,
  `opcua-service`), each branched from `148d06254` and merged `--no-ff` onto the wave-B tip so lane commits
  stay inspectable; the serial integration loop reported 11 of 11 CLEAN with zero conflicts outside the
  tree-bound register, so it never halted. Against `origin/pre-main 093f45804`: 65 commits, `39 files
  changed, 6699 insertions(+), 176 deletions(-)`, and exactly one file is an addition
  (`tests/simulation/test_oaif6_uds_transport.py`) -- wave A landed the modules, this wave is depth, not
  file count. Test methods in the fifteen files wave C touched moved 941 to 1,051 under the repository's own
  predicate `re.findall(r'def (test_[a-z0-9_]+)', blob)`, and over the whole interop simulation surface
  (`tests/simulation/test_oaif6_*.py`, counted per committed blob with `grep -cE "^[[:space:]]*def test_"`)
  pre-main's 599 becomes 1,012 here.
  Two cross-campaign collisions were repaired rather than budgeted: PR #1894's `SocketPairPortabilityTests`
  refused the mqtt lane's explicit `socket.socketpair(socket.AF_INET, ...)` at
  `tests/simulation/test_oaif6_mqtt_transport.py:645` (now the family-less form every sibling fixture uses,
  and that module then ran `Ran 51 tests OK` on a Windows host, which is a portability confirmation rather
  than a Linux-only green), and one ledger citation drifted -- `E6I-S-MQTT-FWD` / `read_event_publish`
  moved 929 to 936 because the lane inserted lines above the symbol the citation names.
- **A wave record is now a claim the tree answers.** Wave A's and wave B's records sat in the ledger with
  nothing reading them (`grep -rn "test_hardening_wave_b_2026-12-30" tests/` returned no hits), so a count in
  either could stop being true and the suite would stay green. `implementation_wave_c_2026-12-30` is
  published additively (+308 lines, ledger 148,206 to 159,518 bytes, nothing rewritten) and is derived from
  git objects by `zonal-lab/interop-2026-12-30/wave-c-record.py` -- `methods_before` through
  `git show 148d06254:<path>`, `methods_after` from the committed blob at HEAD -- and the writer aborts
  unless its lane table reconciles with `git diff --name-only origin/pre-main..HEAD`, so a touched file
  cannot be omitted. `WaveRecordCurrencyTest` (+174 lines, 9 tests, of which 7 are mutation controls) then
  enforces five laws as exact equality: the after-counts equal the disk census, the map and the lane table
  name the same files, the chain law `waveC[file].methods_before == waveB[file].methods_after` holds for
  every shared file, wave B's published counts reproduce at `148d06254` (all 15 files, re-checked at the
  wave-B head `312000851` too, zero mismatches), and the totals derive from their maps instead of being
  typed beside them. It also refuses a tier that moved in `rows` without a wave record saying so.
  `tests.test_oaif6_interop_ledger` went 45 to 54 tests.
- **The residue wave C records instead of hiding.** Four ledger rows carry a wave-C citation and fourteen
  hardened modules are cited by **no** row, which is lawful at the DECLARATION tier -- a catalogue row is
  capped there by `CATALOGUE_CEILING` because LANGUAGE.md:46 says mapping acceptance confers no native
  protocol support -- so the exact set is pinned in `uncited_modules` rather than left as prose, and the day
  a citation is added the validator forces the record to move. Separately, the sixteen unmerged wave-A-era
  `interop/*-2026-12-30` heads were adjudicated rather than assumed stale: every file each created exists on
  `origin/pre-main` (zero `ABSENT` rows), pre-main's test-method count is `>=` the lane's for all nine
  differing test files, and the three source files that read longer on a lane head are accounted for --
  `graphql`'s 995-line monolith and `mdf`'s 980-line module were split into the two-module shape pre-main
  carries, and the LIN lane's `decode_projection`, `encode_projection`, `round_trip` were moved into
  `src/engineering/simulation/oaif6_lin_projection.py` rather than lost, which closes the LIN byte-divergence
  item opened the same day.
- **What wave C does not claim.** No row's `evidence_tier`, status, decision value, selector or ceiling moved,
  no schema, catalogue row or generated artifact was widened, and acceptance remains NOT RUN; the record's own
  `not_claimed` field states that a census of what code does is not a verdict on whether it conforms. Gates as
  measured on `7ad471d83`: the sixteen-module union
  (`test_review_register_currency`, `test_skip_budget`, `test_tooling_layout`, `test_module_size_ledger`,
  `test_automation_surface_pins`, `test_package_layering`, `test_generate_test_command_map`,
  `test_acceptance_no_claim_ratchet`, `test_terminology_inventory`, `test_assessment_pin_verification`,
  `test_assessment_identities`, `test_assessment_reconciliation`, `test_oaif6_interop_ledger`,
  `test_header_status_surface`, `test_overview_claims`, `test_portal_claims`) reports `Ran 373 tests` / `OK`
  with zero failures, errors or skips, and three generators were confirmed current rather than assumed --
  `package_layering --check` (21 edges over 7 packages), `automation_surface_pins --check` (50 workflows) and
  `generate_test_command_map --check` (734 suites, 56 rules) each answered *already current*, so no no-op
  regeneration commit was made.

- **Edition 6 interoperability wave E: five tuples that refused a leg before now admit one, dated
  2026-12-30.** Five lanes (`can`, `dds`, `grpc`, `shm`, `tsn`), each cut from the pre-main tip
  `f3e325029769` and merged `--no-ff` onto `interop/wavee-integration-2026-12-30`. Against
  `origin/pre-main`: 13 commits, `16 files changed, 6425 insertions(+), 30 deletions(-)`, ten of them
  additions (`git diff --name-status origin/pre-main...HEAD | grep -c '^A'`). Five modules under
  `src/engineering/simulation/` and their five test modules: an Edition 6 classic-CAN frame codec
  (`oaif6_can_frame.py`), the CDR/XCDR v1 encoder the `E6I-05-DDS` tuple never had (`oaif6_dds_topic.py`),
  a gRPC wire layer that resolves its own Edition 6 tuple instead of importing one (`oaif6_grpc_wire.py`),
  an OAIF-style shared-memory stream layout keyed to `E6I-29` (`oaif6_shm_layout.py`) and a modelled
  802.1Qbv gate control list for `E6I-30` (`oaif6_tsn_schedule.py`). Test methods in the sixteen touched
  files move 297 to 567 and the `tests/simulation/test_oaif6_*.py` series moves 1,073 to 1,343, both under
  the repository's own predicate `re.findall(r'def (test_[a-z0-9_]+)', blob)` counted per committed blob.
  Five scoped-subset rows were ledgered -- `E6I-S-CAN-FRAME`, `E6I-S-DDS-FWD`, `E6I-S-GRPC-FWD`,
  `E6I-S-SHM-LAYOUT`, `E6I-S-TSN-GCL` -- all at SYNTHETIC_EXCHANGE over `binding_surface:
  REAL_IMPLEMENTATION`, taking `summary.rows_total` 65 to 70, `scoped_subset_rows` 25 to 30,
  `SYNTHETIC_EXCHANGE` 11 to 16 and `REAL_IMPLEMENTATION` 30 to 35. The ledger is 193,872 bytes on pre-main
  and 218,785 here.

- **Every tier in wave E was bought from the gate, not from a lane report.** The row authoring script
  re-derives each citation line by walking the AST of the blob at the commit that ships it, re-derives
  `methods_after` and `src_files.lines` the way `WaveRecordCurrencyTest` does, and pulls member, datatype,
  unit, meaning, direction, permitted loss and required preservation out of the catalogue row for the same
  tuple rather than restating them; it refuses to write a file whose serialization it cannot reproduce from
  a row already in it. Three gates that were red before any row existed went green on the code, not on the
  numbers: the `simulation -> integration` import-edge count (the new modules reach the register through the
  injected seam authority, so the edge count is satisfied by construction rather than raised), the tier
  ceiling law (each row's citation is a declaration line a tracked test dereferences), and `e3d4d5b31`,
  which grades `binding_surface` for this tier the way the ledger already grades it elsewhere --
  `REAL_IMPLEMENTATION` now requires METADATA_PROJECTION or better, so the surface cannot be claimed at a
  tier that has not earned it. No budget, ceiling, catalogue row, admitted edge, selector or i18n ratchet was
  widened and no test was deleted, skipped, xfailed or noqa'd.
- **Two stale-pin classes were repaired in the mechanism, not in the assertion.** Wave D's nine earned rows
  made admission true for AMQP, FMI, OpenAPI, AsyncAPI, Protobuf and Sparkplug, while nine assertions across
  five suites still pinned `require_admitted` to refuse them as constants -- false claims about the register,
  not findings about any codec, and invisible to the pre-merge subset; `ad5a9765d` makes the seam authority
  restorable and rebound in `setUp` (it was a module-level singleton, so whichever suite ran last decided the
  other suites' authority) and `260d3491a` replaces each hardcoded verdict with a derivation from the
  strongest live row for the tuple -- in both directions, with a positive control that the compared row
  exists at all. Those pins therefore cannot go stale a third time; the admit/refuse split over the 32
  catalogue rows moved 20/12 to 25/7 by measurement, the tiered-row census 30 to 35, its cited symbols 22 to
  27, and the fail-closed projection id list 20 to 25 -- each with its predicate unchanged and a dated note
  saying so.
- **The wave record chain law is ancestry now.** Wave D compared a shared SHA prefix between consecutive
  waves, which cannot express a wave cut from a descendant of the previous head without naming it;
  `wave_chain_link` asks `git merge-base --is-ancestor <previous head> <this base>` and returns three
  answers, so an unreadable revision is reported as a measurement failure rather than a pass. Four new
  controls bind it: a base cut from an earlier revision goes red by name, an all-zero SHA is a measurement
  failure, a wrong wave E count goes red, and a dated wave block that no `WAVE_KEYS` entry reads goes red.
  The last one found a real gap in the census itself: `implementation_wave_a_2026-12-30` predates the lane
  schema -- it has `targets`, `tiers_after`, `method` and `not_claimed`, no `base`, `head` or file map -- so
  it is excluded by identity and that exclusion is recorded as a finding, not smoothed over.
- **Two bookkeeping omissions that only full discovery could see.** Consolidated run `52740600446` on
  `pre-main f3e325029` reported `verify-studio-integration / regression` and `verify-studio-journeys / native / host`
  as silent exit-1 legs; the studio gate writes suite output to files, not stdout, so the reason is in the
  uploaded artifact: `host_regression: FAIL` because `tests/simulation` discovery was `Ran 2209 tests /
  FAILED (failures=7, skipped=46)` -- and those seven are the same stale-admission assertions listed above,
  which is why both legs are green on this branch (locally: `Ran 2474 tests`, the only reds being
  native-build and staged-migration fixtures this host cannot provision). Two families in the same run are
  *not* that class, and both are omissions the interoperability waves made themselves:
  `tests/test_component_ownership_registry_gate.py` (five failures) because the component detection pattern
  `src/engineering/simulation/oaif*.py` matched seven tracked modules -- wave D's `oaif6_binding_seam.py` and
  `oaif6_doip_binding.py` plus wave E's five codecs -- that the component ownership registry did not account
  for, and `tests/test_e02_oaif_authority_reproducible.py` (one failure) because the seam's docstring names
  the pinned Edition 6 mapping path and the single-reader audit deliberately does not distinguish prose from
  code. Both are repaired by recording, not by relaxing: the registry gains a third revision-qualified claim
  pinned at `3582b1664ea` -- the earliest revision whose tree holds all seven, following the shape waves A
  and the LIN split already use, with the anchor arithmetic and the re-measurement commands written into the
  component's `evidence` -- and `oaif6_vendor.py` gains the sixteenth `READER_ALLOWLIST` entry stating how
  that seam reaches the register, which is the audit's own sanctioned accommodation and stays self-policing
  because `reader_findings()` refuses an allowlist row that stops naming a real read. `tests/test_module_size_ledger.py`
  then re-measures `oaif6_vendor.py` 1,013 to 1,018 for those five lines, under its exact-equality law that
  makes lengthening as visible as shortening. Both modules are green here: `Ran 62 tests ... OK` and
  `Ran 113 tests ... OK`.

- **What wave E does not claim.** Dominance holds at exactly 35 declared (`DECLARATION 32 + NONE 3`) against
  35 earned, so there is *zero headroom*: the LIN METADATA_PROJECTION-to-SYNTHETIC_EXCHANGE upgrade is
  deferred on that arithmetic, not on the merits, and is written into `summary.dominance_note` as an owner
  decision about growing the Edition 6 catalogue. No row claims a peer, broker, ECU, master or HIL rig saw a
  byte: each states delivery as NOT RUN, target behaviour as NOT_ESTABLISHED, `observed_on` as
  `NONE_SYNTHETIC_INPUT_NOT_OBSERVED_ON_ANY_TARGET`, `native_protocol_support` as NOT_CONFERRED, and its own
  declared loss -- CAN identity, DDS acknowledgement, gRPC deadline, SHM `ownership`, TSN schedule. The
  three VIRTUAL_WIRE_EVIDENCE rows are untouched, so the `GROUPS` selector law was never engaged. In the
  record, `head` is the lane tip `3582b1664ea`, not the final tree: the rows, the summary regeneration, the
  re-measured censuses and this entry land after it, which is why `methods_after` reads 268 there while the
  live series reads 270, and why the record's `uncited_modules` lists all five modules -- at that revision
  the citing rows did not exist yet. No §30 baseline state, `approval.json`, `contract/edition6` register,
  requirement text, package manifest or release tag was touched.

- **Edition 6 interoperability wave D: nine rows whose citations are register reads, and the census that
  moved with them, dated 2026-12-30.** Six lanes (`uds`, `protobuf-sparkplug`, `document`, `doip`, `lin`,
  `amqp-fmi`), each branched from the wave C head `5df100ad05f2` and merged `--no-ff` onto the integration
  branch. Against `origin/pre-main 3ea522afc54`: 17 commits, `22 files changed, 3320 insertions(+),
  351 deletions(-)`, three of them additions (`src/engineering/simulation/oaif6_binding_seam.py`,
  `src/engineering/simulation/oaif6_doip_binding.py`, `tests/simulation/test_oaif6_binding_seam.py`) --
  wave D is depth over the modules wave A landed, plus two seams extracted so a codec could resolve a tuple
  without adding an import edge. Test methods in `tests/simulation/test_oaif6_*.py` move 1,012 to 1,073
  (counted per committed blob with `grep -cE "^[[:space:]]*def test_"`), and in the nine files the wave
  touched, 618 to 687 under the repository's own predicate `re.findall(r'def (test_[a-z0-9_]+)', blob)`.
  Nine scoped-subset rows were ledgered -- `E6I-S-UDS-FWD`, `E6I-S-LIN-FWD`, `E6I-S-AMQP-FWD`,
  `E6I-S-FMI-FWD`, `E6I-S-OPENAPI-FWD`, `E6I-S-ASYNCAPI-FWD`, `E6I-S-SPARKPLUG-B` at METADATA_PROJECTION
  and `E6I-S-DOIP-FWD`, `E6I-S-PROTOBUF-FWD` at SYNTHETIC_EXCHANGE -- taking `summary.rows_total` 56 to 65,
  `scoped_subset_rows` 16 to 25, `METADATA_PROJECTION` 9 to 16, `SYNTHETIC_EXCHANGE` 9 to 11 and
  `REAL_IMPLEMENTATION` 21 to 30. The ledger is 159,518 bytes on pre-main and 193,872 here. Dominance holds:
  32 DECLARATION plus 3 NONE still outrank the 30 tiered rows, and no `kind: catalogue` row moved tier --
  `CATALOGUE_CEILING` refuses that, so the credit lands beside the catalogue rows, never inside them.
- **The tiers were bought with a register read, not a recited tuple.** Each of the nine entry points resolves
  its `(target, edition, selector)` through the pinned Edition 6 mapping register at call time and refuses an
  unregistered tuple before it writes a byte, which is what `RESOLVES_ROW` looks for; `probe-seam.py`
  falsifies it independently rather than trusting the lane report -- rebinding the authority to a copy with
  the row deleted flips `edition6_exchange_for_tuple` and `edition6_projection_for_tuple` to
  `MAPPING_ROW_ABSENT`, and a hollow stand-in is refused `AUTHORITY_CAPABILITY_ABSENT`. Because the
  layering census pins `simulation -> integration` at exactly 8 import statements, the seams take the
  authority by injection (`bind_ledger_authority`) on the `oaif6_xcdr_codec` precedent: the edge count is
  satisfied by construction rather than raised, which is the only direction these gates may move.
- **A wave record is now reusable instead of copyable.** `WaveRecordCurrencyTest` addressed waves B and C by
  literal key, so wave D's honest test additions read as wave C's documentation defects (a stale
  `uncited_modules` derived against the live tree) -- the laws now iterate `WAVE_KEYS`, derive each record's
  own uncited census from the ledger blob at *its* head, and keep a monotone live arm. All 56 tests in
  `tests/test_oaif6_interop_ledger.py` are green with the wave D record present, and the generalisation is
  shown to bind it: five single-field mutations go red by name (inflated after-count, live tree below the
  published count, a moved tier, an emptied uncited census, a lane file dropped from the map).
- **Three censuses were re-measured, none was relaxed.** `test_projection_rows_declare_unmet_obligations_in_fail_closed_tokens`
  kept its predicate and grew from eleven ids to twenty; two lanes had written their disclaimer as `NOT_RUN`
  with an underscore, so the AMQP and FMI sentences and `E6I-S-LIN-FWD` were re-worded to carry the canonical
  tokens *inside the row* rather than the selector being widened to accept a near-synonym. The tiered-row
  census went 21 to 30 and its cited symbols 12 to 22. The live admit/refuse split over the 32 catalogue rows
  went 11/21 to 20/12, and `test_catalogue_only_targets_refuse_and_name_the_missing_authority`'s one-sided
  floor of 20 refusals -- which a correct post-wave-D ledger cannot meet -- was replaced by a derived
  complement equality plus an exact pin to the measured 12, which is loud about shrinkage *and* growth where
  the bound was silent about growth. No test was deleted, skipped, xfailed or noqa'd, and no budget, ceiling
  or admitted edge was widened.
- **What wave D does not claim.** No row was earned a `VIRTUAL_WIRE_EVIDENCE` tier and none moved above
  SYNTHETIC_EXCHANGE: no peer implementation, broker, ECU, FMU, master or HIL rig was contacted, so every row
  states delivery as NOT RUN and target behaviour as NOT_ESTABLISHED, and `native_protocol_support` stays
  NOT_CONFERRED. The three wire rows are unchanged by this wave. No `contract/edition6` register, schema,
  catalogue row, §30 baseline, `approval.json` or requirement text was touched, and no release identity moved.
- **Edition 6 interoperability tiers now have to be earned by executed code, dated 2026-12-29.**
  `tests/test_oaif6_interop_ledger.py` graded what a cited function *does* and never asked whether
  anything *ran* it; a census on this revision found three rows above DECLARATION citing code no test
  reached. The validator now refuses that shape: every row above DECLARATION must cite a symbol a
  tracked test imports and dereferences in code (AST-based, so a docstring, comment or string literal
  earns nothing), and every VIRTUAL_WIRE_EVIDENCE row must additionally be named by a selector in
  `verify-priority-batch.yml`'s GROUPS table -- the only leg that provisions the `vcan-zarc` link those
  rows describe. Measured at this revision: 15 rows above DECLARATION over 7 cited symbols, 15/15
  reached by an executing test module, and all 3 wire rows covered by the two modules wired into the
  batch driver in the same change. Three test modules were added or rewritten to make that true rather
  than to relabel it: `tests/test_execution_ledger.py` (11 tests),
  `tests/simulation/test_oaif6_can_binding_virtual.py` and `tests/test_edition6_reverse_lookup.py`.
  Seven neutered arms in the campaign's `mutate-execution-gate.py` each turn a named test red. No tier,
  row or vocabulary entry was demoted, edited away or skipped to satisfy the gate, and no CI verdict is
  claimed: the leg that could raise a wire tier was dispatched, not concluded.

  **Dated 2026-12-30: the sentence above that `verify-priority-batch.yml` is "the only leg that
  provisions the `vcan-zarc` link" described this repository at the time it was written, and it is
  superseded.** Three other legs call the same suites and were red at `6193a9aef472` precisely because
  they never created the link: `native-review / Full Python discovery` (job 162909597055, `FAILED
  (failures=8, errors=5, skipped=53)`), `studio-integration / regression` (job 162909599105, whose
  `simulation.log` in artifact 18197255725 carries the same four tracebacks) and `verify-studio-journeys
  / native / host`, which is the `host` job of `verify-vehicle-demonstrator.yml` reused at
  `verify-studio-journeys.yml:93` (job 162909602359, `Ran 1106 tests in 31.056s` / `FAILED (errors=4,
  skipped=62)`). Each of those three jobs now provisions and tears down `vcan-zarc` at mtu 72 the way
  the batch leg does, so the wire-tier rows are exercised by four legs rather than one. The selector
  rule itself is untouched: `ZARC_REQUIRE_ISOTP` stays set only in the batch leg, so the two modules the
  sentence above describes still earn `VIRTUAL_WIRE_EVIDENCE` only there, and nothing was widened,
  skipped or re-tiered to make the other three legs green. No CI verdict is claimed for this change
  either; the next consolidated run is the instrument.

 ZARC's documentation, ownership
  registry and CI references still described the retired OAIF `0.1.0` candidate tree; these
  records make them describe OAIF **2.0.0 as a non-authorized review candidate** without
  promoting any authority, acceptance or cutover claim. No version was bumped and no code
  changed.
  - `docs/governance/oaif-2.0.0-candidate-consumption-2026-12-19.md` — the measured 2.0.0
    layout (`specification/` 10, `schemas/` 13, `tests/` 19, `bindings/` 2 at
    `932cdee7d47ff94adbf844ca27daca90bb932a30`), the five retired trees at zero entries, and
    the OAIF gate state quoted verbatim (`normative_admission NOT_APPROVED`,
    `consumer_cutover NOT_AUTHORIZED`).
  - `docs/governance/oaif-2.0.0-consumer-fail-open-2026-12-19.md` — **the flagship finding.**
    ZARC's live OAIF consumer adapter cannot recognize a 2.0.0 checkout:
    `src/engineering/integration/oaif_consumer/contracts.py:107` (measured at `39e60daa`) gates a
    checkout's validity on both `schemas/` **and** `specifications/` (plural), while 2.0.0 ships
    `specification/` (singular), so `resolve_oaif_root()` returns `None` and the contract surface
    is never exercised against the candidate. Classified **FAIL-OPEN** on the predicate: three
    distinct checkout states collapsed into one label, so a green job could not tell "2.0.0 works"
    from "2.0.0 was never looked at", and no artifact accounted for the coverage the collapse left
    as a gap. The twelve skips are **named, not silent** — class-level guards whose reason text
    already read `NOT_RUN … not evidence of compatibility`; the first draft of this record said
    "silently inert over all 12 tests", which is corrected in that document and in PR #1541 rather
    than quietly rewritten. Repaired by PR #1541, merged at `b088e8d2`.
  - `docs/governance/oaif-2.0.0-stale-reference-inventory-2026-12-19.json` — controlled
    inventory of 41 stale OAIF reference sites with `path:line`, what each asserts and its
    disposition (`CANDIDATE_REPOINT` 20, `HISTORICAL_IMMUTABLE` 13, `MIGRATED_CANDIDATE` 6,
    `PRESERVE_AUTHORIZED_PATH` 2; 5 rows carry a `BLOCKED_PENDING_APPROVAL` status naming the
    decision they wait on, 1 a `VERIFIED` status, 35 none). `sweep_scope` declares the coverage
    rather than asserting it: **2700** tracked paths at `4acf8985` were read as bytes and searched
    for **11** OAIF revision prefixes; **30** name a revision, **21** were named by the first pass,
    **9** (SR-33 to SR-41) were added by the coverage repair and **0** remain unnamed, and what was
    **not** swept is listed too (untracked/ignored files, the generated `build/` tree, object
    content inside the 2026-12-16 Jira archive). Records six pre-2.0.0 revisions still cited in
    tracked content (`9040bd3f`, `3ccaa7a4`, `0741c52b`, `0ca442da`, `f235db18`, `1312fb79`) plus
    `d5e841f8`. Three sites the commissioning brief did
    not list were found: a fourth `0741c52b` pin at
    `src/engineering/simulation/oaif_review.py:13`, `d5e841f8` at
    `structural-migration-status-2026-12-17.md:16`, and four still-`TO DO` rows
    (`3540`–`3543`) in the generated `master-task-register.csv` that direct owners to review
    retired `candidates/0.1.0-candidate.1` files — alongside 17, 55, 18 and 2 mentions of the
    other four trees that have zero entries at `932cdee7`.
  - `docs/governance/audit-snapshots/2026-12-19-oaif-pin-parity-drift.json` — the 2026-12-16
    pin-parity snapshot carries digests that have since moved. Dated records are immutable
    evidence, so nothing was edited in place: this new record cross-references the original and
    states the drift. Measured — `1312fb79` is an ancestor of `932cdee7` and 274 commits behind;
    `candidates/0.1.0-candidate.1/delivery.json` is absent at `932cdee7`; ZARC's
    `interfaces/schemas/engineering-exchange/delivery.json` moved `d7fc54c0` → `e6876a65`;
    `docs/oaif-review-pin.json` moved `6e7f20c8` → `e2a2c49d`. The Studio side was **not**
    re-measured and is reported `NOT_RUN` rather than assumed unchanged.
- `verify-repository-inventory.yml` now records which OAIF revision its migration-reference
  step describes into the job summary, and fails if the frozen candidate commit no longer
  resolves in the clone. The workflow had no OAIF pin file to detach against (unlike the Studio
  steps) and consumed `--no-checkout`, so nothing previously named the candidate. The
  `git-fetch.sh clone --no-checkout https://github.com/zarc-labs/OAIF.git` line asserted by
  `tests/test_dependency_shared_provisioning.py:128` is byte-unchanged.
- `docs/governance/prog-e/e01-contract-authority.md` gains the identity of the candidate being
  consumed (§8 and its header) while its conclusion stands unchanged: **ZARC contract authority
  is NOT retired**, and the §3 rule-6 precondition still does not hold.

`docs/oaif-review-pin.json` and `docs/oaif-review-manifest.json` were deliberately left
byte-identical: they record the existing authorized `REVIEW_ONLY` pin, and changing them *is*
the cutover decision, which remains `NOT_AUTHORIZED`. The dead
`tree/main/candidates/0.1.0-candidate.1` links in `README.md` (lines 30 and 61) and
`docs/guides/supplier-adoption.md` (line 15), and the `CMP-X20`/`CMP-X21` rows of
`docs/governance/component-ownership-registry.json`, are repaired by open PR #1533 and were
not duplicated here; the version-identity gap and the `bound_revisions.oaif` inconsistency that
PR #1533 leaves behind are itemized in the candidate-consumption record.
- ZARC can now reproduce OAIF's declared canonical form for the frozen 2.0.0 review
  candidate from committed bytes, without an OAIF checkout on the machine:
  `src/engineering/integration/oaif_candidate/` carries a bounded strict reader
  (`source.py`), the canonical representation re-exported from ZARC's single
  canonicalization implementation (`representation.py`, so no second digest helper
  exists on this path), and `vectors/oaif200-anchor-set.json`, 31 upstream authority
  digests recorded at `932cdee7` across six declared candidate formats.
  `tests/test_oaif200_canonical_anchors.py` reproduces all 31 from
  `docs/upstream/oaif-2.0.0/` and refuses to skip. It is a determinism and byte-identity
  proof only: OAIF's own gates at the pinned revision still read `normative_admission
  NOT_APPROVED` and `consumer_cutover NOT_AUTHORIZED`, and product acceptance remains
  NOT RUN.
- ZARC can now name the OAIF generation it is refusing. `src/engineering/integration/oaif_candidate/contract.py`
  carries `UNPINNED_DIALECT_OBSERVATIONS` / `KNOWN_UNPINNED_DIALECTS`, and a contract whose `format`
  field is an observed foreign dialect is refused with a message stating the observed dialect, the
  pinned dialect, the authority record that pins it and the upstream gate that keeps it there —
  instead of the `must be the constant 'oaif/2.0.0'` text a mistyped token already produced. Before,
  a reader could not tell "this is a generation nobody authorised into this repository" from "this
  field is garbage", and the two belong to different owners. Membership of that table changes prose
  only: both branches raise the same `ContractRefusal` with the same location and rule `OAIF2-005`,
  and acceptance is still exactly one dialect. Measured cost: naming 31 real upstream identifiers
  raised the token census's out-of-band denominator from 47 to 78 while the pre-2.0.0 denominator
  stayed at 40. Each of the 31 was re-measured in the integrating change against the OAIF object
  store (`git -C <clone> grep -l -F <token> 06a2948302943e924b780a64076124cd7983a967`) rather than
  carried from the lane that wrote the strings, and its adjudication row publishes the upstream file
  count and example paths. `tests/test_oaif200_dialect_refusal.py` (23 tests, 0 failures) pins the
  routing, the known-answer controls and the quoted pin constants; its sibling-dependent limb sits
  behind a `SkipTest` naming `OAIF_REPO`, so a green run neither needs nor silently assumes a
  foreign checkout. Recognising a generation is not authorising one: `consumer_cutover` remains
  `NOT_AUTHORIZED` upstream and no pin moved.
- The instrument behind that record: `src/engineering/tooling/verification/oaif_format_tokens.py`
  gained `UPSTREAM_OBSERVATION_REVISION` and `upstream_dialect_observation()`, which enumerate the
  format identifiers and contract dialects a given upstream revision publishes by reading its
  **object store** rather than any working tree, and write the result into `docs/governance/
  oaif-200-format-token-coverage-2026-12-19.json` as `SINGLE_SIDE_MEASURED` with both not-run sides
  named (upstream's reference validator was never run against ZARC documents; ZARC-Studio holds no
  leg for any of these tokens). `tests.test_oaif200_format_token_coverage` is 22 tests, 0 failures.
- The candidate's JSON Schema applicator gap is closed. `engineering.oaif2.validate` refuses any
  keyword it does not implement — the correct default — but it implemented only what the five pinned
  authority schemas use, so `check_schema` refused `binding-catalog.schema.json` (`allOf` at
  `$.properties.entries.items`) and `qualification.schema.json` (four `anyOf`): ZARC carried the
  bytes of two of the thirteen vendored schema families with no structural enforcement behind them,
  the same shape of gap that leaves nine format tokens `SINGLE_SIDE_MEASURED` in the coverage
  register. Draft 2020-12 `allOf` / `anyOf` / `not` / `if`-`then`-`else` are now applied in place,
  `$comment` and `default` are pure annotations, `items: false` means "no elements" instead of
  crashing, and `then`/`else` without `if` is refused as an authoring error rather than read as
  vacuous truth. Every other keyword still refuses, so nothing was widened to make two grammars pass.
- ZARC's canonicaliser is scored against upstream's published corpus rather than only against
  ZARC's own vectors. `tests/test_oaif2_conformance_corpus.py` (11 tests) re-emits 35/35 corpus
  files byte-identically against the digest `conformance/manifest.json` publishes for each entry,
  matches 22/22 ACCEPT vectors on canonical bytes, sha256 and octet count including both
  `restricted-yaml` legs, and reproduces the published cause for 13/13 REFUSE vectors — upstream's
  own bar is "refusal, not an identical error string". ZARC's 22 self-authored vectors overlap that
  corpus by zero ids, which is exactly why a fully green ZARC suite proved nothing about the bytes
  upstream ships.
- Three prose claims became three instruments. `tests/test_oaif200_contract_rule_matrix.py`
  (44 tests) enumerates every rule id `oaif_candidate/contract.py` can raise and proves each is
  exercised, including `OAIF2-029`, which has no call site at all.
  `tests/test_oaif2_model_field_tables.py` (36 tests) derives the field tables in
  `src/engineering/oaif2/model.py` from the models instead of trusting a citation.
  `tests/test_oaif200_binding_catalog_accounting.py` (12 tests) gates the dated observation in
  `docs/governance/oaif-binding-catalog-delta-2026-12-23.json` against the catalog ZARC vendors —
  the internal coherence of executable slice against exercise kind, the arithmetic of the delta ids,
  and the fact that the one retired id (`REGIONAL-OEM`) is named by no other tracked file while
  ZARC's code still names 18 of the 19 `PLANNED_NOT_TESTED` ids. Each suite was falsified before
  commit by tampering with the artifact it reads; for the binding-catalog gate that included
  removing its own self-exclusion, which moved the named-id count from 41 to 67 and made the
  retired id appear, proving the assertion is not vacuous.
- **`docs/governance/estate-archive-retirement-2026-12-29.md` — what the estate prune destroyed, written
  before it destroyed it.** The owner directive of 2026-12-29 was explicit that no archive, stale branch,
  stale commit or stale worktree was to survive, which overrides the recovery-insurance posture of the
  earlier acts that kept 176 MB of `git bundle` files as the last carrier for retired refs. A deletion
  that large needs a measurement, not a memory, so the record carries: the recomputed SHA-256 and ref
  count of all eight bundles; the per-bundle split of tips carried by a live remote head versus not
  (74 of them were not, tested by peeling `refs/tags/*` to `^{commit}` first, because testing a tag
  object against `--contains` is vacuous); the blob-level census that is the actual licence for the
  deletion — 87 paths added across those 74 tips, 9 identical at `main`, 78 present with different
  bytes, **0 absent**; and the pull-ref overlap showing which tips the platform still holds anyway. It
  also names what it does not claim: the superseded byte-versions of those 78 paths are gone, no deleted
  revision is described as verified, and the sentence in
  `docs/governance/release-identity-2026-12-25.json` that pointed at a bundle as the surviving carrier is
  no longer true in the present tense. Three stale dev-server processes holding two scratch trees were
  stopped after those trees proved empty and not repositories, and two empty directories whose handles
  another live process still holds are recorded as remaining rather than forced away. Two passages of
  that record were then corrected against the tree rather than left as written. §2 now states the
  commands behind the **0 absent** headline, because "paths its delta adds relative to `main`" described
  a two-dot comparison it did not use: the census ran `git diff --name-only --diff-filter=A
  "$main...$tip"` — three-dot, so *added since the merge-base*, which a path may be while still existing
  on the trunk — and resolved each path by blob with `git rev-parse "$main:$f"`, with the zero reported
  alongside 0 `OBJECT_UNREADABLE` and 0 `ABSENT:` rows. §7 claimed `tests/test_studio_edition6_parity.py`
  was "the only host-path dependency in the suite"; it is not — `tests/test_studio_operation_matrix.py:651`
  reads the same variable and skips eight more tests from `setUpClass`. Both are now named, together with
  the measurement that neither variable is exported by any workflow, which is why the deletion moves no
  hosted verdict and why the real Edition 6 parity enforcement is the `verify-studio-paired-native.yml`
  checkout of the basis revision rather than either skip. §1 also writes one bundle by basename, and says
  so in place: its full filename folds, after `normalized()`, into a two-word mapped `review` term in
  `docs/standards/terminology.json` — the one whose preferred form is "Evidence Package" — and
  `gating_finding()` exempts only vendored bytes and the archived register's single `Quality Gate`
  quotation, so a fresh occurrence in a ZARC-authored document fails `check-terminology --enforce` with no
  lawful disposition available. The mechanism is not theoretical: the first draft of this sentence named
  the term literally, and the gate reported this file at that line. The SHA-256 column carries the
  identity the name would have carried.
### Changed

- `protobuf` moved 7.37.0 → 7.37.1 in the native verification lock, at every site that restates it.
  Dependabot's PR #1717 changed only the pin line, and `tests/test_dependency_campaign_pins.py`
  refuses that: its `ProtobufPinCoherenceTests` docstring names the failure mode being closed — a bump
  that moves the lock alone "stalls the run twice over", because
  `.github/scripts/provision-full-python-campaign.sh` validates the accepted pin format before pip
  runs and `src/engineering/simulation/service_ipc.py` refuses an installed version it does not name,
  so the cross-language wire comparison never executes. Measured before landing, not assumed:
  `https://pypi.org/pypi/protobuf/7.37.1/json` publishes 8 files and the lock now carries exactly those
  8 SHA-256 digests (set equality compared against the API response, not a count), and the release
  keeps the shape the file's own comment describes — the sdist, the `py3-none-any` wheel and six
  `cp310-abi3` platform wheels. Moved with the pin: the two comment lines above it, the three runtime
  guards this gate enumerates (`communication_ipc.py` `PROTOBUF_VERSION`, `service_ipc.py`,
  `src/runtime/core/tests/test_native_observation_peer.py`), the three `simulation/vehicle/` documents
  it enumerates, and `docs/guides/python-packaging-boundary.md`, which no gate reads but which states
  the lock's content. Entries that record 7.37.0 as history (`CHANGELOG.md` #1519 lines) are left as
  written: they describe what was true at that bump and are not restatements of the current pin.
  Whether the new peer holds the wire comparison is CI state, not this entry's claim.

  register re-publication fit in one commit. `review_register --write --revision` could only
  derive rows from a commit that already existed, and `--check` reads the register back out of
  a commit object, so a re-publish had to be a separate final commit: measured at `dd5561e5`,
  24 of the last 60 non-merge `main` commits touched only
  `docs/governance/audit-snapshots/2026-12-18-exact-revision-review-register.json`. A register
  now declares `revision_binding`: `COMMIT` (the historical form, and the default when the
  field is absent) still names a `source_commit` that must be ancestral to the tip, `TREE`
  reproduces the tree carrying the file and names no commit. Nothing is relaxed — a `TREE`
  register is still read from a commit object, so rows that do not match the tip's tracked
  tree still fail as `TRACKED_PATH_WITHOUT_ROW`, `RECORDED_DIGEST_STALE` or
  `RECORDED_SHAPE_STALE`, a `TREE` register that also claims a commit is the new
  `TREE_BOUND_REGISTER_NAMES_A_COMMIT`, an unknown binding token is
  `REVISION_BINDING_UNDECLARED`, and `--staged` refuses an unmerged index.
  `tests/test_review_register_currency.py` grows 23 → 34 tests; the count in
  `.github/workflows/verify-architecture.yml` is left stale on purpose, because editing a
  reached workflow also requires republishing
  `docs/governance/automation-surface-pin-register.json`, which refuses a dirty tree.
- The OAIF consumer checkout classifier now measures the layout instead of failing open on a
  skip (PR #1541, merged at `b088e8d2`). `_oaif_checkout_status()` in
  `src/engineering/integration/oaif_consumer/contracts.py` returned four states — `legacy`,
  `oaif200`, `incomplete`, `absent` — and **only `legacy` resolves**: a 2.0.0 tree is named
  `oaif200` and refused with the reason upstream records (`consumer_cutover NOT_AUTHORIZED`),
  pointing at `engineering.integration.oaif_candidate` as the candidate path.
  **Dated correction, 2026-12-23:** four states were not enough to separate generations.
  `schemas/` plus singular `specification/` is true of the pinned candidate *and* of current
  upstream `main`, so a 4.0.0 tree was being reported as `oaif200`; the classifier now returns
  five verdicts (`absent | legacy | oaif200 | unpinned_generation | incomplete`) and takes the
  expected version from the pin record instead of a literal. See the #1662 entry under
  `### Fixed`. The remainder of this bullet describes what #1541 shipped and is kept verbatim.
  `describe_checkout()`
  reports which retired paths are absent and how much of the legacy surface survives, so an
  incomplete checkout can no longer be mistaken for a compatible one. Retiring the legacy layout
  or repointing `docs/oaif-review-pin.json` is not this change's call: those files,
  `docs/upstream/**`, `docs/requirements/**` and `.github/workflows/verify.yml` are zero-diff in
  #1541. `tests/test_e02_oaif_contract_surface.py` grows 15 → 28 tests with `skipped` still 12 by
  design, because the added tests are the ones that always run; the skip reasons now name the
  checkout that was found, the retired surface, and the accounting class that holds the gaps.
- Nine dependency bumps merged between `30db685b` (the revision `v1.0.0` names) and
  `d3f39bec`: `tomli` 2.3.0 → 2.5.0 (#1515), `coverage` 7.6.12 → 7.16.2 (#1517),
  `protobuf` 6.33.6 → 7.37.0 (#1519), `lxml` 6.1.1 → 6.2.1 (#1521), `cryptography`
  50.0.0 → 51.0.1 (#1514) and `pygments` 2.19.2 → 2.20.0 (#1522) in the pinned
  verification locks, plus `actions/deploy-pages` 4.0.5 → 5.0.1 (#1516),
  `actions/setup-python` 5.6.0 → 7.1.0 (#1518) and `actions/checkout` 4.2.2 → 7.0.1
  (#1520) across the workflows. No lock install was widened or relaxed: every pinned
  install still runs `--require-hashes --only-binary=:all:`.
- PR #1527 followed the `cryptography` bump through the code that named the old runtime.
  Five sites compared `cryptography.__version__` against `"50.0.0"` —
  `src/engineering/platform/signed_update_review.py` and the four suites
  `tests/platform/test_campaign_journal.py`, `tests/platform/test_signed_campaign.py`,
  `tests/platform/test_signed_update_review.py`,
  `tests/test_b08_update_lifecycle_campaign.py`. With 51.0.1 installed those four suites
  reached `skipTest` in `setUp`, so they stopped producing evidence while the job stayed
  green, and the product guard raised the same `ValueError` that
  `tests/platform/test_admission_regression.py` expects from malformed declarations, so
  those assertions passed for the wrong reason. All five now name 51.0.1, and two gates
  (`CryptographyGuardVersionTests`, `GeneratedVersionClaimTests`) fail if a pin and the
  prose or guard that restates it drift apart.
- The generated map's coverage sentence went the same way: `generate_test_command_map.py`
  had `coverage==7.6.12` hard-coded into `docs/verification/test-command-map.md`, which
  #1517 made a false claim in a generated artifact. It reads the pin out of
  `verification-requirements.txt` at render time, and
  `src/engineering/tooling/quality/coverage-floor.json` now points at that lock instead of
  repeating a version.
- `docs/guides/python-tooling.md` recorded "the lock pins `coverage==7.6.12`" as a present
  fact; it states 7.16.2 with the date the number moved. The observation that no workflow
  installs that lock is unchanged and still measured true.
- The protobuf bump (#1519) is now carried through every site that restates it. Three guards
  and three documents named 6.33.6 while the native lock named 7.37.0:
  `src/engineering/simulation/communication_ipc.py`, `src/engineering/simulation/service_ipc.py`,
  `src/runtime/core/tests/test_native_observation_peer.py` and the three `simulation/vehicle/`
  pages. The bump also wrote one digest per published upstream file — the sdist, the
  `py3-none-any` wheel and six `cp310-abi3` platform wheels — and the campaign provisioning
  step rejected that shape. Consolidated run `50418283091` measured both halves of the break:
  `provision-full-python-campaign.sh` aborted with `Unexpected native verification pin format`
  before pip ran, and `native_protobuf_peer` aborted with `Pinned upstream peer version
  required`. The script now accepts one or more `--hash=sha256:` entries per pin line, which is
  the shape `engineering.tooling.dependencies.check_campaign_pins` already admits
  (`test_multiple_hash_entries_accepted`) and the shape the admitted-digest comparison further
  down the same script assumes. Enforcement is unchanged: a pin line still needs at least one
  sha256 digest and the candidate lock must remain a subset of the admitted digests.
- `native_protobuf_peer` is what the version move depends on and what it repairs: the suite
  byte-compares 5,000 records in each direction between the native codec and the upstream
  Python peer, so at 7.37.0 it produces the wire comparison #1526 asked for instead of refusing
  the installed version. In
  the same run `tests.simulation.test_observation_native.NativeObservationTests`
  `test_protobuf_cross_language` had already passed at 7.37.0, and the job that installed the
  lock reported `protobuf-7.37.0-cp310-abi3-manylinux2014_x86_64`.
- `ProtobufPinCoherenceTests` in `tests/test_dependency_campaign_pins.py` fails when the native
  lock, a runtime guard, a vehicle document or the provisioning pin format drift apart. Run
  against `a61031c2313bfc63e99f3bc577e2e2f18b2b5600` it reports seven failing subtests; on this
  tree all three tests pass.
- The `verify-vhl-target-boot` native job capped its provisioning step at six minutes inside a
  ten-minute job, which made the capped retry in `.github/scripts/west-update.sh` unreachable: one
  warm `west update` pass measured 4m25s (run `50413326666`, job `155545981367`, whole job 5m37s),
  so a first-attempt failure plus the declared 20s delay could not finish before the cap. Two
  consecutive runs then died on that cap and on nothing else — `50418283091` (job `155562179685`)
  and `50424481199` (job `155584194510`), each with `The action 'Provision pinned native build
  environment' has timed out after 6 minutes` as the only `##[error]` line in the job log. The step
  now allows 20 minutes and the job 30, in line with the 20–60 minute budgets the sibling jobs that
  call the same script already carry. No pin, assertion, identity check or verdict step changed;
  the restore key embeds this file's hash, so the first run after the change is the cold-cache path
  the new budget is sized for.
- `.github/workflows/verify-repository-inventory.yml` no longer restates the OAIF candidate identity
  as a CI literal. The leg the stale-reference register flagged `REVISION_PREFIX` now derives it from
  `docs/governance/oaif-2-0-0-candidate-pin.json`, and `tests/test_oaif200_candidate_pin.py` (45
  tests, 0 failures) pins that the workflow and the record cannot drift apart. Measured after the
  change `grep -c 932cdee7` over that workflow returns 0; the cross-repo inventory lost its
  `REVISION_PREFIX` row for the file and `named_by_a_stale_reference_row` moved 36 to 35 while
  `files_naming_a_declared_prefix` stayed at 72. The citation moved from a literal to its authority
  rather than disappearing.
- `docs/governance/oaif-2.0.0-stale-reference-inventory-2026-12-19.json` gained an
  `sr14_status_recheck_2026-12-23` block in the shape of the recheck already in that record instead of
  rewriting its own past. SR-14's citation of the workflow is now vacuously satisfied — the file
  names zero revision literals — and its `:59` anchor is left as the 2026-12-19 line number it is,
  now 18 lines late, with the drift stated rather than silently corrected.
- `docs/architecture/package-layering.{json,md}` were re-measured with `package_layering --update`
  after the import repairs below moved 5 real edges onto the already-declared `tooling` <->
  `pipeline` mutual-debt pair (9 to 14). The generator wrote the numbers; the table was not
  hand-edited, the pair was already acknowledged debt, and the gated absolute import graph is still
  acyclic.
- **`verify-native-binding / binding` had its job bound cut below the fetch it bounds.** The leg
  was narrowed from 40 to 20 minutes in `e955dc3b` by a rule of "smallest 5-minute step at least 3x
  the observed maximum", calibrated on 6 runs. In the 15 most recent completed consolidated runs that
  executed this leg it finished 14 times in 5.1-6.8 minutes and was truncated once: consolidated run
  `52440553502` ended the job at 20 min 18 s, conclusion `cancelled`, with the step
  "Provision pinned Zephyr and Renode" still inside `west update` (its own previous run took 4 m 37 s
  for that step). The bound is restored to 40 minutes. Nothing was relaxed to obtain a pass: the
  pinned Zephyr revision, the Renode tarball digest, the two `west build` invocations, the robot
  suite and `verify_metrics.py` all still run and still fail the job, and
  `tests/test_reusable_caller_shape.py` only forbids `timeout-minutes` on a `uses:` caller job, which
  this is not. Measured before editing rather than assumed: `aggregate_verification.py` derives the
  pre-merge budget from declared timeouts, but `PREMERGE_GATES` admits only the four lightweight
  gates, so this leg's bound is outside the 30-minute-per-gate and 60-minute-total budgets that
  function enforces; a second candidate near-miss was checked and rejected, because
  `verify-studio-journeys / synchronized / clock` runs on `verify-synchronized-simulation.yml`'s
  30-minute bound, where its observed maximum of 14.7 minutes leaves headroom, and its 15-minute
  neighbour is `desktop-browser`, whose measured maximum is 0.7 minutes.
### Fixed

- **A socket pair only the writing host could create, two git probes that could hang, and one
  sentence that named the policy term it was disclaiming, dated 2026-12-30.** Consolidated run
  `52702000573` at `main 44be878e1c82` was red in seven substantive legs for six causes; three of
  those legs came from the two causes below, and the full attribution -- including why
  `verify-studio-integration` fails while printing nothing -- is in
  `zonal-lab/fullpass-2026-12-29/tmp/ATTRIB-TERMINOLOGY-STUDIOINTEGRATION.md`.
  (1) `tests/simulation/test_oaif6_mqtt_transport.py:570` created its pair as
  `socket.socketpair(socket.AF_INET, socket.SOCK_STREAM)`. Linux implements `socketpair(2)` for
  AF_UNIX only, so the six streaming tests errored with `OSError: [Errno 95] Operation not supported`
  in `verify-studio-journeys / native / host` (job `163103418709`), again in `native-review` (job
  `163103416563`), and a third time inside `verify-studio-integration`, whose gate prints nothing and
  ends at `return int(status != "PASS")` over the suite logs it collects (artifact `18220795908`:
  `simulation 1`). The family-less call -- which is what every other socket-pair test in this
  repository already uses and what this file's own docstring claims -- is a real kernel stream socket
  on both hosts. Measured here before the change: `hasattr(socket, "AF_UNIX")` is false on this
  Windows host and the family-less pair returns `family == 2`, an emulated loopback pair, which is
  precisely why the lane that wrote it saw green. A parsed census over `tests/` now refuses any
  `socketpair` call that passes a family or a type, and the detector is asserted against the quoted
  pre-fix form so that a zero is a measurement; an AST walk rather than a text scan is deliberate,
  because a text scan matches the control's own string.
  (2) `src/engineering/tooling/verification/automation_surface_pins.py` started `git cat-file` and
  `git rev-parse` through bare `subprocess.run`, the class `PRD-333` bounds with
  `engineering.tooling.run_bounded`; both now use the helper at its 120 s default, and a timeout
  raises `SurfacePinRefusal` instead of being read as "no committed blob" (which would invent a
  divergence) or as "no divergence" (which would invent a clean). `tests/test_tooling_layout.py`
  measures exactly this set: before the change the AST census reported
  `tooling/verification/automation_surface_pins.py: 2` against a ledger with no such key, and after it
  the ledger and the measurement are identical.
  (3) `src/engineering/integration/oaif/edition6_document_projection.py:22` disclaimed being a
  harness for conformance in the exact two-word spelling the terminology policy reserves, which is the
  `action: review` row whose preferred term is "Test Framework". That was the run's only gating
  finding: the 65,785 context-review `UNRESOLVED` dispositions are not in `GATING_ACTIONS`, so they do
  not decide the exit code and never did. The sentence now states the same fact without the phrase,
  and this entry avoids it for the same reason.
  Six perturbations prove the new assertions can fail, each file restored and hash-checked: the
  AF_INET form returns (both guard tests red), the parsed detector is neutered (its own control test
  red), one bare `subprocess.run` returns (`BoundedProcessTests` red), a stalled probe reads as clean
  (`SurfacePinRefusal not raised` red), a stalled blob read returns `None` (same test red), and the
  structural pin is relaxed to count one probe (red). `Ran 40 tests OK` over
  `tests.test_automation_surface_pins` and `tests.test_tooling_layout`, and `Ran 33 tests OK` over
  `tests.simulation.test_oaif6_mqtt_transport`, on this host.

- **Two ratchets that PR #1887 and #1888 crossed without moving, dated 2026-12-30.** `main 44be878e1c82`
  and `pre-main a83e6a4430f6` were red in the full suite on four assertions that no pre-merge subset
  runs: `src/engineering/tooling/verification/aggregate_verification.py` measured 1,280 lines against the
  1,270 in `tests/test_module_size_ledger.py`, and the declared skip census measured SKIP_CONDITION 129
  against the 125 in `src/engineering/tooling/quality/skip-budget.json`. Both were reproduced in an
  isolated detached worktree at `a83e6a4430f6` with no interoperability branch present, so the breach is
  the base's and not a lane's. Neither was repaired by moving a bound to fit new content. The module
  returned to exactly its recorded length by condensing the lines that `88e26ca5b` added (+11/-1 on this
  file: nine comment lines and one reflowed regex line) -- the reason a carrier script counts is still in
  the file, and the census and the six-workflow walk live in that commit's body -- so
  `tests.test_aggregate_verification` reports Ran 52 tests OK with the ceiling untouched. Of the four new
  skip sites, three were deleted rather than budgeted: `tests/test_automation_surface_pins.py` guarded its
  three negative controls on `shutil.which("git")` while calling git twelve unguarded times in the same
  file, and four other modules shell out to git unguarded outright, so on a host without git the register
  gate's own refusal proofs skipped green; deleting the decorators can only make refusals run. The fourth
  is admitted with a record, because the test that executes `.github/scripts/apt-run.sh` through a bash
  driver needs mktemp, coreutils `timeout` and a POSIX exec bit, and deleting its guard was probed rather
  than assumed: the test FAILs in 7.049s on a Windows host whose bare `bash` resolves to an unmountable
  WSL relay. The ceiling therefore moves 125 -> 126 with a `SKIP_CONDITION_126` addition row beside a
  matching retirement row, and `python -m engineering.tooling.quality.skip_budget` reports no findings. No
  assertion was relaxed, no test was skipped or deleted, and no `noqa` or `xfail` was introduced.

- **A third ratchet the same full-suite discovery names, dated 2026-12-30.** Run 52702000573
  (`Consolidated main verification` at main 44be878e1c82, completed/failure) reports Ran 7709 tests,
  failures=5, errors=6: the four assertions above and `tests/test_tooling_layout.py::BoundedProcessTests::
  test_the_ledger_is_exactly_the_measured_debt`, which fails identically in four legs. This entry said
  "three legs" when it was first written; corrected 2026-12-30 by counting the `FAIL:` row for that
  method in each job log -- the same ledger is read by the full-suite leg (7,709 tests), `smoke` (689),
  `declared_python_floor` (285) and `verify-distribution-packaging / boundary` (69). The test enumerates
  every `subprocess.run/check/call/check_output` in `src/engineering/**` carrying no `timeout=` keyword
  and requires the measured dict to equal the reviewed ledger exactly; the census measured 76 sites over
  49 paths against a ledger of 74 over 48, and the per-path diff is exactly one path with no entry at
  all -- `tooling/verification/automation_surface_pins.py`, `None -> 2`. Its message offers two repairs,
  "bound the site or review the ledger", and the ledger option was declined: a gate that hangs is
  indistinguishable from a gate that cleared nothing, which is the reason `git-fetch.sh` and
  `apt-run.sh` exist. Both calls now pass `timeout=GIT_TIMEOUT_SECONDS` (120 s, generous against any
  healthy local object read), so the measured census returns to 74 over 48 and the debt ledger is
  untouched rather than widened. `tests.test_tooling_layout`, `tests.test_automation_surface_pins` and
  `tests.test_duplication_baseline_gate` report Ran 50 tests OK.
  **Corrected again on the merge of PR #1894, same day.** The shape above describes `a10dd7d0143`;
  the merged tree does not carry it. The two probes in `automation_surface_pins.py` now route through
  `engineering.tooling.run_bounded`, which refuses `timeout=None` rather than accepting any bound the
  caller picks, and a stalled probe raises `SurfacePinRefusal` instead of returning a value that
  either verdict could be read from. The measured conclusion is unchanged under that shape: the file
  contributes zero unbounded sites either way, so the census stays 74 sites over 48 paths against the
  ledger's 74 over 48, and the reviewed debt ledger was not widened. The merged tree was re-measured
  rather than inferred -- `Ran 40 tests OK` over `tests.test_automation_surface_pins` and
  `tests.test_tooling_layout`.

- **Two projections that named one ledger row where the ledger now holds two, dated 2026-12-30.**
  Interoperability wave A added a tiered row beside the catalogue row for six Edition 6 tuples, and two
  modules that had been reading "the row for this tuple" through `assess(...)`/`require_admitted(...)`
  silently changed meaning: `oaif6_xcdr_codec.admission_verdict` began reporting
  `row_tier: SYNTHETIC_EXCHANGE` while the row it is keyed to (`E6I-06-DDS-XTYPES`) still says
  DECLARATION, and `edition6_graphql_projection.project_pinned` began stamping
  `ledger_row_id: E6I-S-GRAPHQL-FWD` where its test pinned `E6I-14-GRAPHQL`. Neither was a test bug to
  paper over: an artifact that shows only the admitting row reads as a catalogue promotion, which is
  exactly the inference LANGUAGE.md:46 forbids. Both now carry both rows -- the verdict gained
  `authority_row_id`, `authority_tier` and `authority_binding_surface`, the projection gained
  `authority_row_id` and `authority_evidence_tier` -- and `tests/simulation/test_oaif6_xcdr_codec.py` and
  `tests/engineering_services/test_edition6_graphql_projection.py` assert the pair, including that the
  authority tier stayed DECLARATION. Separately, `tests/simulation/test_oaif6_mqtt_transport.py` assumed
  one ledger row per target (`expected one governance row for MQTT, found 2`, 10 tests) and now pins the
  exact MQTT population `{E6I-28-MQTT, E6I-S-MQTT-FWD}` while selecting the authority by
  `kind == "catalogue"`; the predicate was narrowed by kind, not loosened by count.

- **A metadata lookup that proved a loss and then discarded it, dated 2026-12-29.** Rows
  `E6I-S-VSS-INV` and `E6I-S-KUKSA-INV` state that the reverse lookup returns "member, unit, meaning and
  the declared loss" and list `declared_loss` under `required_preservation`, while
  `edition6_data_projection.reverse_lookup` validated `row["loss"]` and dropped it from the document it
  published. The register was therefore true about a field that did not exist. Resolved toward the code:
  the function now publishes `declared_loss` (a copy of the row's own list), the exact-key census of the
  returned document and `tests/test_edition6_reverse_lookup.py` moved in the same commit, and the ledger
  text was left as written because the implementation now earns it. Three further controls in this
  campaign were *cannot-fail* rather than wrong and were rebuilt the same way: two
  `tests/test_studio_operation_matrix.py` anchors asserted over a derived value they recomputed
  identically (now driven by extracted `status_disagreements`/`revision_disagreements` predicates with
  positive controls on both sides), and `tests/test_execution_ledger.py`'s entry identity check was
  replaced by a per-entry key, digest-shape and non-claim audit rather than an equality that held by
  construction. One self-reported defect was also retracted rather than left as decoration: an assertion
  on a request frame's byte 12 was written after only confirming it *passes*, and byte 12 is the
  protocol-version field, so it was replaced with structural comparisons against the module's own
  `parse()` (commits `7d34c6392` -> `0c7ba4d04`; the pre-rebase identifiers for those two, `911ea97c7` and
  `81605a12a`, are reachable only from the acting host's local `backup/pre-rebase-interop-2026-12-29`
  after this branch was rebased onto `029744035`).

 Run `52433321951` at
  `d9bf2138e` settled 92 successful, 1 failed, 1 skipped across 94 completed jobs, and the single failure
  is `verify-offline-review-gates / verify-cross-repo-duplication`, step *"Gate the duplication surface
  against the reviewed baseline"* (`::error::new cross-repository exact duplication outside the reviewed
  baseline`, 2026-12-29T02:32:59Z). Six ZARC paths were named: `docs/upstream/oaif-6.0.0/edition6/LANGUAGE.md`,
  `docs/upstream/oaif-6.0.0/specification/core.md`, and four under
  `src/engineering/integration/oaif/contract/edition6/` (`bundle.schema.json`, `genesis-zonal.json`,
  `provenance.json`, `release.json`). Each is byte-identical to the same file in the pinned Studio tree
  (`7df5df3ff`, under `examples/oaif-6.0.0/`), and each equals the blob that this repository's own pinned
  authority records for upstream OAIF `154a75858` — re-checked live for three of the six against
  `zarc-labs/OAIF` rather than only against the committed manifest. They became groups because both
  repositories moved to that one upstream revision on 2026-12-28 (ZARC `2d7a7982` / `ee1f46dd`, Studio
  `7e8c8a9c9`); at the pin recorded when `extension_2026_12_28c` was written, none of the six was in any
  cross-repository exact group. Reproduced locally before touching anything: the scan at these two
  commits reports 165 cross-repository exact groups, 398 exact groups, 0 parse errors and exactly these
  six unaccounted paths, and the checker exits 1 with the same six lines the hosted step printed.
  The remedy taken is the third one the gate itself offers — *"resolve, de-duplicate, or review and
  record"* — as `extension_2026_12_29` in
  `docs/governance/prog-e/duplication-cross-repo-baseline.json`, the same class already accounted for
  these vendor carriers. `zarc_paths` grows 213 → 219, stays sorted, and no existing row was removed.
  Mutation-checked: deleting either the new `edition6/release.json` row or a 2026-12-17 row turns the
  checker red naming exactly that path, so the rows are load-bearing rather than inert, and
  `tests.test_duplication_baseline_gate` is 13 tests OK. This also corrects, by dated addition rather
  than by editing, that earlier block's sentence that `specification/core.md` was "deliberately NOT
  recorded … the exact-blob group no longer exists": Studio's re-pin re-formed the group, so the claim is
  false now and the new block says so while leaving the 2026-12-28 measurement intact. What this does not
  claim: no reviewer, approval or review date; the duplication is accounted, not approved; upstream rights
  clearance stays `NOT_RECORDED`; and the run's one skipped leg
  (`verify-distribution-packaging / Build the local lab image and smoke-run its entrypoint`) is a
  path-filtered conditional at `verify-distribution-packaging.yml:551`, reported as skipped and not as
  executed.
- The cross-repository Studio pin had drifted past its own tolerance and was failing three
  consolidated jobs on `main` as stale governance state, not as a code defect.
  `.github/zarc-studio-pin.json` named `5cda3b26631bc2c4fc565116d335d9ab58b26d51`, which the shared
  gate `.github/scripts/verify-studio-pin.sh` measures 54 commits behind Studio `main` against
  `max_commits_behind_main: 50`. Measured on run `51357494699` at `aaae1b10`: that same
  `::error::Studio pin … is 54 commits behind` line is the first `##[error]` in
  `verify-repository-inventory / inventory`, `verify-studio-paired-native / studio-native` and
  `verify-offline-review-gates / verify-cross-repo-duplication`, and in each log the very next line
  is `Process completed with exit code 1` — three red jobs, one cause, and none of the three jobs'
  own checks ran. `verify-studio-journeys` reads `frozen_baselines` instead, warns on drift by
  design, and stayed green. `studio_commit` now names
  `2c2f0e1344e95c3869cbfe4859127544c7c69b78`, which is Studio `main` and Studio `pre-main` at
  measurement. `max_commits_behind_main` stays 50: widening the tolerance would have quieted the
  gate rather than repaired the drift. Both instruments were re-run against the new value — the lag
  gate reports "merged into main, which is 0 commits ahead" and exits 0, and
  `.github/scripts/verify_studio_pin_green.py --mode enforce` reports
  `result=GREEN_VERIFIED run_id=51022760749 workflow_file=main-verification-pilot.yml
  verdict_job=required-verdict child_count=24`, so the pin names a revision carrying a *completed*
  consolidated verdict rather than merely a branch tip. `frozen_baselines` is untouched, and no
  reviewer, date, approval or qualification is recorded anywhere in this change; it refreshes a
  reachability tolerance. Not repaired here, and a separate cause: `verify-studio-integration /
  regression` fails in the same run on `ValueError: Frozen requirement tree differs`.
- **ZARC #1662.** The OAIF consumer classifier decided a checkout's generation from directory
  presence alone, and `schemas/` plus singular `specification/` is true of the pinned candidate *and*
  of current upstream `main`, so a 4.0.0 tree was answered `oaif200`.
  `tests/test_e02_oaif_contract_surface.py` then asserted its 2.0.0 retirement claim against that
  tree's contents, found `conformance/` — retired at 2.0.0, published again upstream — and raised
  `AssertionError` at import, which aborts collection for the entire suite. Measured on the real
  sibling checkout: old predicate `oaif200`, new predicate `unpinned_generation`, with
  `candidate_version '4.0.0'` read from `governance/release-gates.json` and `VERSION` as fallback.
  The expectation now comes from `pinned_candidate_version()` reading the pin record, with the
  literal kept only as the fallback an unreadable pin cannot silently supply, so the classifier and
  its authority cannot drift. Five verdicts:
  `absent | legacy | oaif200 | unpinned_generation | incomplete`.
- Three independent causes kept the OAIF 2.0.0 canonical-core differential silent, and each was
  invisible from a test summary because a skip reads as a pass to a green run. `OAIF_REPO` defaulted
  to a path that resolves to `C:/OAIF` under this workspace layout rather than to the sibling
  checkout, so the gate-value leg executed nowhere except the one CI job that exports it.
  `_verified_root()` offered only `$OAIF2_ROOT` and a scratch reference tree, so in a clean checkout
  — and in CI — all six byte-differential legs skipped with "no byte-verified pinned source
  available", although ZARC ships and digest-verifies `docs/upstream/oaif-2.0.0/`; that directory now
  qualifies as a candidate, and only if *every* pinned artifact resolves and hash-matches rather than
  the first one alone. The two upstream-module parity legs required a scratch *checkout* of a
  revision when the tests already read that revision's object store, so the parity claim was
  unproven wherever the scratch path was absent; they now materialise the pinned package by blob
  read at the pin's own revision. `tests.test_oaif200_read_dialect_differential` is 20 tests,
  0 failures.
- Two governance CLIs could not print their own usage.
  `src/engineering/tooling/verification/test_category_gate.py` and
  `src/engineering/tooling/pipeline/merge_assessment_batches.py` imported sibling modules by relative
  names that do not exist in their package, so `python -m <module> --help` raised
  `ModuleNotFoundError` before argparse ran. Both targets are absolute now where they live in
  `engineering.pipeline`, and the one relative import that is genuinely intra-package is left alone.
  They survived because nothing calls `main()` — `tests/test_test_category_gate.py` imports
  `check_categories` and `digest` only — and no workflow names either CLI: the structural reason a
  dead entry point is invisible to CI.
- Two docstrings asserted a cross-check against a file that does not exist.
  `src/engineering/integration/oaif_candidate/contract.py` cited `tests/test_oaif200_reference_parity.py`
  and `src/engineering/oaif2/model.py` cited `tests/test_oaif2_model.py`; neither is in this
  repository. Both now state what is actually enforced, including what is *not* differentially
  enforced — for the model, 28 derived tables, 3 pattern-pinned and 1 non-table.
- Declaring the product 4.0.0 and observing OAIF 4.0.0 turned out to collide in one place: the
  instrument that records upstream's release identity spelled it as a quoted literal in live source
  (`UPSTREAM_OBSERVATION_RELEASE["VERSION"]` and `UPSTREAM_OBSERVATION_GATES["candidate_version"]`
  in `src/engineering/tooling/verification/oaif_format_tokens.py`), and
  `tests/test_version_authority.py::test_live_source_holds_no_product_version_literal` scans every
  tracked `src/**/*.py` line for exactly that shape and cannot tell "our release, duplicated" from
  "what upstream's `VERSION` file says". Both statements were true; the number was the ambiguity.
  The measured values now live in `docs/governance/oaif-upstream-dialect-claim-2026-12-23.json` —
  the class of artifact that guard's own docstring already carves out for external provenance and
  dated records — and the module loads that claim, refusing to conclude if the record is unreadable
  or describes a revision other than the one the module names. The guard was not widened and no
  exemption was added: a product-version literal in live source still offends, which is why the
  suite passes at 7 tests with `grep -n '"4\.0\.0"'` over the instrument returning nothing. The
  claim also records upstream's own limitation from the same file — `gate_state_provenance` states
  those gate states are `self_attested: true`, `external_pinned_record: false`, enforced by expected
  dicts in the same editable tree — so what ZARC carries is an observation a re-measurement can
  refute, not an authority. Nothing was pinned and `consumer_cutover` remains `NOT_AUTHORIZED`.
- **One phrase in the duplication record above tripped the terminology check on `main`.** Consolidated
  run `52440553502` at `04300b9146ec332491d3741b9ccd9fb7f97df89d` failed
  `terminology-check / terminology` with exactly one gating finding — line 297 of
  `docs/governance/prog-e/duplication-cross-repo-baseline.json` used a term that
  `docs/standards/terminology.json` carries with `action: "review"` and preferred form
  *"Test Evidence or Test Report"*, and a review-class term in prose needs an accountable disposition
  this record does not claim to hold. The wording is what changed: the sentence now names the
  Actions artifact by its own identifier (`zarc-cross-repo-duplication-evidence`, id `18108420999`)
  instead of that phrase, and every number, blob and command in the sentence is untouched. The phrase
  is deliberately not reproduced here, because quoting it would raise the same finding. Nothing was
  relaxed to obtain the pass: no term left the policy, no `review_words` list was edited,
  `gating_finding()` in `src/engineering/tooling/publication/check_terminology.py` still returns
  gating for both `avoid` and `review` actions, and no disposition was recorded on anyone's behalf.
  Verified with the gate's own predicate rather than a guess — scanning the lines added by
  `d9bf2138e..origin/main` for the policy's gating terms case-insensitively reports 1 hit before this
  commit and 0 after, and the only hit it reports is the one the hosted job reported.
- **And the tally in that same entry was read before the run had finished.** It says run `52433321951`
  "settled 92 successful, 1 failed, 1 skipped across 94 completed jobs". Measured after it completed at
  `2026-12-29T03:38:55Z` it is **97 jobs: 94 success, 2 failure, 1 skipped**. The extra failure is
  `Required consolidated verification verdict / Require every admitted verification call to succeed`,
  which is the derived aggregator and not an independent cause, so the count of causes stays at one and
  the repair described above still addresses it. The error was in the tense, not the conclusion: a
  queued or in-flight run is not verification, and the partial read should have been labelled as one.
  The same retraction was first posted as a comment on PR #1818; this is the durable copy.
- **Two dated Edition 6 records cited host directories that the prune retired.**
  `docs/governance/oaif6-genesis2-virtual-lab-2026-12-28.json` pointed its `authority.mandate` at a
  campaign brief under `C:/workspace/zonal-lab/oaif6-complete-2026-12-28/`, and
  `docs/governance/oaif6-studio-operation-matrix-2026-12-28.json` carries
  `basis.studio_basis_worktree` naming a parity worktree under `C:/workspace/zonal-lab/wt/`. Neither value
  was rewritten: both state where a thing was when the record was authored, which is the provenance the
  record exists to hold. Each instead gains a dated `*_path_status_2026-12-29` sibling beside it, saying
  the path is gone, why the historical value is kept, and what still makes the reading reproducible —
  the genesis2 lane commits (`3c44e506`, `c77eb706`, `88584284`, `55651f07`, `bc48983a`, `3aacf84e`) and
  the Studio basis revision `b60e3241d` were each re-proved an ancestor of the relevant live `main`
  before those sentences were written, so the content survives the checkout. Nothing resolves either
  path: `studio_basis_worktree` is named by no code (measured across every tracked file — one hit before
  this change, in the record itself, with a same-block positive control returning six files for a
  neighbouring key in that document), the workbench directory appears in no test predicate, and the two
  host-path consumers are both environment-driven skips: `tests/test_studio_edition6_parity.py:435`
  (`LiveCrossRepoRun`, one test, needs the pin dir too) and `tests/test_studio_operation_matrix.py:651`
  (`StudioBasisTests`, eight tests, skipped from `setUpClass`) both read `ZARC_STUDIO_BASIS_DIR` and skip
  when it is unset, which is the state on every hosted runner — no workflow exports either variable —
  and now on this machine too. The hosted Edition 6 parity enforcement is a different channel:
  `verify-studio-paired-native.yml:91,100-103` checks the Studio basis revision out of the remote and
  passes it as `--studio-basis-dir` at `:118`, so it never depended on a host directory. Five `src/engineering/services/*.py`
  docstrings and one genesis fixture cite the retired checkout in the shorter
  ``Studio-parity-basis/<file>:<lines>`` provenance form; those citations are left as authored, named in
  the retirement record rather than silently rewritten, because they document what was read where.
  Pre-existing dead path citations at `docs/governance/branch-consolidation-2026-12-16.md:90` and
  `docs/governance/delegated-decisions-2026-12-18.md:301-318` are likewise left as authored and listed.
- **A declared cross-repository mirror reached the duplication gate because the Studio pin advanced.**
  Consolidated main run `52557169688` at `333eaa6221` settled `completed/failure` with **97 jobs: 94 success,
  1 skipped, 1 failure** plus the derived aggregator, and its only real red leg is
  `verify-offline-review-gates / verify-cross-repo-duplication` (job `162630250668`), step *"Gate the
  duplication surface against the reviewed baseline"*, naming exactly three ZARC paths —
  `simulation/virtual-communication/vehicle-composer.mjs`, `simulation/virtual-communication/vehicle-lab.md`
  and `simulation/virtual-communication/vehicle-lifecycle.mjs`. None of the three is a new copy: all three
  entered `main` through merge `2ca4ca71d` (pull request #1840, `feat/live-virtual-vehicle-lab`,
  2026-12-29T12:58:26Z). The group formed when `.github/zarc-studio-pin.json` moved to Studio `f2cb5126`,
  because Studio's counterparts are ABSENT from the superseded pin `a5bb2751` — measured with
  `git rev-parse <rev>:<path>` for `lab/vehicle-composer.mjs`, `lab/vehicle-lifecycle.mjs`,
  `sdk/lab/vehicle-composer.mjs`, `sdk/lab/vehicle-lifecycle.mjs` and `docs/virtual-vehicle-lab.md`. Blob
  identity, read from each object store: `3a44450066006808a8b563f63596af1b4cd9a423` for the composer on all
  three sites, `f462d4ee31bc933f747749fb2b8289ef0a659bf3` for the lifecycle model, `84e09cd74346a7ad424fdcd69e9ed0664bc68325`
  for the lab document. The direction is stated by both repositories already: Studio's
  `architecture/reuse-catalog.json` component `behavioural-vehicle-lifecycle` (decision `adapter`) says
  "mirrored from ZARC", and `simulation/virtual-communication/README.md:155-156` says the same from here.
  Reproduced before touching anything: the scan at `a5f105dea` against `f2cb5126` reports 168
  cross-repository exact groups, 401 exact groups, 0 parse errors and exactly these three unaccounted paths,
  and the checker exits 1 with the same three lines the hosted step printed. The remedy taken is the third the
  gate itself offers — *"resolve, de-duplicate, or review and record"* — as `extension_2026_12_29d`;
  `zarc_paths` grows 219 → 222, stays sorted, and no existing row was removed. Deletion was refused on
  measurement, not preference: `vehicle-assembly-cli.mjs:4-5`, `vehicle-composer.test.mjs:4-5`,
  `vehicle-lifecycle.test.mjs:4` and `.github/workflows/verify-native-core.yml:182` consume ZARC's copies,
  while Studio's `studio/vehicle-composer-ui.mjs:3`, `studio/vehicle-live.mjs:2`, `index.html`,
  `tests/vehicle-composer.test.mjs`, `tests/vehicle-lifecycle.test.mjs` and `architecture/boundaries.json:170,172`
  consume its own, so removing either side breaks a gate in the repository that loses it.
  **One row is weaker than the other two and says so in the record:** `vehicle-lab.md` has no referrer anywhere
  in the ZARC tree (`git grep -n 'vehicle-lab\.md'` returns only the review-register row for the path itself)
  and none in Studio outside `sdk/`, so that group could be resolved by deleting one side; it was not, because
  the file is half of a documentation pair delivered minutes earlier by the campaign that owns the surface, and
  unpairing it is a content decision for that campaign or the owner rather than a CI-hygiene edit.
  Mutation-checked: dropping either the composer row or the document row turns the checker red naming exactly
  that path, so the rows are load-bearing rather than inert, and `tests.test_duplication_baseline_gate` plus
  `tests.test_duplication_review` are 16 tests OK. This accounts duplication that both repositories already
  declare; it approves none of it, records no reviewer or approval, and asserts no acceptance, conformance or
  release authorization.
- The bounded-IPC surface landed by PR #1849 was not wired into the gates that count it, leaving three
  discovery failures on `main` at `d819f118ed`. Repaired without relaxing any rule:
  `src/engineering/tooling/architecture/runtime_include_direction.py` classifies `<stdatomic.h>` as
  `c_standard` (ISO C11 7.3.2; the sibling C++ spelling `atomic` was already listed and the omission made a
  delivered contract header read as an undeclared `tree_local` reach), `tests/test_runtime_include_direction.py`
  gains the positive-control spelling so that classification is tested rather than assumed, and
  `src/runtime/core/tests/CMakeLists.txt` builds `test_ipc.c` explicitly because the ring reaches `core.c`
  for its wire codec and so cannot join the single-source `foreach(module …)` list. The census model
  `docs/architecture/runtime-include-layers.json` moves three pinned `contract_api` counts 98 → 99,
  62 → 63 and 109 → 110, one per new file, which is what its own `expect_classes_note` prescribes: "a change
  in one is a reviewable model diff, not a silent drift". Predicates: the same census evaluated against
  `333eaa6221`'s tree before the IPC files existed reports `violations 0, divergences 0, unmodelled 0` with
  exactly the old counts; `engineering.tooling.architecture.runtime_include_direction --check` exits 0 here;
  removing `stdatomic.h` from the spelling tuple reproduces the single violation at
  `src/runtime/core/include/zarc/ipc.h:5` and turns the classification test red, and deleting the `test_ipc`
  block reproduces `module tests not registered in any CMake project: ['test_ipc.c']`. 143 focused tests OK
  across `test_runtime_include_direction`, `test_b01_runtime_core_inventory`, `test_terminology_inventory`,
  `test_header_status_surface`, `test_automation_surface_pins` and `test_review_register_currency`.
  The Windows SDK leg that the same revision fails is repaired by the next entry.
- `src/runtime/core/CMakeLists.txt` now passes `/std:c11` to MSVC on the `zarc_native` target, so the
  delivered portable body actually compiles on the `windows-2025` packaging leg. The measured failure is
  `verify-distribution-packaging / Relocated portable SDK release candidate (windows-2025)` at
  `vcruntime_c11_stdatomic.h(12,1): error C1189: "C atomic support is not enabled"` while compiling
  `src/runtime/core/src/ipc.c` (run `52562739980`, job `162669483049`). Cause: every project under
  `src/runtime/core` declares `cmake_minimum_required(VERSION 3.20)`, which leaves policy CMP0128 OLD, and the
  MSVC `/std:c11` emission that `C_STANDARD 11` and `target_compile_features(… c_std_11)` drive arrived with
  that 3.21 policy — so the standard the file declares was never reaching `cl.exe`. GNU and Clang already
  received the flag under the OLD policy and are untouched: the added line is
  `target_compile_options(zarc_native PUBLIC $<$<C_COMPILER_ID:MSVC>:/std:c11>)`, gated by a compiler-id
  generator expression rather than a project-level `if(MSVC)` so the exported interface stays valid for every
  consumer configuration. It is `PUBLIC` because `include/zarc/ipc.h` includes `<stdatomic.h>` unconditionally,
  so a C-mode consumer of the delivered header needs the same standard. Two alternatives were rejected instead
  of taken quietly: raising `cmake_minimum_required` would be a consumer-facing contract change on a package
  whose installed version policy is documented as exact-pin, and excluding `ipc.c` from the portable body would
  narrow a delivered contract surface to make a gate pass. **Verification boundary:** this leg runs only from
  `main-verification.yml:49`; `verify-distribution-packaging.yml:32` is `on: [workflow_call,
  workflow_dispatch]` and `premerge-verification.yml:83-89` calls no packaging gate, so no pull-request check
  can show this green and no local build was attempted. Its outcome is the next consolidated run on `main`,
  reported when it concludes. `tests/test_release_version_consistency` and
  `test_version_authority_reconciliation`, the two suites that read this file, are 54 tests OK here. Nothing in
  this entry records a reviewer, an approval, or acceptance of the IPC design or of the Windows build claim.
- **Dated 2026-12-30: the entry above did not repair the Windows leg, and the missing half is a second
  switch.** Its claim was that `/std:c11` now reaches `cl.exe` "so the delivered portable body actually
  compiles on the `windows-2025` packaging leg". Measured against the leg itself, it does not:
  `verify-distribution-packaging / Relocated portable SDK release candidate (windows-2025)`, job
  `162909598183` of Consolidated main verification `52643124811` at head `6193a9aef472`, MSVC 14.52.37025,
  still fails at `vcruntime_c11_stdatomic.h(12,1): error C1189: #error: "C atomic support is not enabled"`
  `[zarc_native.vcxproj]` on `src/runtime/core/src/ipc.c`. The CMP0128 reasoning above stands and
  `81bf41bc2` did add the line; the diagnosis simply stopped at the first flag the header asked for. The
  refusal is two independent gates read from the toolset copy of that header on the review host
  (`VC/Tools/MSVC/14.51.36231/include/vcruntime_c11_stdatomic.h`): line 12 `#error "C atomic support is not
  enabled"` under `#ifdef __STDC_NO_ATOMICS__`, then line 16 `#error "C atomics require C11 or later"` under
  `#if __STDC_VERSION__ < 201112L`. `/std:c11` answers the second only, and the atomics gate is evaluated
  first, which is why the message is identical on both sides of the earlier fix — measured as a pair rather
  than inferred: run `52562739980` (head `a5f105dea0`, where
  `git show a5f105dea0:src/runtime/core/CMakeLists.txt | grep -c C_COMPILER_ID:MSVC` returns `0`) and run
  `52643124811` (head `6193a9aef472`, same command returns `1`) both die at line 12. The repair is the
  companion switch, added as a second `target_compile_options(zarc_native PUBLIC
  $<$<C_COMPILER_ID:MSVC>:/experimental:c11atomics>)` carrying the same compiler-id generator expression, so it
  exports through `ZarcNativeTargets` to the SDK and package consumers, which all link `Zarc::native`
  (`src/runtime/core/sdk/consumer/CMakeLists.txt:8,82`, `src/runtime/core/tests/package-consumer/CMakeLists.txt:14`).
  Nothing was relaxed: no flag was removed, no leg was skipped, and the source was not touched — the ubuntu
  sibling of the failing job was completed/success, which is what locates the defect in the MSVC command
  line rather than in `ipc.c`. **Verification boundary:** unchanged from the entry this corrects. The leg
  runs only from `main-verification.yml:49`, no pull-request check can show it, and no local build was
  attempted, so the verdict for this change is the next consolidated run on `main`, reported when it
  concludes and not before. This entry corrects a published outcome claim; it records no reviewer and no
  approval, and the earlier entry's "Verification boundary" sentence — that its outcome was never observed —
  remains true of that entry.

- **Three pinned ledgers had gone stale against the tree, and each was repaired by the rule its own
  tool states, dated 2026-12-30.** All three gates were red on `main` at `e4e6099c3` — measured in a
  detached worktree at that commit, where `test_raise_message_census`, `test_identity_grammar_census`
  and `test_runtime_include_direction` fail with the same assertions as here, so this is tree currency
  and not a regression introduced by the work around it.
  **Raise-message census:** recorded ceiling 273 against a measured reachable population of 274. The
  274th site was enumerated, not guessed: the census was listed site by site with the module's own
  `reachable_modules()` and `unactionable()` at `635af2681` (273) and at this branch (274), and the
  single new row was `src/engineering/pipeline/generate_implementation_register.py:91`, the bare
  message `unterminated CMake block` that arrived with `c93f3af18` ("wip(#1857): make compiled C
  suites nameable as RTM unit selectors"). The ceiling was not moved. The message now names the line
  the block opens at and the closer the reader has to add, which is the shape the module's own rule
  treats as actionable (a colon, a quoted value, a remediation cue), and the population is 273 again —
  equal to the number that was already recorded.
  **Identity-grammar census:** 27 distinct grammars over 74 sites against a record of 26 over 73, and
  20 unreviewed against 19. The newcomer is `[A-Za-z0-9_][A-Za-z0-9_.+-]*` at
  `src/engineering/pipeline/generate_implementation_register.py:282` (`validated_ctest_selectors`),
  from the same `c93f3af18`. It is entered in the register labelled `unreviewed` — the vocabulary's
  honest label, "no record found; the divergence is a decision someone still has to make" — with its
  origin commit, its site and the fact that it is the second unbounded grammar in the census, in the
  style of the entry that already records `[A-Za-z0-9._/-]+`. No equality was loosened: the three
  pinned counts still assert exact equality, and the test that refuses an unattributed grammar passes
  because the grammar is now attributed rather than ignored.
  **Runtime `#include` direction:** three pinned per-layer counts had drifted — `contract-api`
  `contract_api` 99 → 100, `host-applications` 10 → 11, `host-test-harness` 110 → 111 — measured by
  `python -m engineering.tooling.architecture.runtime_include_direction`, which printed `FAIL (308
  sources, 520 includes)` with exactly those three `MODEL {"state": "class count drift", ...}` rows and
  prints `PASS` now. The cause is the native log wire header arriving: `include/zarc/native_log_wire.h`
  in `6546b6760`, included by `src/runtime/core/applications/p01-network/src/main.c:15` in `f0913b875`
  and by `src/runtime/core/tests/test_core.c:3` in `b7a5d0e49`. The model file's own
  `expect_classes_note` defines the correct action — "a change in one is a reviewable model diff, not a
  silent drift" — and the diff is only the three counts: no layer's roots, forbidden classes,
  forbidden reasons or exceptions changed, and none of the three new includes is a forbidden class in
  its layer, which the same `--check` run would have reported as a `VIOLATION`.
  **Verification boundary:** these are the repository's own instruments, run at this revision; the
  verdict for the legs that host them is the next consolidated run on `main`. The remaining two
  currency rows in that family — the skip budget and the assessment-pin drift ledger — are recorded in
  their own entries rather than folded into this one. No reviewer, approval or acceptance is
  recorded by this entry.

- **The skip budget was re-recorded as a ledger act at this tree, with five guards enumerated, dated
  2026-12-30.** `src/engineering/tooling/quality/skip-budget.json` held `SKIP_CONDITION: 120` and
  `SKIP_CALL: 81` while the suite declared 125 and 80, so `tests/test_skip_budget.py` failed two
  assertions here: the exact-equality one (`AssertionError: {... 'SKIP_CALL': 81, 'SKIP_CONDITION': 120
  ...} != {... 'SKIP_CALL': 80, 'SKIP_CONDITION': 125 ...}`) and the bounds one (`declared SKIP_CONDITION:
  125 declared exceeds the budgeted ceiling 120`). The file's `policy` is the constraint -- "a ceiling may
  fall and may not rise; adding a skip means recording why it is unavoidable here, never editing this file
  to match a new skip" -- so the record was written first and the numbers re-published from
  `python -m engineering quality skip-budget --bootstrap` rather than typed, in the shape the nine existing
  `recorded_additions` entries already use. Which five sites, enumerated by diffing the per-file census
  over the 63 test files that moved since the recorded revision `8d5adbc821`, and they are four up plus one
  down, not five up: `tests/test_md_d1_runtime_hardening.py` 12 -> 14 (`OrphanModuleRegressionPairTests`
  `:757`, `:764`, added by `3c94fbb71` to make the Python gate the executor of two orphan C suites),
  `tests/simulation/test_oaif6_can_binding_virtual.py` absent -> 2 (`LiveVcanExchangeTests` `:465`, `:484`,
  added by `adb92222b`), `tests/simulation/test_diagnostic_events.py` 0 -> 1 (`:190`,
  `skipIf(sys.platform == "win32", "POSIX symlink required")`, added by `5e30a79b1`), and
  `tests/test_b06_os_profile_validation.py` 1 -> 0 `SKIP_CALL`, booked as its own retirement because
  `9ae44a4c5` replaced the runtime skip with a committed-fixture validation. `files_with_skips` 117 -> 118
  and `declared_total` 204 -> 208 follow from the same diff; `measurement` moves exactly two groups, `CC`
  12 -> 14 and `sys.platform == 'win32' 14 -> 15`, and the other ten are unchanged. **Read before
  admitted, not after:** on this host `OrphanModuleRegressionPairTests` runs 4 tests, OK, skipped=0, so
  those guards do not fire and the tests execute, while `LiveVcanExchangeTests` runs 2 tests, OK
  (skipped=2) with the reason naming the failed probes -- and those two are the cases this same fold
  provisions an interface for on Linux runners, so the entry books declared skips that the next
  consolidated run should turn into executions. `measurement_revision` and `measured_at` are
  `0de2062445a1c2d322fd66c5ea6f009c9e49bb43`, the tree the census was taken over, which is what the
  revision-archiving assertion checks rather than the working copy. **This is the one place in the fold
  where a recorded ceiling rose**, and it rose by the mechanism the file itself prescribes, with every
  site named and no skip, guard or assertion added, widened or removed to buy green: `test_skip_budget`
  runs 11 tests, OK here, and `--check` answers PASS with `findings: []`. No product-state skip was
  admitted; all five are toolchain or kernel capability, the two families the policy names. No reviewer,
  approval or acceptance is recorded by this entry.
- **Both skip-budget acts are in this history, dated 2026-12-30 (reconciliation).** The campaign that
  landed the same fixes on `main` as PR #1882 recorded `SKIP_CONDITION 120 -> 124` against the `main` base,
  and this branch recorded `120 -> 125` against `pre-main`, because `pre-main` also carries `5e30a79b1`,
  whose `skipIf(sys.platform == "win32", "POSIX symlink required")` at
  `tests/simulation/test_diagnostic_events.py:190` is the fifth site. Absorbing `main` keeps both
  `recorded_additions` entries -- neither act is rewritten or rationalised away -- and the committed
  `declared` block is re-derived from `python -m engineering quality skip-budget --bootstrap` over the
  merged tree, so the census is what the gate asserts rather than either citation. The numbers the two
  entries publish differ by exactly one site and one file, and that difference is the whole of their
  disagreement.
- **The skip budget was re-recorded as a ledger act, with the four new guards enumerated, dated
  2026-12-30.** `src/engineering/tooling/quality/skip-budget.json` held `SKIP_CONDITION: 120` while the
  suite declared 124, so both `test_skip_budget` assertions failed: the ceiling-equals-census one and
  the whole-suite bounds one. The file's `policy` says a ceiling "may fall and may not rise; adding a
  skip means recording why it is unavoidable here, never editing this file to match a new skip", so the
  recording came first and the number last, in `recorded_additions.SKIP_CONDITION_124`, in the form the
  nine existing entries already use (`SKIP_CONDITION_111/113/117/120` each raised it the same way).
  Which four sites, enumerated rather than estimated: `skip_budget.declared_census(tests)` was run at
  `6175f48ad` — the commit that recorded 120 — and at this revision, and `per_file` was diffed. Two
  files moved: `tests/test_md_d1_runtime_hardening.py` 12 → 14, the two `OrphanModuleRegressionPairTests`
  cases at `:757` and `:764` that compile and run the broker-quota and model-deploy C suites through
  `shutil.which('cc')` (added by `3c94fbb71`), and `tests/simulation/test_oaif6_can_binding_virtual.py`,
  which did not exist at the recorded revision and arrives with two `EXCHANGE_CAPABLE` guards at `:465`
  and `:484` in `LiveVcanExchangeTests` (added by `adb92222b`). That second file is also the whole of
  `files_with_skips` 117 → 118. `measurement.CC` moves 12 → 14 with them and the other eleven guard
  groups are unchanged; `SKIP_CALL` 82 → 81 in the same window was already retired by
  `SKIP_CALL_82_RETIREMENT_2026-12-29`.
  **The guards were checked for what they hide before being admitted, not after.** On this host
  `OrphanModuleRegressionPairTests` runs 4 tests, OK, skipped=0 — a host compiler exists here, so those
  two guards do not fire and the tests execute. `LiveVcanExchangeTests` runs 2 tests, OK (skipped=2),
  and its own reason string states the three probes that failed. Those two are precisely the cases the
  same day's workflow change makes executable on Linux, because the leg now provisions `vcan-zarc`, so
  this entry records declared skips that the next consolidated run should convert into executions rather
  than keep as coverage. `declared_total` is 208, `measurement_revision` and `measured_at` are
  `21d79fad36e776b738919d6263116887d5b2ee3c`, and `test_skip_budget` passes 11 tests here — including the
  assertion that re-derives the ceilings by archiving `tests/` at the revision the record itself names,
  which is what makes the citation auditable instead of merely plausible. No product-state skip was
  admitted: both classes are tool availability and kernel capability, the two families the policy names
  as dominant. No reviewer, approval or acceptance is recorded by this entry.

- **The assessment-pin drift ledger was re-generated from the tree, dated 2026-12-30.**
  `python -m engineering pipeline verify-assessment-pins` reported four `FINDING`s against
  `docs/design/engineering-services/implementation-assessment-pin-drift.json` — ledger `drifted_pins`
  recorded 2,441 against 2,486 observed, the state split recorded `{CONTENT_CHANGED_AT_HEAD: 1584,
  PATH_ABSENT_AT_HEAD: 857}` against `{1629, 857}`, 44 records with differing per-record counts, and
  `drift_manifest_sha256` `7451454400b2…` against `7f611f271389…`. `--refresh-ledger` rewrote that one
  file (47 insertions, 47 deletions, no other path touched) and the same command then reports **PASS**,
  with the load-bearing half of the result unchanged throughout: **3,961 pins reproduce against the bases
  they declare, `identity_failures: 0`** — the drift is that the assessed content has moved away from
  `HEAD`, not that any evidence points at a revision that does not contain it. 2,486 drifted pins over
  423 of 428 records are enumerated as current content that has not been reviewed; no pin was refreshed
  to the current tree and no behaviour was re-tested by this act, which is what the tool's own closing
  sentence says and what this entry preserves. The ledger names `90611aa85e53127325e1fef3da13916f2f2f3013`
  as its `source_commit`, and `tests/test_assessment_pin_verification.py` runs 13 tests, OK, against it.
  `acceptance` stays `NOT RUN` in the emitted report: re-generating a drift ledger records how far the
  reviewed evidence has moved, and is not an assessment of the content it now describes.

- **One colon was the whole of a red cross-repo leg, dated 2026-12-30.**
  `verify-studio-paired-native / studio-native` was red at `e4e6099c3` — job 162934881543 of
  Consolidated main verification 52650660849 — with `ModuleNotFoundError: No module named 'engineering'`
  raised while importing `tests/test_studio_operation_matrix.py:40`, then `Ran 1 test in 0.000s` and
  `FAILED (errors=1)`. The step joined its `PYTHONPATH` with `;`, the Windows separator, so on the ubuntu
  runner Python took `…/zarc/src;…/zarc` as one non-existent directory and none of the eight Edition 6
  cross-repo assertions ever executed. The leg arrived that way in `c1a17f1bf` ("ci(zarc): give the
  Edition 6 tiers a leg that can actually earn them", merged as #1878), so the defect came from the change
  that was meant to make those tiers earnable, and it was invisible from this host because a semicolon is
  what a Windows path list looks like. The repair is `:`, the form this repository already uses at
  `verify-studio-journeys.yml:86` and `verify-local-engineering.yml:58`;
  `grep -rn 'PYTHONPATH="[^"]*;' .github/workflows/` returns one match at the parent revision and none
  here. No assertion, guard, skip threshold or refusal was touched — the step still fails outright when
  the suite skips, which is its whole purpose — and the 97 workflow-shape tests
  (`test_reusable_caller_shape`, `test_workflow_actions`, `test_workflow_triggers`,
  `test_workflow_history_depth`, `test_workflow_test_refs`, `test_workflow_discovery_root`,
  `test_action_pin_consistency`) pass at this revision. **Verification boundary:** this leg runs only in
  the consolidated run, so the verdict for the eight cross-repo tests is that run, reported when it
  concludes and not before. This entry records no reviewer and no approval.

- **A workflow edit has a fourth pin site, and this lane found it late, dated 2026-12-30.**
  `docs/governance/automation-surface-pin-register.json` pins one SHA-256 per workflow on the reached
  automation surface, derived transitively from `consolidated_call_jobs` of `main-verification.yml`, so a
  step added to a reached workflow moves a recorded digest and the gate refuses the difference
  (`IDENTITY_MISMATCH`, not a warning). Four of the nine commits in this campaign edited reached
  workflows and all four are named by `--check` at their own digests:
  `native-review.yml` `1c86ac3f…` → `2235071c…`, `verify-studio-integration.yml` `8b0b7e24…` →
  `7d5a6f46…`, `verify-vehicle-demonstrator.yml` `d70ca24e…` → `54802cc2…` (the CAN FD provisioning and
  teardown steps), and `verify-studio-paired-native.yml` `8b6be686…` → `4738023d…` (the one-colon
  `PYTHONPATH` repair). `automation-surface-pins --write` re-publishes the four from committed bytes and
  reports `register_changed: true` with the surface itself unmoved: **50 pinned workflows, 47 direct
  calls of `main-verification.yml`, 3 nested** — before and after, which is the distinction between
  recording new bytes and quietly redrawing the surface. `tests/test_automation_surface_pins.py` is 17
  tests OK and `--check` exits 0 against this tree.
  **What this entry is also recording is the miss.** The commit bodies in this campaign cited "the 97
  workflow-shape tests pass", and that citation was true but incomplete as a safety claim: the
  workflow-shape family is seven modules and does not include the surface-pin register, so a branch that
  edited four reached workflows passed everything it named and was red on the gate that actually covers
  workflow bytes. The gate set that was then run for this tree is the 40 currency, pin, register, ledger,
  census, duplication, dispatch, budget and manifest modules together — **670 tests, and after this
  re-pin `OK`, with these two failures as the only red rows in it** — plus the register and pin-drift
  cascade this commit precedes, in the order the ordering law states: content, workflow re-pin,
  pin-drift ledger, review register last. The register's own standing sentence is carried rather than
  argued away: *a digest proves content integrity only; this surface is pinned, not reviewed.* No
  workflow was reviewed for this register, nothing was re-tested, and no acceptance or readiness is
  claimed.

## [7.0.0] - 2027-01-01

Coordinated 7.0.0 ecosystem baseline. Owner directive of 2027-01-01 establishes 7.0.0 as
the first production release identity for the estate, with OAIF 7.0.0 as the sole normative
interface authority. This commit moves the product-version authority and the authored
restatements that derive from it; it publishes nothing and creates no tag or Release.
Requirements revision 3.0.0 and every `oaif/*` format identifier are separate namespaces and
are deliberately not swept (tests/test_release_version_consistency.py
test_requirements_baseline_is_not_swept_into_the_product_version).

## [6.0.1] - 2026-12-31

The owner directive of 2026-12-31 (Genesis decision H1) is to publish `v6.0.1` GitHub Releases for
ZARC and ZARC-Studio at the post-Genesis green tips. `pyproject.toml` is the single authority and was
moved from `6.0.0` to `6.0.1`; the README `Software` badge, the SECURITY.md supported-versions row,
the two restatements in `docs/design/local-engineering/DD-008-development-environment.md` and this
heading are the human sites `tests/test_release_version_consistency.py` requires to agree with it.
Measured with `PYTHONPATH=src python -m unittest tests.test_release_version_consistency
tests.test_version_authority tests.test_version_authority_reconciliation`.

**This section declares a version; it does not publish one.** At the time of writing no `v6.0.1` tag
and no `v6.0.1` Release exists: `git ls-remote --tags origin 'refs/tags/v*'` returns `v1.0.0` and
`v6.0.0` only, and `git tag -v v6.0.0` still reports no signature. The ordered acts recorded in the
Genesis release manifest are version-authority bump → green consolidated verdict at that tip → tag
plus Release bound to it, so this commit is the first of three and no release claim is made here.
`docs/governance/release-identity-2026-12-25.json` carries the resulting disagreement as a live
`declared_version_ahead_of_tag_namespace` exception instead of letting the reconciliation pass quietly:
the `PRD-059` row retired on 2026-12-29 is re-opened against `6.0.1`, and its 2026-12-29 retirement
text is preserved verbatim under `deviations_reopened_2026-12-31` rather than deleted. `v6.0.0` and
`v1.0.0` are not re-pointed by anything in this commit.

**Published, 2026-12-31T04:41Z — the second and third acts of the same ordered chain.** The green
consolidated verdict at the exact promoted tip arrived as consolidated run
[52892952883](https://github.com/zarc-labs/ZARC/actions/runs/52892952883) (event `push`, attempt 2:
96 jobs success, 1 designed skip, 0 failed), after attempt 1's sole red — `native-review / Zephyr
native simulator runtime fixtures`, an `apt-get` killed twice at `.github/scripts/apt-run.sh`'s
per-attempt 240 s ceiling by an `azure.archive.ubuntu.com` mirror stall — was attributed as
runner-local and the run re-dispatched at the same SHA with `rerun --failed`, the ceiling untouched
because `tests/test_dependency_shared_provisioning.py` pins it. The annotated tag `v6.0.1` (tag
object `5fba3ac02ccb8c100f9aa852929db90937339123`) then peeled to that commit
`cff09ef6ea69cde7400375b598a6e9520d37e0fa`, and GitHub Release id `504915331`
([releases/tag/v6.0.1](https://github.com/zarc-labs/ZARC/releases/tag/v6.0.1),
`published_at 2026-12-31T04:41:18Z`, `draft=false`, `prerelease=false`) carries eight
CI-produced assets from that run's artifacts — the two distribution archives
(`zarc_engineering-6.0.1-py3-none-any.whl`, `zarc_engineering-6.0.1.tar.gz`), the
`certified-distribution` and `dependency-sbom` artifacts, two portable-SDK artifacts,
`RELEASE-SHA256SUMS.txt` and `BUILD_SHA` (which names the tagged commit). The distribution's own
`SHA256SUMS` verified against the assembled bytes (`sha256sum -c`, exit 0, 6/6 OK). The distribution
remains **unsigned** by the artifact's own `provenance/signature-status.json`
(`"signed": false, "covered_files": 6`, reason: the job-local signing key is discarded and the
repository provisions no signing secret) — no acceptance, review, signature or conformance claim is
made by the release, Section 30 states are untouched, and no earlier tag was moved. With the tag
published, the `PRD-059-version-tag-gap` exception above is retired into
`deviations_retired_2026-12-31` in the same record rather than left open against a state that no
longer exists; the paragraph above is kept verbatim as the record of the state it measured.

**What did not move.** The `6.0.0` on the OAIF interface axis is a different namespace: the vendored
`docs/upstream/oaif-6.0.0/` corpus, the digest-pinned `src/engineering/integration/oaif/contract/`
bytes and its `VERSION`, and every `oaif/6.0.0` format string are untouched, as is the `3.0.0`
requirements baseline, its README badge and `docs/architecture/baseline.json`.
`docs/guides/installation.md` keeps its measured `6.0.0` artifact names, sizes and entry counts, with a
dated note saying they are the previous declaration's build; no artifact has been built or digested
against `6.0.1` in this act.

**Gate change in this commit.** `AuthoredProseVersionTests.claims()` exempted three tails (`-py`,
`.whl`, `_`) from the prose sweep, so three distribution filenames in `docs/guides/installation.md`
(`zarc_engineering-6.0.0.tar.gz`, `zarc_engineering-6.0.0.dist-info/`) were classified as restatements
of the authority, which contradicts the rule the same function states in its own comment. The
exemption is now the rule as a suffix pattern (`-pyN`, `.whl`, `.tar.gz`, `.tgz`, `.dist-info`,
`.zip`). This narrows a false positive and does not widen what the sweep can miss: a bare
`zarc_engineering-6.0.0` in prose is still a claim, and three shipped-name forms plus that prose case
are now asserted in `test_stale_prose_is_detected_not_tolerated`. No assertion was removed and the
dated-record exemption is unchanged.

## [6.0.0] - 2026-12-29

The owner directive of 2026-12-27 names this release: "put a final 6.0.0 version of zarc and
zarc-studio repo main branches ... and finall put a tag 6.0.0". `pyproject.toml` is the single
authority and was moved from `4.0.0` to `6.0.0`; README badge, SECURITY.md supported-versions row
and this heading are the human restatements that `tests/test_release_version_consistency.py`
requires to agree with it. Measured with
`PYTHONPATH=src python -m unittest tests.test_version_authority tests.test_release_version_consistency`.

The number skips `5.x`. That is the repository's own history, not an omission here: `git ls-remote
--tags origin 'refs/tags/v*'` returns exactly `v1.0.0`, the tag namespace never carried 2.x or 3.x,
and `4.0.0` was a packaging-metadata declaration only (see `docs/governance/release-identity-2026-12-25.json`,
deviation `PRD-059-version-tag-gap`). A release identity that invents a continuous 1-2-3-4-5-5-6
line would be a fabricated audit trail, so the gap is stated instead.

**Dated correction, 2026-12-29 (after the tag was cut).** The paragraph above was written before
`v6.0.0` existed and is no longer a live reading: `git ls-remote --tags origin 'refs/tags/v*'` now
returns `v1.0.0` **and** `v6.0.0`. The annotated tag object is `d165d12efc136c7d10ab4215bbea48a1639d3cbd`,
peeling to `53480e6b13`, the `main` commit whose `Consolidated main verification` run `52446263422`
completed with conclusion `success` across 97 jobs (96 successful, 1 skipped and named in the tag
message, none failed). Deviation `PRD-059-version-tag-gap` is therefore retired in
`docs/governance/release-identity-2026-12-25.json` as of this date, with its resolution recorded in
`deviations_retired_2026-12-29` rather than deleted. The historical `v1.0.0`-only census is kept
above as the reading it was when taken. The skip is disclosed because an unexecuted leg is not a
pass: `verify-distribution-packaging / Build the local lab image and smoke-run its entrypoint` did
not run at this revision. The tag is signed by nobody: `git verify-tag v6.0.0` reports no signature,
and no GitHub Release object exists for 6.0.0 — the paragraph below about unexecuted states is
unchanged by the tag and stays true.

**Second dated correction, 2026-12-29 (main moved past the tag).** The sentence above leaves
`53480e6b13` looking like the tip of `main`, and it is not: re-measured with
`git rev-list --count 53480e6b13dac13c82e71ec25f568f5e9b4860e9..origin/main` the tip is
`f99f07a4731095f6232aaef8f7070d8320c2f6a5`, **15 commits later across 12 differing files**, and the tag
remains an ancestor of it. The substance of that delta is one dependency movement — `pyzmq` 27.1.0 to
27.3.0 in `.github/dependencies/zeromq-verification-requirements.txt`, with the matching guard line in
`src/engineering/simulation/service_ipc.py` — plus the restored `verify-native-binding` job bound, the
estate-retirement census and the register re-publications first written on the closeout branch, carried
onto `main` by the concurrent integration merges. The consequence is stated rather than glossed: a
distribution built from the tag resolves `pyzmq 27.1.0` and one built from `main` resolves `27.3.0`, so
an artifact has to name the revision it came from and not only the product version. The tag is
deliberately not moved — the message of `d165d12efc` is immutable, and a correction is a new tag naming
a new commit, which has not been created: `git ls-remote --tags origin 'refs/tags/v*'` still answers
exactly four refs. `main-verification.yml` run_number 226 at `53480e6b13` is `completed/success`, which
is the reading the tag rests on; run_number 227 and 228 at the later tips were still in flight when
measured, so they are reported as dispatched and nothing in this file calls them passing. The
closeout pull request whose content this paragraph describes was closed unmerged after
`git rev-parse <rev>^{tree}` returned the identical tree for `main`, `pre-main` and its head.

What this release carries is the Edition 6 realization work of the 2026-12-28 and 2026-12-29 waves:
the OAIF Edition 6 candidate contract surface vendored under
`src/engineering/integration/oaif/contract/edition6/`, the interoperability families added on
2026-12-28, the workflow-declaration and configuration-control closure of the 2026-12-29 lanes, and
the source-quality repairs measured on the branch.

What it does **not** claim, because none of it was executed: no requirements baseline is signed
(`approval.json` remains `PENDING` with a null signer), no independent review is recorded and the
independent approver count remains zero, product acceptance is `NOT RUN`, conformance remains `C0`,
and the OAIF Edition 6 bundle this release consumes still states `publication: blocked` in the
vendored bytes. Tagging `v6.0.0` changes none of those states.

## [4.0.0] - 2026-12-23

Owner-directed product version declaration for `zarc-engineering`, aligned with the
same identity declared in ZARC-Studio and OAIF on the same date.

### Changed

- `pyproject.toml` declares the product version `4.0.0`. The README badge, the
  SECURITY.md supported-versions row and the environment design note follow that
  single authority.

### Not claimed by 4.0.0

- No tag, GitHub Release, wheel, sdist, SBOM or checksum set is asserted. The only
  published release remains `v1.0.0` of 2026-12-18, titled an unsigned engineering
  candidate; it is not a code review, an independent assessment or a product
  acceptance, and no reviewer, review date or approval disposition is recorded.
- Product acceptance remains `NOT RUN` and conformance remains C0. Formal
  requirements signature remains `NOT RECORDED`.
- The product version is a separate namespace from the requirements revision and the
  native SRS edition, both `3.0.0`; the `3.0.0-draft.1` requirements baseline is
  unchanged by this declaration. `2.0.0` and `3.0.0` were carried by the packaging
  metadata without their own published releases.

## [1.0.0] - 2026-12-18

First product release of `zarc-engineering`. The version number is declared once,
in the `[project]` table of `pyproject.toml`; every other appearance of the
product version in this repository derives from that line or is validated
against it by `tests/test_release_version_consistency.py`. The historical
`0.1.0` development baseline below is retained verbatim as the record it is.

### What 1.0.0 is

- The frozen engineering baseline captured at this revision: the controlled
  3.0.0 requirements revision, the draft architecture package, the H0 synthetic
  host prototype and engineering services, the portable native runtime, and the
  candidate Renode, QEMU and SIL Kit verification fixtures.
- A versioned packaging identity for the engineering tooling in
  `src/engineering/`, installable metadata and a `zarc` console entry point,
  with the public surface boundary gated by `tests/test_distribution_packaging.py`.
- The revision that repository-consistency gates run green against on the
  default branch, with results published by the CI workflows in
  `.github/workflows/`.
- One operator-dispatched advisory quality caller,
  `.github/workflows/shared-free-quality-review.yml`, delegating to
  `zarc-labs/.github/.github/workflows/shared-free-quality-review.yml@c274b6b43efcc26043f8bc4026ad30e547c53c19`.
  It declares no automatic trigger, is named in no `uses:` anywhere in this repository, asks for
  `permissions: contents: read`, and the job it delegates to counts findings without failing them,
  so it can neither pass nor fail the consolidated verdict. That inertness is asserted rather than
  narrated: `tests/test_workflow_actions.py` pins the file into the isolated set, requires both
  `ZARC-DISPATCH-ONLY:` and `ZARC-DISPATCH-EXECUTES:` declaration markers, and runs
  `test_the_advisory_delegation_stays_inert_and_pinned`; `tests/test_action_pin_consistency.py`
  classifies a reusable-workflow call apart from an action and constrains it to one full
  revision of one organisation repository; `MANUAL_ONLY_WORKFLOWS` in
  `src/engineering/tooling/verification/aggregate_verification.py` exempts it from verdict
  reachability and `tests/test_aggregate_verification.py` asserts the exemption carries no
  offline gate. Adoption, the five inventories it initially broke, and the measured basis are
  recorded in §10 of
  [docs/governance/ci-workflow-duplication-audit-2026-12-18.md](docs/governance/ci-workflow-duplication-audit-2026-12-18.md).
  The delegation is first-party trust, not independent assessment: the organisation profile
  repository is maintained under the same identity as this one.
- One cross-repository Studio pin check, `.github/scripts/verify-studio-pin.sh`, shared by the
  four workflows that bind work to `ZARC-Studio` and read from
  `.github/zarc-studio-pin.json`. The script removes any checkout graft before measuring, so the
  reachability rule and the drift count describe the revision relation rather than the shallow
  window; `tests/test_studio_pin_shared_gate.py` asserts the four callers, the absence of
  inline re-implementations, the explicit per-caller severity, and that the deepening happens
  before both measurements.
- The lab-image evidence step hands its container recipe on stdin through a quoted heredoc. It
  previously passed it as a single-quoted `bash -c` argument, and an apostrophe in a comment
  inside that argument closed it early: the container received the first lines and the
  `dpkg-query` redirect ran on the runner host, where `/lab/out` does not exist, which failed
  `verify-distribution-packaging / Build the local lab image and smoke-run its entrypoint` in run
  50394356475 and again in run 50394881456. The step now also refuses the build when
  `host-packages.tsv` is absent or thin, so the inventory it exists to produce cannot silently go
  missing. `tests/test_distribution_packaging.ContainerEvidenceStepTests` asserts the heredoc
  form, that no workflow hands a container an inline quoted script, and the new assertion.

- One `west update` recipe, `.github/scripts/west-update.sh`, used by all twelve workflow call
  sites and both lab-image build steps that previously ran a bare `west update`. The wrapper adds
  a capped retry (three passes, resumable per project) and always prints the last failure, because
  a ninety-job fan-out was measured failing four jobs in run 50394881456 and two more in run
  50390581454 on differing upstream projects (`cmsis_6`, `percepio`, `edtt`, `cmsis-dsp`, `acpica`,
  `hal_ethos_u`) whose repositories answer `git ls-remote` from the maintainer machine within a
  second. Nothing downstream was loosened: every caller keeps its `verify-dependency-source.sh`,
  `git diff --quiet HEAD --`, `west forall -c 'git diff --quiet HEAD --'` and
  `west manifest --freeze` assertions. `tests/test_dependency_shared_provisioning.py` and
  `tests/test_gate_restoration.py` fail if a bare `west update` returns to CI.

- One external fetch recipe, `.github/scripts/git-fetch.sh`, used by every remaining CI fetch of a
  repository outside this one: the pinned COVESA VSS catalog clone and its two tag lookups, the
  pinned Buildroot and Renode source clones, the pinned Studio and OAIF trees read by the inventory
  job, and the Studio pin check's own `git fetch`. The same class that #1512 absorbed for
  `west update` took `verify-simulator-readiness / vss` in run 50399050395: `SSL connection
  timeout` on a `git ls-remote` of the VSS repository, exit 128, five minutes into a ten-minute
  job, while the `curl` calls in that same step carried `--retry 3` and its `git` calls carried
  nothing. The wrapper retries only the transport, caps the attempts, and puts a per-attempt
  `timeout` ceiling around each one so a stalled socket cannot silently consume the job budget;
  `git ls-remote --exit-code` returning 2 is passed straight through because an absent ref is a
  result about the upstream, not a network fault. The unshallow fetch in `verify-studio-pin.sh`
  stays bare on purpose - a refusal to deepen a grafted tree is an answer that script already
  reports as a lower-bound warning, and re-asking cannot make it deepen-able. Nothing downstream was
  loosened: every call site keeps its `verify-dependency-source.sh`, pinned `rev-parse HEAD` and
  ref-count assertions, and `tests/test_dependency_shared_provisioning.py` fails if an unguarded
  fetch returns anywhere in `.github/workflows`, `.github/scripts` or the container build.

### What 1.0.0 does not claim

- **Product acceptance is NOT RUN** and conformance remains **C0**. Reaching a
  version number is not an acceptance decision.
- **No independent review.** The recorded maintainer decisions are internal;
  no external or independent assessment of this release is asserted, and
  semantic review remains `NOT REVIEWED` where the registers say so.
- **No conformity or certification claim.** Nothing here asserts ASPICE, ISO 26262,
  ISO/SAE 21434, SOTIF or any other conformity, certification, or industry
  recognition.
- **Hardware is not qualified.** Target ECU, board, host and production
  hardware qualification remains open; the runtime evidence in this tree is
  synthetic, fixture, simulated or host-reference only, and a skipped test is
  not a passed test.
- **This entry publishes nothing by itself.** It declares the version. The `v1.0.0` tag,
  the GitHub Release and the CI-built artifacts are a separate, separately authorised act.
  At the revision this line is written at, no `1.0.0` tag or GitHub Release exists yet; the
  act that creates them is recorded with its measured identities — tag object, peeled
  commit, release url, per-asset SHA-256 digests and verification run ids — in the dated
  addendum to `docs/governance/release-1.0.0-baseline-2026-12-18.md`. Standalone wheel
  installation stays unsupported because the tools read controlled schemas and fixtures
  from a full checkout.

## [0.1.0] - 2026-12-17

Development baseline for the software package version 0.1.0 declared in
`pyproject.toml`. These development merges are not a software release or
acceptance record. Complete CI, independent review and formal quality
assessment remain outstanding.

### Added

- Added source quality gates, bounded parallel screening, and regression tests.
- Retained the independently testable architecture relationship checker and added regression coverage for it.
- Added external-facing documentation and repository guidance.
- Added the work-package closure register: a checked status for each of the 323 recorded activities across the 18 work packages, with the repository evidence behind each status and every external blocker named with the authority that owns it.
- Added a runtime header surface status gate: every header under `src/runtime/core/include/zarc/` records `consumed`, `candidate` or `retired` in a machine-readable `ZARC-SURFACE:` marker cross-checked against the tree; a header with no consumers and no marker fails. The six unconsumed safety-adjacent Zephyr supervision headers from audit finding ARCH-REV-000003 are designated candidate against their existing requirement links; none is installed SDK surface and no target behaviour is claimed.
- Added the connected four-ECU campaign (CAN FD segments, Ethernet peer signals, ADC/PWM thermal replay) to the container virtual hardware lab.
- Added a closed provenance `origin` field (tag 8) to the WP33 typed observation record in every binding: the host codec, the generated Protobuf/JSON Schema/C header artifacts and the handwritten native peer. `runtime`, `simulated`, `fixture` and `demo` are the only admissible tokens; a record without one is refused by name instead of defaulted, and the receiver view reports the retained token so a synthetic value cannot be presented as a live capture. The delivered runtime codec in `src/runtime/core/include/zarc/native_observation.h` still has no provenance field and is recorded as an open item, not as fixed.
- Added a live 3D view of the running virtual vehicle: a read-only loopback page that renders the newest campaign grant, with wheels, window glass, lamps, battery charge and network links reacting to the modeled state, beside a raw signal table and an event log.
- Published the provider-bridge protocol advertisement as a versioned file at `interfaces/schemas/studio-bridge/provider-protocol.json`, so ZARC-Studio negotiates a provider protocol version that ZARC states instead of one either side stamps locally. The coverage manifest records the file, its digests and a new defect IFC-DEF-006 for the fact that Studio still reads it by path from the checkout rather than from a byte-pinned vendored copy; no protocol compatibility, transport security or product acceptance is claimed.
- Added hash-pinned install posture closing security audit finding S-2: `.github/dependencies/platform-verification-requirements.txt` and `studio-mdf-verification-requirements.txt` carry full transitive wheel closures as SHA-256 pins for CPython 3.12 on Linux x86-64, the new `inference-verification-requirements.txt` hash-pins the `torch==2.10.0+cpu` closure, and every CI pip install of an estate lock file runs with `--require-hashes --only-binary=:all:`. Packages publishing several x86_64 glibc wheels enumerate all compatible wheel hashes on their pin line; each lock was re-verified with `pip download --require-hashes --only-binary=:all:` under runner-equivalent tag sets. No gate, workflow count or `continue-on-error` semantics changed.

### Changed

- Consolidated canonical serialization and shared simulation helpers.
- Moved the Renode regression tests to `tests/simulation/`, retaining existing coverage.
- Moved the website generator to `src/website/` and the verification pipeline to `src/engineering/pipeline/`, retaining compatibility entry points.
- Restated the `src/engineering/` package layering as measured: the audit-found claim of an enforced dependency direction was replaced by a generated import census with an exhaustive edge allowlist, the reciprocal package pairs recorded as acknowledged debt, and a CI gate that fails when the tree and the documentation disagree (ARCH-REV-000005). No import direction was reordered.
- Stated the optional dependency boundary in `tests/platform/test_signed_campaign.py` the way the two sibling signed suites already state it: `cryptography` is declared in `.github/dependencies/platform-verification-requirements.txt`, which the native-review and requirement-execution workflows install, so importing it at module scope made a discovered run on a host without it report an `ImportError` instead of the six tests it actually covers. The class is now skipped with a named reason when the module is absent, and the pinned-version check runs in `setUp`. No assertion was removed and no coverage is claimed on a host that lacks the dependency.
- Made the simulation evidence-claim register repairable without weakening it: a documentation edit above a claim now relocates the recorded lines with `--refresh-lines` instead of leaving `verify-renode-host` red until someone counts lines by hand. The refresh writes a line only for an anchor that still matches exactly one detected claim, never edits prose, and never rewrites a classification; the strict line check itself is unchanged. Seventeen relocated lines in the shipped register were corrected this way, and negative fixtures cover the move, the refusal and the laundering case.
- Finalised the 2026-12-17 master-directive consolidation: the ZARC-Studio cross-repository pin moved to b0cd578a (its latest revision with a green consolidated run); the ZARC-SUP-016 assessment was re-based to aa58aa02 with every reviewed-file pin recomputed from the committed blob there, retiring the CRLF working-copy pin disclosure, and its twelve register reconciliation rows closed as reconciled; the dependency-review tooling relocations were propagated to all 63 assessment candidate-link paths that still cited the retired tools/ home; and the five verify-offline-review-gates dispatch wrappers lost their invalid caller-job timeout-minutes key. No controlled requirement, approval, acceptance or conformance status changed.
- Recorded the 2026-12-17 delegated owner-governance decisions in [docs/governance/delegated-decisions-2026-12-17.md](docs/governance/delegated-decisions-2026-12-17.md): formal dispositions for all 17 requirements change requests (15 accepted for the 5.1.0 lane, 2 deferred with named external dependencies), owner residual-risk acceptance for all 23 architecture risks with per-risk rationale, the owner detail review of all 20 architecture decision records, reconciliation of the closed terminology change request #345 to a historical citation (formal approval remains PENDING; no status value changed), the qualifier-kind vocabulary adjudication, the owner decision to close dependabot PR #1377 with explanation (EXECUTED 2026-12-17: MD-OWN-1377), and the work-package governance unlocks. Register fields updated in `docs/architecture/owner-decisions.json`, `23-risks.md`, `24-change-requests.md` and the 17 `docs/governance/cr-0NN-*.json` direction records; no controlled requirements artifact, signature, approval status or §30 baseline state was modified.
- Recorded the 2026-12-17 requirements register adoption and the remediation that followed it: the active 3.0.0 register now carries 382 requirements — ZARC-SAF-002 and ZARC-SEC-002 were added at PR #1405 (squash 17c9dde3, frozen requirement tree 28377d14) — with 46 clauses and 428 controlled obligations. The remediation wave (PR #1408) re-synced the architecture baseline counts and artifact digests, package layering, the master RTM, the gap analysis, the drift-ledger-bound publication tooling, the studio gate frozen-tree sentinel in `tests/studio_integration_gate.py` and the website baseline, and landed with it the extractor-divergence fix that made the PDF authority checks agree across poppler and xpdf and the restored Python 3.10 floor. Live-state prose that still cited 380 requirements / 426 obligations was reconciled to the verified counts; dated audit snapshots and point-in-time review records were left verbatim. No approval, acceptance, signature or freeze state changed.
- Follow-up consolidation for the consolidated-run reds at main 42450cc5: the candidate-unit and isolated ISO-TP gates now provision the dedicated CAN-FD virtual interface so ZARC-CON-019's kernel ISO-TP selectors genuinely execute under `ZARC_REQUIRE_ISOTP` instead of self-skipping into a recorded not-all-passed outcome; the cross-repository Studio pin was re-anchored to the consolidated ZARC-Studio main (41e47283); and 200 implementation-review records whose candidate links referenced relocated engineering tooling were re-recorded against the current revision with content identities reproduced at that base, while the discovery-only ZARC-SAF-002 and ZARC-SEC-002 records dropped their unvalidated candidate links. The master RTM, gap analysis and pin-drift ledger were refreshed with them (drifted pins 2875 -> 1521, identity failures 0). No gate was relaxed and no approval, acceptance, signature or freeze state changed.

### Fixed

- Added runtime and simulation robustness corrections.
- Fixed a false-positive in the model scope gate that made `main` red for a reason unrelated to the repository: packaging output created by a build in the same working tree (`*.egg-info/SOURCES.txt`, `build/`, `dist/`, cached bytecode, virtual environments) enumerates authored source paths as plain text, so the census counted a generated file as a production importer of a candidate subtree and as a declared consumer of the consumed lab module. Generated output is now excluded from the scan, and a scope record that cites such a path is refused by name, so the exclusion cannot be used to launder a dirty tree into an integration claim. No reference set was relaxed and no declared status changed; an authored file carrying the same text is still counted.
- Fixed the dependency advisory tool's tests so they are independent of the working tree: `run_main` now pins the installed inventory instead of reading the interpreter's ambient environment, because an in-place build leaves an egg-info beside the installed distribution and `inventory()` correctly refuses that as a duplicate. The refusal itself is now asserted directly against `inventory()` for the duplicate, unidentified and empty cases, so no strictness was removed.
- Fixed the native peer's standard streams to binary mode on Windows, where the C runtime previously rewrote wire bytes; the two host-stream cases now report a stated skip on a host that cannot attach a socket to a child instead of failing as if the codec were wrong.
- Closed defect MD-D5-02 (lock closures incomplete after the hash-lock wave): CI run 50029377142 was red on every `--require-hashes` install of the two incomplete locks because a transitive member their closure omitted had no pin — `platform-verification-requirements.txt` lacked `typing-extensions`, pulled by `referencing==0.37.0` under `python_version < "3.13"` on the CPython 3.12 runners, and `studio-mdf-verification-requirements.txt` lacked `zstd`, pulled by `asammdf==8.8.35`. Both pins are now declared (`typing-extensions==4.16.0`, `zstd==1.5.7.2`; the newer `zstd==1.5.7.3` was rejected because every one of its published wheels is yanked). Both locks were re-verified under the runner-faithful descending manylinux tag set, and the native, coverage, build, torch-inference and Poppler lock closures were re-checked and confirmed complete. No gate, workflow, report or index-URL semantics changed.
- Fixed the full-python campaign provisioning regression introduced by the hash-lock wave (CI run 50061287453): `.github/scripts/provision-full-python-campaign.sh` appends `platform-verification-requirements.txt` verbatim to the hash-free resolution roots, so since those platform pins gained `--hash=` entries pip turns hash-checking on automatically during the hash-free `--dry-run` resolution and then fails on every root without a hash. The generator now reduces every root to bare `name==version`, strips comment lines, and refuses any root carrying an install option, restoring the uniform hash-free resolution roots the design intended; hash enforcement stays in the candidate lock replay. Verified on a CPython 3.12 Ubuntu 24.04 host: the script completes with the candidate lock replayed `--require-hashes --only-binary=:all:`, `pip check` clean, and the `native`, `platform` and `inference` verification locks each re-resolving at RC 0.
- Registered the three tooling modules that had been added to `src/engineering/tooling/` without a catalog entry (`verification/free_quota_gate.py`, `verification/hosting_capacity.py`, `governance/outreach_gate.py`), which is what `tests.test_tooling_layout.test_inventory` had been failing on since those merges. Each is recorded `executable=False` because none of them defines a command entry point; routing and aliases are unchanged and no gate was relaxed.
- Byte-exact RTM digest sync for the consolidation wave: the committed master-rtm input digest was computed against an intermediate pre-commit revision of the implementation assessments register, so `master-rtm --check` no longer reproduced at main. Regenerated the ten master traceability artifacts against the committed tree; metric numerators are unchanged, only the input digests moved. `master-rtm --check` reports CURRENT, its 40 self-tests pass, and the pin-drift ledger stays unchanged under a refresh run. No register, gate or controlled status changed.

## Requirements and software versioning

The active 3.0.0 terminology revision contains 382 requirements and 46 clauses. The owner recorded an engineering-deliverable review decision on 2026-12-08; formal requirements signing, independent review and freeze remain outstanding. See the [requirements register](docs/requirements/README.md) and [maintainer decision](docs/architecture/baseline.json). The previous signed requirements baseline (recorded as `requirements-v3.0.0`, approved at [commit `ceec6f61`](https://github.com/zarc-labs/ZARC/commit/ceec6f61860ffd3cd5a6f7ee27c678ae7d284592)) is historical; the pre-1.0.0 tag namespace was retired on 2026-12-18, so that baseline is cited by commit and tree, never by tag name. Product acceptance remains NOT RUN and conformance C0.

The software package version in `pyproject.toml` is the single authority for the
product version and is independent of the requirements revision: the declared
product version `4.0.0` identifies the `zarc-engineering` package, not a
requirements baseline, and it does not rename or re-version the `3.0.0`
requirements revision or the historical `requirements-v1.0.0` baseline. The
`[4.0.0]` entry above declares that version only: no tag, GitHub Release, wheel
or sdist is asserted by it, and the only published release of `zarc-engineering`
remains the `v1.0.0` tag and its GitHub Release of 2026-12-18. No release
artifact is published by this changelog.