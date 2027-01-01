# Known limitations — ZARC 7.0.0 release candidate, as measured 2027-01-01

> **Dated record, not current-state prose.** Written 2027-01-01 against ZARC `97e81434` and
> ZARC-Studio `817971f5`; the demonstration it walks through executed at ZARC
> `3405d0461864b96f803c1029a6dc201d7c90207f`, and its retained evidence sits beside it under
> `docs/verification/demo-run-7.0.0-2027-01-01/`. **Pointer basis, corrected:** the `R:` numbers were
> taken against the run manifest as it stood at `574324bf`; commit `97e81434` then inserted 14 lines
> at line 148 of that file, which moved every `R:` number at or above 148. All `R:` pointers in this
> file were re-derived against the manifest at `57c46c39` (754 lines) by translating each number
> through that commit's own diff map, then checked pointer by pointer against the content it names.
> Interpreter paths of the form `/tmp/zarc-700/…` are **host scratch outside the repository and not
> part of the release** — the venv was CPython 3.14.4 installed with
> `pip install -e . --no-deps --no-build-isolation`. Substitute your own interpreter; every claim
> below that depends on a host path also names the in-tree artifact that carries the measurement.

**Record class: AGENT EXECUTION RECORD** — not a review, not an approval, not a product acceptance
(`ZARC:docs/traceability/paired-release-manifest-7.0.0-2027-01-01.json:77`). This file lists the
**measured residual**: what was excluded, refused, left unadjudicated, or contradicted by its own
evidence. Nothing here is a claim of certification, safety approval, hardware qualification,
production deployment readiness, or product acceptance — every such field in the sources reads
`NOT RUN`, `NOT ESTABLISHED`, `NOT_QUALIFIED` or `C0`.

Citation aliases (same convention as `quickstart.md`):

| Alias | Root | Read state |
| --- | --- | --- |
| `R:` | `ZARC:docs/verification/demo-run-7.0.0-2027-01-01/` | re-derived at ZARC `57c46c39`, see the pointer-basis note above |
| `P:` | `ZARC:docs/traceability/paired-release-manifest-7.0.0-2027-01-01.json` | ibid. |
| `M:` | `ZARC:docs/traceability/demo-scope-matrix-7.0.0-2027-01-01.md` | ibid. |
| `S:` | `ZARC-Studio:evidence/browser-demo-2027-01-01/` | ZARC-Studio HEAD `817971f5` (evidence committed at `ee424404`) |
| `OAIF:` | `zarc-labs/OAIF` **at pinned commit `1afe7507…`** | read with `git show`, not from a worktree |

**Three axes, never merged:** conformance `C0` ≠ runtime functionality `PARTIAL` ≠ hardware
qualification `NOT RUN` (`P:25-30`).

---

## 1. Environmental exclusions and host limits (the run's own rows)

These four are recorded **classification `ENVIRONMENTAL-EXCLUSION`, status `NOT RUN`**, with the
run's own rule attached to each: "Classified as an environmental exclusion, **not a pass and not a
defect**" (`R:run-manifest.json:38-71`). The capability is *absent from this host*, not *failing*.
A demo must not present any of these as working, and a demo must not present them as a defect either.

| Item | Capability | Measured error | What stays `NOT RUN` because of it | Source |
| --- | --- | --- | --- | --- |
| **E1** | `browser_for_site_verification` | `shutil.which` over google-chrome / chromium / chromium-browser → "none found" | `python -m engineering publication verify-experience-browser <site>` | `R:39-47` |
| **E2** | `socketcan_prerequisite_module` | `virtual_interface()` → "dedicated virtual interface unavailable" | SocketCAN CAN-FD exchange **on the default network namespace** | `R:48-55` — but see **S1** below |
| **E3** | `tkinter_studio_desktop` | `import tkinter` → `No module named 'tkinter'` | `tests/local_exchange/test_studio_recording_gui.py` (opt-in `ZARC_STUDIO_GUI_TEST=1`) | `R:56-62` |
| **E4** | `torch_inference_evaluation` | `import torch` → `No module named 'torch'` | `tests/platform/test_inference_evaluation.py` | `R:63-70` |

Host facts, all self-reported by the manifest (`R:72-85`):

- **H1** — No `python` binary on PATH; the run used `/tmp/zarc-700/venv/bin/python`
  (`R:75`, `R:80-81`). Any command copied from a guide that says bare `python` fails on this host
  until a shim is supplied (`S:commands.txt:14` records the same absence on the Studio host).
