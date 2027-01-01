# Sponsor pack — structure and quotable numbers (ZARC ecosystem 7.0.0 RC, 2027-01-01)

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

**Record class: AGENT EXECUTION RECORD.** This is an outline, not an approval. No page below may state
or imply certification, safety approval, hardware qualification, production deployment readiness, or
product acceptance. The three axes are **conformance `C0` / runtime functionality `PARTIAL` /
hardware qualification `NOT RUN`** and stay in separate columns on every slide
(`ZARC:docs/traceability/paired-release-manifest-7.0.0-2027-01-01.json:25-30`).

Aliases: `R:` = `ZARC:docs/verification/demo-run-7.0.0-2027-01-01/`, `P:` = the paired manifest,
`M:` = `ZARC:docs/traceability/demo-scope-matrix-7.0.0-2027-01-01.md`, `S:` =
`ZARC-Studio:evidence/browser-demo-2027-01-01/` (**provisional — §6 of `known-limitations.md`**),
`OAIF:` = the OAIF repo at pinned commit `1afe7507…`.

---

## Slide sequence (10 pages, 12 minutes, 3 for questions)

| # | Slide | The one message | Numbers to put on it | Where each number came from |
| --- | --- | --- | --- | --- |
| 1 | What 7.0.0 is | A declared, measured, **unpublished** release-candidate baseline across six repositories | product `7.0.0`; requirements `3.0.0-draft.1`; third namespace `oaif/*` | `P:38-40` (authority = `ZARC/pyproject.toml` line 16), `ZARC:docs/architecture/baseline.json:5`, `P:31-35` |
| 2 | What actually ran | One software-only, offline, synthetic demonstration, recorded step by step | **35 steps / 34 PASS / 0 FAIL / 1 NOT RUN** | `R:run-manifest.json:742-746`; the `NOT RUN` is `s11c-prereq` `R:684-688` |
| 3 | The product spine | package → archive → verify → inspect → trace, with pinned digests end to end | **23 artifacts**; `PKG-H0-62BFAB199E82`; archive **58 420 B**, `archive_sha256 d6b4020c…`, `manifest_sha256 357d0675…`; restore **55 216 B / 24 files** | `R:artifacts/package-export.json`, `package-verification.json`, `archive-verification.json` (fields quoted); file size from `stat artifacts/h0-archive.bin` |
| 4 | The model moved, predictably | Same scenario, three processes → identical digests; one parameter change → an explained divergence | 12 ticks × 100 ms integer logical clock; `checks_passed 5/5`, `evaluation_verdict REFERENCE_MODEL_PASS`, `all_identical true`; threshold **26 000 → 28 000**; **first divergent tick 7**; fan peak **10 000 → 8 000**; `CHK-SUB-THERMAL` **PASS → FAIL** | `R:2-37` determinism (`all_identical` `:3`, `checks_passed`/`evaluation_verdict` `:13-14, :21-22, :29-30`), `R:166-178` root-cause fix; `R:artifacts/scenario-baseline.json`, `R:artifacts/variant-comparison.json` |
| 5 | Scale of the fixture | A whole-vehicle topology, not a toy file | **21 ECUs / 5 networks / 39 routes / 1 provider**; pinned zonal contract **6 declared nodes**, ids match the module; **192 timed rows + 84 discrete rows** over 7 declared waveforms; `guard 196 / catalogued 125 / unregistered 0` | `R:artifacts/reference-vehicle-demo.json` (`record.configuration`), `oaif-zonal-topology.json` (`declared_node_count`, `declared_node_ids_match_module`), `signal-outputs-summary.json`, `R:steps/s12c-tooling-surface.log` |
| 6 | The interface contract, honestly | The OAIF gates pass **and say what they do not mean** | `PASS: OAIF 7.0.0 at 1afe7507…, **10 verified schemas**`; `PASS: **459/459** portable cases; portable contract cases only; no runtime qualification or product acceptance`; WP13 canonical JSON byte-identical over **12** examples, **5** invalid stimuli refused, canonical profile = "`OAIF canonical JSON (specification/core.md section 2, not RFC 8785)`" | `R:101-119`, `R:steps/s12-oaif-gates.log`, `R:artifacts/wp13-export-reimport.json`; `OAIF:README.md:3,23,34,38,40,50` |
| 7 | Refusals are the feature | Invalid input is rejected with a named cause, not swallowed | non-40-hex `--source-commit` → **exit 2**; tampered archive digest → **exit 2** `archive digest or size mismatch`; invalid OAIF declaration → **exit 1** `PARSE_REFUSE`; composed automotive stack → `verdict NOT_QUALIFIED, cutover NOT_AUTHORIZED, acceptance NOT RUN` | `R:656-671`, `R:steps/s11a-bad-commit.log`, `s11b-tampered.log`, `s04-refuse.log`, `s09d-automotive-stack.log:24,38` |
| 8 | Console surface | A single dispatcher over a frozen catalog | **148** catalogued tools / **125** executable / **23** not reachable from the console / **14** aliases; `zarc list` prints **140** lines; wheel **2 662 835 B**, sha256 `f0ead9b1df2639…` | `ZARC:src/engineering/tooling/catalog.py:29-257` (`ALIASES` at `260-278`), `R:steps/s12c-tooling-surface.log`, `R:artifacts/console-list.txt`, `R:206-216` |
| 9 | Studio, provisionally | The UI path runs under software rasterization — and no pixel was reviewed | smoke **49 checks**; visual matrix **51 checks / 66 frames** over 6 viewports × 11 workspaces, every row `NOT REVIEWED; captured for inspection`; control census **ids 1 008 / controls 676**; Studio suites **4 048 tests / 4 020 pass / 0 fail / 28 skipped** in two batches (**2 223** and **1 825**, the latter re-measured alone at 1 802 pass / 23 skipped in 20.1 s on this host); `acceptance: NOT RUN` on both reports | `S:run.json`, `S:visual-matrix-run.json`, `S:commands.txt:55-73`; `S:run.json:5`, `S:visual-matrix-run.json:5` — **all of §9 is provisional, see `known-limitations.md` §6** |
| 10 | What is still owed | Owner acts, not engineering tasks | **6 of 6** candidate branches now pushed at their RC tips (re-measured 2027-01-01, see `known-limitations.md` B4/B6), but **no tag and no Release** for the paired set; published releases still point at the previous baseline tag for **4 of 6** repos (OAIF alone at 7.0.0 with **0 assets**); requirements **382/382** `DRAFT` + `Evidence NOT RUN`; SRS **1 183/1 183** `DRAFT` + `NOT RUN`; evidence claims **44** with **0** in-tree bindings and **3** external bindings; VHL review **0 of 12**; `PRD-059-version-tag-gap` = `OPEN_OWNER_DECISION` | `P:7,17`; `M:27-28,93`; `ZARC:simulation/evidence-claims.json:12,17-18`; `ZARC:README.md:46`; `ZARC:docs/governance/release-identity-2026-12-25.json:349-356` |

## The numbers ledger (use verbatim, or do not use)

| Value | Source | May be read as | Must not be read as |
| --- | --- | --- | --- |
| 35 / 34 / 0 / 1 | `R:742-746` | step ledger of one recorded run | capability coverage; 143 of 148 catalogued tools were not exercised (2 of 12 domains touched) |
| `all_identical true`, `5/5`, `REFERENCE_MODEL_PASS` | `R:2-37` | determinism of a **modeled** clock on a `SYNTHETIC_HOST` | real-time behaviour, hardware timing, product acceptance |
| `modeled` / `SYNTHETIC_HOST` | `R:artifacts/scenario-baseline.json:94`, `R:artifacts/h0/report.md:17` | claim class and host class | any physical claim |
| 459/459 portable cases | `R:101-119` | the gate's own stdout, quoted whole | conformance (`OAIF:README.md:34`; `M:65`) |
| `C0` | `R:artifacts/traceability.json` `conformance`, `ZARC:docs/architecture/baseline.json:76` | declared conformance level, `claims_evidence: false` | a conformance verdict |
| `closure BLOCKED`, `traceable 2 / unresolved 2` | `R:artifacts/traceability.json` | honest trace state of the H0 workspace | a trace failure of the product; it is a `PASS` step whose payload is BLOCKED (`known-limitations.md` §2 V1) |
| `PARTIAL` runtime / `NOT RUN` hardware | `P:27,29` | the estate's own axis split | progress metric |
| 2 662 835 B / `f0ead9b1…` | `R:206-216` | the wheel built and installed **offline from a dirty tree** at `3405d046` | a published artifact (nothing is published at 7.0.0 for ZARC) |
| 140 | `R:artifacts/console-list.txt` | commands printed at this tip | commands printed at this tip; **not** commands that work — 2 of the earlier 139-entry census completed from an installed wheel, and the guides carry dated corrections at `ZARC:docs/guides/installation.md:179-196` |
| 382 / 1 183, all `DRAFT`, all `Evidence NOT RUN` | `M:27-28`; re-counted from `ZARC:docs/requirements/requirements.csv` | requirement scale plus its open state | satisfied requirements |