- **H2** — `pytest -p xdist` is broken here (`INTERNALERROR KeyError WorkerController` *while
  exiting 0*), so every suite ran serially (`R:76`). A wall-clock figure quoted from a parallel
  host is not reproducible here.
- **H3** — Kernel `7.0.0-56-generic` refuses `ip link set dev vcan-zarc mtu 72` on an already-UP vcan
  (`RTNETLINK 'Device or resource busy'`) and brings a fresh vcan up at **mtu 2060**; the mtu must be
  set while the link is DOWN (`R:83-85`). This is why the SocketCAN leg needs `unshare -rn` (§S1).

### S1 — SocketCAN: the manifest contradicts itself about whether this ran

Same run, two records, opposite readings:

- `R:48-55` — the SocketCAN capability "**is NOT RUN here**", status `NOT RUN`.
- `R:701-705` — step **`s13-socketcan` verdict `PASS`**, `exit_code 0`, `reason: "exit 0,
  transport='LINUX_VCAN'"`, artifact `artifacts/socketcan-exchange.json` 205 bytes at sha256
  `460c6bd7639623…`.
- The command at `R:699` reveals the reconciliation: it runs inside
  `unshare -rn --mount bash -c 'ip link add … && ip link set dev vcan-zarc mtu 72 && ip link set up …'`
  — i.e. a **private network namespace**, not the default one.
- `M:` section D states the same split explicitly: `DEMONSTRATED` in a private netns, `BLOCKED` on
  the default namespace.

**Usable claim:** CAN-FD framing over a *kernel `vcan` in a private netns at mtu 72* passed once, on
this kernel, in this run. **Not usable:** any statement that SocketCAN works on this host's default
namespace, and any statement about physical CAN, real controllers, or bus timing — hardware
qualification is `NOT RUN` (`P:27`) and `R:96-97` disclaims hardware, HIL, physical-timing and GPIO
readback qualification outright. Say "virtual CAN", never "CAN", and never without "no physical bus".

## 2. Verdicts that read stronger than the evidence behind them

| Item | What the record says | What it actually measured | Source |
| --- | --- | --- | --- |
| **V1** | `s10e-trace` verdict `PASS` | Its payload says `closure: "BLOCKED"`, `acceptance_state: "NOT RUN"`, and 2 of 4 requirements `UNRESOLVED`: `REQ-COMMS-001` blocked by `APPLICABILITY_UNKNOWN:VER-COMMS-001` + `EVIDENCE_NOT_PASS:EVD-COMMS-001`; `REQ-DIAG-001` by `EVIDENCE_MISSING:VER-DIAG-001` (counts: needs 4, requirements 4, designs 4, verifications 4, evidence 3, **traceable 2, unresolved 2**) | `R:645-649`; `R:artifacts/traceability.json` (`closure`, `counts`, `requirements[2..3]`) |
| **V2** | `exchange demo` prints `Overall: PASS` | The same stdout contains `Traceability closure: BLOCKED (acceptance NOT RUN)`. Both must be quoted together — the PASS is "the H0 prototype behaved as designed on a synthetic workspace", not "traceability is closed" | `R:509-513`; `R:artifacts/h0/report.md` |
| **V3** | Step totals `35 steps / 34 pass / 0 fail / 1 not_run` | The `1 not_run` is `s11c-prereq` — a step whose own `reason` says "absent prerequisites are recorded as environmental exclusions; the legs they guard stay `NOT RUN` on this host". A `PASS`-shaped ledger with a `NOT RUN` inside it is not 34 real demonstrations of 34 capabilities | `R:684-688`; `R:742-746` |
| **V4** | Negative legs `s11a`/`s11b` `PASS` | They pass **because the tool refused** (exit 2, exit 2, plus `PARSE_REFUSE` exit 1). `R:drivers/demo_steps.py:304-311` states the contract: an absent prerequisite or a designed refusal is neither a pass nor a defect. Never promote a refusal step into "the feature works" | `R:656-671`; `R:steps/s11a-bad-commit.log`, `s11b-tampered.log` |
| **V5** | 35 steps recorded | They touch **2 of 12** catalog domains (`oaif`, `quality`) plus the console dispatcher and one suite. **143 of 148** catalogued tools were not exercised at all in this run, and **23** of the 148 are unreachable from the console (`cli-reference.md` §2 C2) | `R:185-739`; `ZARC:src/engineering/tooling/catalog.py:29-257` |
| **V6** | The determinism leg | The root-cause fix it depends on was **uncommitted at the pinned revision**: `R:748-752` lists `" M src/engineering/simulation/genesis_reference_scenario.py"` under `working_tree_delta`, and `R:166-178` says the before-digest `bd2fc555…` became `85cc5cbd…` by editing lines 211-247 of that file. The edit landed later, in `58d59e9d`, one of 8 commits after `3405d046`. A clean checkout of `3405d046` therefore **cannot reproduce** the three-identical-runs result until that commit is included | `R:164-178`, `R:748-752`; verified with `git log --oneline 3405d046..HEAD` |

## 3. Places where two evidence files disagree (report these, do not pick a side silently)

Each row below is a **verified inconsistency inside the retained evidence**, not an interpretation.

| Item | File A | File B | Status |
| --- | --- | --- | --- |
| **X1 — `workspace_read_only`** | `R:artifacts/h0/report.md:28` — "Workspace filesystem read-only \| **True**" | `R:artifacts/workspace-inspection.json:374` — `"workspace_read_only": false` | **RESOLVED in-tree at `574324bf`, section F.2.** They are two different roots, not two readings of one. The H0 report inspects the per-file read-only copy `exchange demo` makes for that case (`ZARC:src/engineering/local_exchange/cli.py:221` → `R:artifacts/h0/workspace-readonly/`, measured here: **11 files, mode `r--------`, zero writable**); `workspace-inspection.json` came from step `s10d-inspect` with **no `--workspace`**, so it read the writable fixture `tests/fixtures/local-engineering/supplier-workspace` (`…/cli.py:27,:85,:305`; `R:run-manifest.json:626`). Both values stand and neither artifact was edited. Do **not** say "the workspace is read-only" unqualified — name the root. A dated note now sits under the report row pointing at F.2. The field is computed at `ZARC:src/engineering/local_exchange/input_inspection.py:155` and rendered at `…/report.py:93` |
| **X2 — host Python version** | `R:72-82` `python_version: "3.14.4"`, corroborated by `R:artifacts/archive-verification.json:118` `"python": "3.14.4"` and by `/tmp/zarc-700/venv/pyvenv.cfg:3 version = 3.14.4` | `M:9` host row — "`/tmp/zarc-700/venv/bin/python` (**CPython 3.12**)" | **Adjudicated: 3.14.4, and corrected in-tree at `574324bf` §F.1.** The matrix Host row now reads "one interpreter throughout: `/tmp/zarc-700/venv/bin/python`, CPython 3.14.4" (`M:9`) and F.1 carries the evidence: `pyvenv.cfg version = 3.14.4`, `/usr/bin` has **no 3.12 binary at all**, and 31 of the 37 retained `steps/*.log` open on that venv. Quote 3.14.4 |
| **X3 — command census** | `R:artifacts/console-list.txt` — **140** printed command lines; reconciles exactly as 125 executable + 14 aliases + the `requirements verify` dispatcher special case (`ZARC:src/engineering/cli.py:157-162`) | `ZARC:docs/guides/installation.md:165` "**139 commands across 12 domains**"; `…/getting-started.md:14` "2 of **139**"; `…/surface-prerequisites.md:29` "the remaining **137** entries" | **Both stand, now labelled at their own dates.** A dated correction sits at `ZARC:docs/guides/installation.md:179-196` and `…/surface-prerequisites.md:31`: 139/137 are the 2026-12-31 Windows 11 / CPython 3.14.10 census from base `8d338adcf7f5`, 140 is this tip's count, and the delta is one row — `oaif native-admit`, added by `ad5b74c9`. The **outcome** census (which entries complete/crash/refuse) was not re-run, so 2 completed and the 40/73/rest split stay 2026-12-31 figures |
| **X4 — journey-step count** | `M:20`, `M:37` | the mandate says *ten*; nothing in the tree states a ten-step journey | **RESOLVED in-tree at `574324bf` §F.3** — the counts never described the same object. "Eleven" was this record's **legs** (rows 1–11 plus `11b`); the heading and legend now say "demonstration legs" (`M:20,:37`). The **product** journey is nine declared (`ZARC:src/engineering/simulation/genesis_journey.py:51`, "The nine guided steps") and eight completed, deliberately: the scenario appends `JOURNEY_STEPS[:-1]` (`…/genesis_reference_scenario.py:465`, asserted at `ZARC:tests/test_genesis_reference_scenario.py:162`) and the three retained scenario artifacts each list eight |
| **X5 — Studio RC tip vs its own evidence** | `P:136` — ZARC-Studio `rc_tip_sha: 63bf7648…` | `S:run.json:4` — `revision 6fcfc766…`; `S:visual-matrix-run.json:4` — `revision 25829709…`; current `git rev-parse HEAD` = `ee424404` | Both true at their own moments: `63bf7648` is an **ancestor** of both later revisions (verified with `git merge-base --is-ancestor`). The paired manifest's Studio row predates the evidence it is paired with |
| **X6 — Studio ledger vs Studio run report** | `S:commands.txt:6-7` — "the retained runs below report revision **63bf7648**" | `S:run.json:4` and `S:manifest.json:9` — **6fcfc766** | **Unresolved as written.** The ledger header is stale relative to the file it introduces. Treat the run reports as authoritative and say the ledger was corrected after being written (the dir also carries `f1e201bc Correct the dialog-decision count in the browser demo ledger`) |
| **X7 — two digest domains for one file** | `R:artifacts/recording-replay.json` — `recording_sha256: 6e61ae76…` | `R:run-manifest.json` file inventory — sha256 `43f463a6…` for the same `.jsonl` (recomputed independently and matches) | **Not a contradiction — a trap.** `R:drivers/demo_steps.py:154` sets `recording_sha256` from the **seal/content** digest and `:165` replays by comparing that field; the manifest hashes the **file bytes**. Two legitimate digest domains; never present them as the same number |
| **X8 — Studio evidence inventory** | `S:manifest.json:176-177` — "Append-only correction of this manifest own inventory … the values it recorded are kept below" | same file, `reason` — "Every recorded byte count and digest had gone stale against the files in this directory: run.json, zarc-demo-05.json, mobile.png, commands.txt and skips.txt were rewritten by the lane after this manifest was committed" | **Self-declared staleness.** Example: `mobile.png` recorded 881 672 bytes, on disk 881 685. The directory is **provisional** — see §6 |