## Slide 11 (keep it in the deck, read it out)

This demonstration **does not establish**: OAIF specification conformance; runtime functionality of a
product on target silicon; hardware, HIL, physical-timing or GPIO readback qualification; independent
or third-party review of any recorded result; product acceptance, "which stays `NOT RUN` on every
document this run emitted" (`R:94-99`). Independently restated by the paired manifest (`P:60-66`) and
by the contract repo's own governance: "A technical check is evidence of only what it measures";
"An agent's authorship or a maintainer identity in a Git commit is not independent review"
(`OAIF:GOVERNANCE.md:5,9`).

## Three things to say before anyone asks

1. **The determinism result depends on a repair that was uncommitted at the pinned revision** — it
   landed in `58d59e9d`, one of 8 commits after `3405d046` (`R:748-752`; `git log --oneline
   3405d046..HEAD`). Quote the result with the commit range, not as a clean-checkout repro.
2. **The Studio evidence set is provisional.** The directory's own manifest states "Every recorded byte
   count and digest had gone stale against the files in this directory" (`S:manifest.json:176-177`), and
   the Studio tip moved four times during drafting (now `ee424404`).
3. **Two artifacts disagree on `workspace_read_only`** — `R:artifacts/h0/report.md:28` prints `True`,
   `R:artifacts/workspace-inspection.json:374` prints `false`. Name the field, show both, and do not use
   the adjective "read-only" on a slide (`known-limitations.md` §3 X1).

## Asks to close the meeting (each maps to `known-limitations.md` §5)

| Ask | Owner-only because | Blocker id |
| --- | --- | --- |
| Cut `v7.0.0` at a revision whose consolidated verdict is green and bind a Release to it | "This lane was not authorised to tag or publish" | B1 |
| Sign the requirements baseline against a named tag (`3.0.0-draft.1` → tagged) | `approval_change_request: NONE … approval is blocked on owner action` | B2 |
| Push the five unpulled RC branches; decide OAIF-verification's verifier bytes of record | publication acts | B4, B7 |
| Provision a Linux host with Renode 1.17.1 / Zephyr SDK 0.17.2 / Buildroot / QEMU / SIL Kit 5.0.8 and let artifacts land in-tree | the register's own blocker text | B9 |
| Decide the deferred CI items (`release-staging.yml`, composite-action hoist, `synthetic-soak` trim) | recorded "deferred, owner decision" | B10 |