## 4. Explicitly not established (the run's own words, verbatim)

`R:run-manifest.json:94-99` — `not_established_by_this_run`:

1. "OAIF specification conformance -- **459/459 is ZARC-executed portable contract cases, not a
   conformance claim**"
2. "runtime functionality of a product on target silicon"
3. "hardware, HIL, physical-timing or GPIO readback qualification"
4. "independent or third-party review of any recorded result"
5. "product acceptance, which stays **NOT RUN** on every document this run emitted"

And from the paired manifest, `P:60-66` — `not_established_by_this_manifest`:

1. "product acceptance or release authorization for any of the six repositories"
2. "independent review of the OAIF 7.0.0 contract"
3. "conformance verdict for any profile"
4. "hardware qualification, real-time timing or physical CAN behaviour"
5. "closure of any requirement Evidence field in either register"

The OAIF contract repo polices the same boundary itself: `OAIF:README.md:3` (contract-only), `:23`
("schema admission alone is insufficient"), `:34` (the portable corpus does "not establish independent
implementation, consumer acceptance or actual release authorization"), `:38` (no runtime, middleware,
drivers, SDK, deployment, or "physical safety qualification"), `:40` ("No ZARC or ZARC-Studio consumer
interoperability, physical qualification or runtime realization is asserted by this contract-only
release candidate"), `:50` ("No independent language results are currently recorded").
`OAIF:GOVERNANCE.md:5,9` — "A technical check is evidence of only what it measures", and "An agent's
authorship or a maintainer identity in a Git commit is not independent review".

## 5. Owner-decision blockers — the specific acts that are outstanding

These are the items an **owner** must perform; no lane of this work can close them, and each is
recorded as such.

| # | Blocker | Recorded status | The act that closes it | Source |
| --- | --- | --- | --- | --- |
| **B1** | **Declared product version has no tag and no Release.** `pyproject.toml` (line 16, the product authority) declares `7.0.0`; the release-shaped tag namespace on origin carries only `v6.0.1`, and the only published GitHub Release is `v6.0.1` with 8 assets | `PRD-059-version-tag-gap`, `status: OPEN_OWNER_DECISION` (also carried verbatim in `deviations_reopened_2027-01-01` at `:363`) | "what closes it is an owner act -- **a v7.0.0 tag at a revision whose consolidated verdict is green, plus a Release bound to it**. This lane was not authorised to tag or publish" | `ZARC:docs/governance/release-identity-2026-12-25.json:349-356`; `ZARC:README.md` "Status and claims", 2027-01-01 dated correction |
| **B2** | **Requirements baseline is unapproved.** `requirements_baseline.version = "3.0.0-draft.1"`, `tag: null`, `approval_decision: "PENDING"`, `acceptance_evidence: "NOT RUN"` | `approval_change_request`: "**NONE**: no active change request authorizes this approval … **approval is blocked on owner action**" | An owner approval act against a named tag; the 2026-12-08 maintainer statement is `OWNER_DIRECTION` and "is not a formal signed baseline approval" | `ZARC:docs/architecture/baseline.json:5-13`; `…/baseline.json` `maintainer_approval.statement_scope`; `P:41-52` |
| **B3** | **Formal signing, independent review and formal freeze are outstanding.** | stated as still-open in the README's own claim register | owner review acts | `ZARC:README.md:45` |
| **B4** | **Five of six RC branches have never been pushed**, so the paired RC set "is not reproducible from GitHub as measured. Any statement that the estate RC is published would be false at these SHAs" | `cross_repo_findings[0]`: `gh api` 404 for `release/7.0.0-rc` on ZARC, ZARC-Studio, OAIF and `ecosystem-7.0.0-rc` on OAIF-verification | owner push/tag/Release acts per repo | `P:7` |
| | **Dated correction, 2027-01-01T15:20Z (candidate push):** the push act was taken, so the row above is the pre-push reading and no longer current state. Measured with `gh api repos/zarc-labs/<repo>/commits/<branch>`: ZARC `release/7.0.0-zarc-remediation` → `69c52bc4`, ZARC-Studio `fix/oaif7-browser-release-candidate` → `817971f5`, OAIF `release/7.0.0-rc` → `e206808d`, OAIF-verification `ecosystem-7.0.0-rc` → `d70322bb`, zarc-master-srs `release/7.0.0-rc` → `6834b031`, `.github` `release/7.0.0-rc` → `95720bd5`, each equal to its local tip. **What remains an owner act is unchanged:** no tag, no Release, and `main` untouched in all six — so the paired set is now reproducible from GitHub as *candidates*, not as a published release. | re-measured on this host at the revisions named | owner tag/Release acts per repo | this section |
| **B5** | **Published releases still point at the previous baseline tag for four repos** — ZARC `v6.0.1` (8 assets), ZARC-Studio `v6.0.1` (9), zarc-master-srs `v5.0.0` (3); OAIF is the only repo published at 7.0.0 and it carries **0 assets**; OAIF-verification and `.github` have no releases at all. "Pairing is therefore declaration-level plus local-revision, not published-artifact level" | `cross_repo_findings[2]` | owner publication acts; note the OAIF Release is titled "**OAIF 7.0.0 — Official Production Specification Release**" while shipping 0 assets and while its own README disclaims runtime and qualification (§4) | `P:17`, `P:94-99`, `P:128-133`, `P:155-160`, `P:207-212` |
| **B6** | **Two RC branches that exist remotely are behind their local tips** — zarc-master-srs 0 behind / 2 ahead, `.github` 0 behind / 3 ahead | `cross_repo_findings[1]` | owner push acts | `P:12` |
| | **Dated correction, 2027-01-01T15:20Z:** both branches were fast-forwarded, and the check was re-run across all six repos — the remote head equals the local tip in every one (`6834b031` and `95720bd5` for the two named here), with no force-push and no `main` movement. The divergence reading above is the pre-push state. | re-measured with `gh api repos/zarc-labs/<repo>/commits/<branch>` against `git rev-parse` | none outstanding for branch sync; tags and Releases remain owner acts | this section |
| **B7** | **OAIF-verification's verifier-source pin is not an ancestor of its own RC branch** — `source-lock.json` pins `04c013ba…` (on `origin/oaif-contract-domain-catalog` only) against RC tip `d70322bb…`, merge-base `67e2ba6e…`, "neither commit contains the other" | `cross_repo_findings[3]`, recorded "as an observation, not as a defect, and it was not investigated further in this lane" | an owner/repo decision on which bytes the verifier of record is | `P:21-22`, `P:176` |
| **B8** | **No release artifact at 7.0.0 was built, signed, or reproducibility-checked.** "an independent rebuild at 7.0.0 has not been run"; "No in-toto/SLSA attestation and no durable signing identity exist for these artifacts" | `not_claimed` in the release-identity register | an owner release act | `ZARC:docs/governance/release-identity-2026-12-25.json:330` |
| **B9** | **Requirement-claim binding is unresolved for the virtual fixtures.** `simulation/evidence-claims.json` holds **44** claims with `in_tree_artifact_bindings: 0` and `external_ci_run_bindings: 3`; the register's own first blocker says "the Linux lab campaign **has not been demonstrated once with retained evidence**. This audit host is Windows and lacks Renode 1.17.1, Zephyr SDK 0.17.2, Buildroot, QEMU and SIL Kit 5.0.8"; the second says "no in-tree artifact binding exists yet". The paired VHL review records **0 of 12** completion on a Linux-only path | `status: ACTIVE`; bindings row `RETAINED EXTERNALLY - NOT REPRODUCIBLE IN-TREE` | a Linux host with the real toolchain, plus CI artifacts published into the tree — both owner-provisioned | `ZARC:simulation/evidence-claims.json:3,12,17-18`; `ZARC:README.md:46` |
| **B10** | **Deferred CI/cross-repo owner decisions that gate the estate's own evidence pipeline**: `release-staging.yml` in OAIF "has never produced a run" — "delete, schedule, or document as manual", still open and owner-only; "hoist shared steps into an org-level composite action" and "gate or trim `synthetic-soak`" are both "**deferred, owner decision**"; OAIF `VERSION = "0.1.0-candidate.1"` against a 1.0.0 release target is an owner decision because bumping it renames published artifacts | owner decision, open | owner decisions per row; "Promotion and the `1.0.0` tag remain owner actions" | `ZARC:docs/governance/ci-workflow-duplication-audit-2026-12-18.md:99,101,137,153-154,170,402` |

## 6. Studio evidence gaps — and why this deliverable set treats them as provisional

**The whole directory `ZARC-Studio:evidence/browser-demo-2027-01-01/` was being rewritten while these
documents were drafted.** Another lane owns it, and the directory's own manifest declares its numbers
stale (§X8). Its git tip moved during the session (`63bf7648` → `6fcfc766` → `25829709` → `ee424404`,
the last commit titled "Regenerate the retained visual-matrix evidence and re-derive its manifest"),
and `git status --porcelain` in ZARC-Studio currently shows modified `docs/feature-status.md`,
`docs/governance/demo-journey-inventory-2027-01-01.md` and `evidence/release-publication-register-2026-12-24.json`
among others. **Quote the digests, not the filenames, and re-verify before a sponsor briefing.**

What the Studio evidence does and does not say:

- **Both reports carry `acceptance: "NOT RUN"`** (`S:run.json:5`, `S:visual-matrix-run.json:5`) and the
  register calls itself "agent-authored record; not an independent human review" (`S:manifest.json:16`).
- **Software rasterization only.** ANGLE/SwiftShader; the telemetry line is
  "WebGL2 · 2 · software-minimum · authored reference geometry · low" (`S:run.json`), and the
  manifest states the captures are "**not GPU qualification, not render qualification, not an
  accessibility audit, and NOT REVIEWED by a human**" (`S:manifest.json` `honesty[]`).
- **All 66 visual-review rows read `review: "NOT REVIEWED; captured for inspection"`**
  (`S:visual-matrix-run.json` `visualReview[]`, 6 viewports × 11 workspaces, 51 checks), and each row's
  `artifactIdentity.acceptance` is `NOT_RUN`. **No pixel was reviewed by anyone.**
- **28 skipped legs, 0 failed** in the root suite (`PATH=/tmp/zarc-700/pyshim:$PATH npm test` →
  4048 tests / 4020 pass / 0 fail / 28 skipped; batches 2223/2218/0/5 and 1825/1802/0/23)
  (`S:commands.txt:72-73`). None of the 28 is a browser-capability skip; every skip is an **opt-in
  native/firmware/evidence gate** that stayed closed on this host, and each names its guard:
  `ZARC_SOURCE`/`ZARC_COMMIT`, `ZARC_NATIVE_FIRMWARE`, `ZARC_QEMU_VECTORS`, `ZARC_NATIVE_P01`,
  `ZARC_GRANT_CONFIG`, `ZARC_LOCKSTEP_CONFIG`, `ZARC_PROJECT_BUILD_SOURCE`/`_COMMIT`,
  `ZARC_RENODE_MEASUREMENT_EVIDENCE`, `ZARC_TEST_LOCAL_GDB`, `ZARC_REQUIRE_ZARC_ESTATE`
  (`S:skips.txt:1-80`). All 28 are disclosed in
  `ZARC-Studio:docs/governance/test-skip-disclosure-2026-12-19.json` and regression-gated by
  `ZARC-Studio:tests/test-skip-disclosure.test.mjs` (`S:skips.txt:78-80`).
  **Consequence:** Renode / QEMU / SIL Kit / GDB / firmware-flashing legs are `NOT RUN` here — so the
  Studio evidence adds **no** hardware, no real-time, and no third-party-review support to any claim.
- **Host-only reds were also recorded and explained:** `npm test` **without** the python shim exits 1
  with 34 "not ok", "all traced to spawnSync python ENOENT … Product code was not implicated"
  (`S:commands.txt:65-67`); a later rerun had 7 failures in *other lanes'* suites caused by an
  untracked `.github/workflows/next-surface.yml` (`S:npm-test-rerun.txt`).
- The retained export's own classification is "Synthetic demonstration candidate" with acceptance
  `NOT RUN`, demonstrating "the shipped Demo Center path, not vehicle behaviour" (`S:manifest.json`
  `honesty[]`).
- **`NOT ESTABLISHED`:** that the two retained Studio runs correspond to a clean checkout. The
  manifest says "Neither run was a clean checkout … neither revision field should be read as 'the
  tree that was committed then'" (`S:manifest.json` `honesty[]`).

## 7. ZARC-side capability limits that a demo can trip over

| # | Limitation | Evidence |
| --- | --- | --- |
| **Z1** | **`zarc doctor` is a known defect from the installed wheel**: it reports `FAIL` with `UNKNOWN python: {"declared": null}` and points at a `pyproject.toml` no wheel ships — "It cannot answer the question it is asking" | `ZARC:docs/guides/installation.md:186-191` |
| **Z2** | **Installed breadth is narrow.** Only **2 of 139** listed commands (both OAIF gates) were shown to run from an installed wheel outside a repository; 40 raised tracebacks, 73 asked for repository-file arguments, 21 hit filesystem/git paths, 2 `ERROR`. **`NOT ESTABLISHED` at 7.0.0** — the census is 2026-12-31 on Windows 11 / CPython 3.14.10, not re-run here | `ZARC:docs/guides/installation.md:163-176`, `:215`; `ZARC:docs/guides/surface-prerequisites.md:29` |
| **Z3** | **Demonstration is from a dirty tree.** `R:748-752` records `"M docs/guides/installation.md"` and `" M src/engineering/simulation/genesis_reference_scenario.py"`, and `R:artifacts/console-version.json` prints `"surface": "checkout"`. The retained wheel identity (2 662 835 bytes, sha256 `f0ead9b1…`) was built at that state | `R:748-752`; `quickstart.md` §2 |
| **Z4** | **A mislabelled number is baked into a step log**: `s02`'s "tracked paths copied 3706" comes from `len(list((SCRATCH/'srccopy').rglob('*')))`, which counts directories too — measured 3 423 tracked files + 283 directories = 3 706. Do not quote "3706 tracked files" | `R:run_demo.py:190-191`; the figure is recorded at `R:run-manifest.json:199` inside `s02a-copy`'s `reason` (there is no `steps/s02b-copy.log`; the copy step's log is `R:steps/s02a-copy.log`) and recomputed by counting `rglob` entries against the scratch tree |
| **Z5** | **Everything demonstrated is a synthetic model on a synthetic host.** Claim class `modeled`, host class `SYNTHETIC_HOST`, verdict vocabulary `REFERENCE_MODEL_PASS` — the logical clock is integer ticks (12 × 100 ms), not scheduled real time; `runtime_functionality` is `PARTIAL` and explicitly "no native ECU execution, no scheduled real-time execution" | `R:artifacts/scenario-baseline.json:94` for the claim class ("this is claim class modeled, not an executed product result"), `R:artifacts/h0/report.md:17` for `SYNTHETIC_HOST`, `R:94-99` and `P:29` for `runtime_functionality` `PARTIAL`; the run manifest itself never uses the tokens `modeled` or `SYNTHETIC_HOST` |
| **Z6** | **The retained CSVs are LF-normalised restatements.** `R:record_amendments:120-163` restates `signals-time-series.csv` and `signals-discrete.csv` from CRLF to LF, so a byte-comparison against the originals fails while the content matches | `R:120-163` |
| **Z7** | **The evidence class is agent-authored, single-lane.** `R:record_class:164` and `P:77` mark the run an AGENT EXECUTION RECORD, and `OAIF:GOVERNANCE.md:9` states the estate rule that commit authorship "is not independent review". Item 4 of §4 leaves independent review `NOT ESTABLISHED` | `R:164`; `P:77`; `OAIF:GOVERNANCE.md:9` |
| **Z8** | **Three namespaces stay separate and are routinely conflated.** Product `7.0.0`, requirements `3.0.0-draft.1`, and `oaif/*` data-format identifiers. The ZARC README badge line still reads "Requirements **3.0.0**" while the baseline authority reads `3.0.0-draft.1`, and the paired manifest deliberately refuses to restate a format id ("restating a format id in a ZARC record adds no verification") | `R:88-93`; `ZARC:README.md:7`; `ZARC:docs/architecture/baseline.json:5`; `P:33` |
| **Z9** | **Requirements-scale claims are draft-and-not-run.** Against the baseline the recorded counts are 382 requirements / 46 clauses / 54 stakeholder needs / 112 activation conditions / 20 scope qualifiers / 382 trace rows / 267 historical mapping rows; the SRS register carries **1 183 rows**, and the register's own state is DRAFT-NOT-RUN for closure purposes, with "closure of any requirement Evidence field in either register" `NOT ESTABLISHED` | `ZARC:docs/architecture/baseline.json:5-13`; `P:44-52`, `P:207-212`; `P:65` |
| **Z10** | **A retained sealed package can be broken by a prose edit and nothing in the suite notices.** Commit `0de83602` inserted `Commit pin:` lines into the two exchange-package READMEs. They are digest members of a sealed package (`engineering.local_exchange.package:108` writes them, `:292` seals them as `ART-README`), so both retained copies then failed their own verification (`ARTIFACT_DIGEST_MISMATCH`, `integrity: FAIL`, exit 1) while `R:artifacts/package-verification.json` and `R:artifacts/archive-verification.json` still recorded PASS, and the pin gate passed because it only reads for a marker line. Repaired at `97e81434`: the generated blobs are restored byte-exactly, the revision is recorded beside them in `R:sealed-package-pins-2027-01-01.md`, and the two paths became generator-owned exemptions. **The control that does not exist is a gate that recomputes a retained package against its manifest digest** — that gap is open, not closed | `R:sealed-package-pins-2027-01-01.md`; `git show 0de83602 --stat`; measured `exchange verify-package` FAIL -> PASS and `verify-archive` exit 0 / `restored_file_count: 24` |

## 8. What would change each limitation (short form)

| Item | Minimum act that changes the answer |
| --- | --- |
| E1 | install a Chromium-family browser, then run `publication verify-experience-browser` |
| E2 / S1 | same kernel + `unshare -rn` (done, §S1) for the virtual case; **physical CAN needs a board — `NOT RUN`, and this document does not schedule it** |
| E3 | `python3-tk`, then re-run with `ZARC_STUDIO_GUI_TEST=1` |
| E4 | the inference extra, then `tests/platform/test_inference_evaluation.py` |
| V1 | real Evidence for `REQ-COMMS-001` / `REQ-DIAG-001` and an applicability decision on `VER-COMMS-001` — i.e. B9 |
| V6 | run the determinism triple from a clean checkout **at or after `58d59e9d`** |
| X1 | read the source that sets the field and correct one of the two artifacts; until then quote both |
| X2-X3, X5-X7 | re-measure and re-publish the affected row; do not hand-edit prose numbers |
| X6, §6 | the Studio lane re-derives `manifest.json`; until it lands, treat every Studio number as provisional |
| B1-B8 | owner acts only (tag, Release, push, approve, sign) — none are code changes |
| B9 | a Linux host with Renode 1.17.1 / Zephyr SDK 0.17.2 / Buildroot / QEMU / SIL Kit 5.0.8 plus retained artifacts, and 12 VHL reviews |
| Z1 | fix the wheel's doctor resolution, or document it as checkout-only (done in `cli-reference.md` §3.1) |
| Z2 | re-run the wheel census at 7.0.0 on this host |
| Z10 | a gate that re-runs `verify-package` and `verify-archive` over every retained package under `docs/verification/**/artifacts*` and refuses a digest mismatch; until it exists, treat any prose edit inside a sealed member as a verification break

## 9. Non-claims carried by this document

Conformance is `C0` (`R:artifacts/traceability.json` `conformance.level`, `claims_evidence: false`).
Product acceptance is `NOT RUN` on every artifact this run emitted (`R:99`). Hardware qualification,
HIL, physical timing and GPIO readback are `NOT RUN` (`R:96-97`, `P:27`). No independent review exists
for anything cited here (`R:98`, `P:61`). Nothing in this file, in `quickstart.md`, in either evaluator
script, in `cli-reference.md`, or in `sponsor-pack-outline.md` should be read as certification, safety
approval, hardware qualification, production deployment readiness, or product acceptance.
