# ZARC 7.0.0 RC — 5-minute evaluator script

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

**Record class: AGENT EXECUTION RECORD.** Not a review, not an approval, not a certification, not
product acceptance, not hardware qualification.

**Every beat below is a step whose recorded verdict is `PASS` in
`ZARC:docs/verification/demo-run-7.0.0-2027-01-01/run-manifest.json`.** No skipped step and no
`NOT RUN` step is used as a demo instruction. The one `NOT RUN` step in the run
(`s11c-prereq`, `R:run-manifest.json:684-694`) appears only in the closing honest-limits line.

Paths: `R` = `ZARC:docs/verification/demo-run-7.0.0-2027-01-01`. Run from the ZARC checkout.
On this host **there is no `python` binary** — use
`/tmp/zarc-700/venv/bin/python` as recorded (`R:run-manifest.json:75, 80`).

| Beat | Time | Step id | Verdict |
| --- | --- | --- | --- |
| 0 setup | 0:15 | `s01-revision` | PASS |
| 1 identity | 0:35 | `s02e-version` | PASS |
| 2 synthetic project | 0:45 | `s03a-vehicle` | PASS |
| 3 admit / refuse | 1:15 | `s04-admit-semantic-library`, `s04-refuse` | PASS, PASS |
| 4 determinism | 1:00 | `s05-baseline` ×3 | PASS |
| 5 exchange end-to-end | 0:45 | `s09a-h0-demo`, `s10a-verify-package` | PASS |
| 6 OAIF gates | 0:20 | `s12-oaif-gates` | PASS |
| 7 refusal holds | 0:15 | `s11b-tampered` | PASS |
| close | 0:15 | — | — |

---

## Beat 0 — pin what you are about to claim (0:15)

```sh
cd /run/media/sharp/white/projects/zarc/ZARC && git rev-parse HEAD
```
**Expected, verbatim** (`R:steps/s01-revision.log`):
```
3405d0461864b96f803c1029a6dc201d7c90207f
```
> If your tip differs, say so: the RC tip moved **7 commits** after this run measured
> `3405d046` — it is now `3f39a2ea…` (`git log --oneline 3405d046..HEAD`), and the run itself
> recorded that the tree moves under the lane (`R:run-manifest.json:165`). Everything below is a
> record of `3405d046`, not of your tip.

## Beat 1 — one line proves three separate namespaces (0:35)

```sh
/tmp/zarc-700-lane-c/venv/bin/zarc --version --json
```
**Expected, verbatim** (`R:steps/s02e-version.log`; artifact `R:artifacts/console-version.json`,
sha256 `9ca90cba11023d4f77f586f702129827ffbbfa2f13b1ec730b61349e95d55660`):
```json
{"product": "7.0.0", "requirements_revision": "3.0.0-draft.1", "source_commit": "3405d0461864b96f803c1029a6dc201d7c90207f", "surface": "checkout"}
```
**Say:** product version and requirements revision are different fields, and the `oaif/*` format
identifiers are a third namespace again — "a data-format identifier namespace, not the product
version axis and not the requirements axis" (`R:run-manifest.json:90`).
**Do not say** that `surface: checkout` means a clean tree: the tracked tree was **DIRTY (2 files)**
at this step (`R:steps/s01-revision.log`, `R:run-manifest.json:748-752`).

## Beat 2 — a whole-vehicle synthetic project loads in ~0.1 s (0:45)

```sh
/tmp/zarc-700/venv/bin/python -m engineering.simulation.reference_vehicle_demo \
  > artifacts/reference-vehicle-demo.json
```
Step `s03a-vehicle`: exit 0, wall **0.117 s** (`R:run-manifest.json:286-290`).
**Expected, verbatim from the artifact** (`R:artifacts/reference-vehicle-demo.json`):
```json
    "acceptance": "NOT RUN",
    "conformance": "C0",
```
and from `record.configuration`:
```json
      "authority": "CALLER_PINNED_NOT_AUTHENTICATED",
      "configuration_check": "PASS",
      "ecu_count": 21,
      "execution": "NOT RUN",
      "network_count": 5,
      "provider_count": 1,
      "route_count": 39,
      "topology": "whole-vehicle-functional-fixture"
```
**Say:** 21 ECUs, 5 networks, 39 routes loaded and checked in a tenth of a second.
**Say, in the same breath:** `configuration_check: PASS` is a **topology** check. `execution` is
`NOT RUN`, `acceptance` is `NOT RUN`, conformance is `C0`, and the authority on the pinned
configuration is `CALLER_PINNED_NOT_AUTHENTICATED` — you supplied the pin, nothing authenticated it.

## Beat 3 — admission is a decision, and refusal is a first-class output (1:15)

```sh
/tmp/zarc-700/venv/bin/python -m engineering oaif native-admit artifacts/semantic-library
```
**Expected, verbatim** (`R:steps/s04-admit-semantic-library.log`; same shape for
`artifacts/engineering-package` and `artifacts/module-set`, both `PASS`):
```json
{"commit": "1afe750752a7501aa4808703b4e66c90703f5c52", "outcome": "ADMIT", "release": "7.0.0", "scope": "document admission only; no product acceptance", "sourceSha256": "5dc908c4bf60cfc967883dd392d46f84f40d5962de9401d6dd438e2e40fb5f4c"}
```
```sh
/tmp/zarc-700/venv/bin/python -m engineering oaif native-admit \
  R/artifacts/invalid-declaration.json
```
**Expected:** exit **1**, and verbatim
(`R:steps/s04-refuse.log`):
```json
{"commit": "1afe750752a7501aa4808703b4e66c90703f5c52", "outcome": "PARSE_REFUSE", "release": "7.0.0", "scope": "document admission only; no product acceptance", "sourceSha256": "6f8820728ebf506eece59b6bd58d6e98dab75690ac5af1012689ff5374c1b652"}
```
**Say:** the tool names the pinned spec commit it judged against, and it refuses instead of
guessing. `ADMIT` means the document is admissible against that pinned grammar.
**Do not say** `ADMIT` means conformance, quality or acceptance — the tool's own output says
`document admission only; no product acceptance`, and OAIF itself says
"schema admission alone is insufficient" (`OAIF:README.md:23`).

## Beat 4 — the same model, three processes, identical bytes (1:00)

```sh
for r in baseline rerun1 rerun2; do
  /tmp/zarc-700/venv/bin/python -m engineering.simulation.genesis_reference_scenario \
    --source-commit 3405d0461864b96f803c1029a6dc201d7c90207f \
    --out R/artifacts/scenario-$r.json
done
```
**Expected, verbatim** (`R:steps/s05-baseline.log`, and identically for the other two):
```
Genesis reference scenario evidence: …/artifacts/scenario-baseline.json
```
**Then show the measured comparison** (`R:run-manifest.json:2-37`): `all_identical: true`, and each
of the three runs reports
```
"checks_passed": "5/5", "evaluation_verdict": "REFERENCE_MODEL_PASS"
```
with the same `file_sha256` `058ba9c3c01401bb7a1bdd39a3d22148052e5e5cb1578bb61d7b41f1f89851a0`
and the same `evidence_digest` `sha256:20f8dc2be27d6176e81cd2604096ce344f4019b777ffaafb5b00d3f0a308b0e9`.

**Say, precisely:** three separate interpreter processes produced byte-identical evidence for an
integer logical clock — 12 ticks × 100 ms (`R:artifacts/signal-outputs-summary.json` → `clock`).
**Say next:** `REFERENCE_MODEL_PASS` is a pass of a **reference model** on a `SYNTHETIC_HOST`.
It is not runtime functionality and not timing. The scenario's own limitation block states
"integer logical clock only; no CPU emulation, no firmware image, no emulator process"
(`R:artifacts/variant-comparison.json` → `limits`).
**Required caveat for this beat:** the `scenario_definition_digest` shown here is meaningful only
because of a source repair that was **uncommitted at `3405d046`** and landed later in `58d59e9d`
(`R:run-manifest.json:166-178`; verified: `git grep subsystem_parameters 3405d046…` finds nothing).
Do not claim a clean checkout of `3405d046` reproduces it.

## Beat 5 — export → verify, with the honest verdict pair (0:45)

```sh
/tmp/zarc-700/venv/bin/python -m engineering exchange demo --out artifacts/h0
```
**Expected, verbatim** (`R:steps/s09a-h0-demo.log`; step wall 0.464 s):
```
H0-01 PASS (oracle match: True)
H0-02 PASS (5/5 stimuli)
H0-03 PASS (oracle match: True)
H0-04 PASS
Traceability closure: BLOCKED (acceptance NOT RUN)
Package PKG-H0-53414C1F484F verification: PASS
Overall: PASS
```
```sh
/tmp/zarc-700/venv/bin/python -m engineering exchange verify-package --package artifacts/h0-package
```
**Expected, verbatim tail** (`R:steps/s10a-verify-package.log`):
```json
  "claims": "PASS",
  "configuration_id": "CFG-H0-001",
  "conformance_level": "C0",
  "findings": [],
  "integrity": "PASS",
  "missing_artifacts": [],
  "package_id": "PKG-H0-62BFAB199E82",
  "verdict": "PASS"
```
**This is the beat that shows engineering discipline, so deliver it as a pair, not as "PASS".**
`Overall: PASS` and `closure: BLOCKED` are both true: 4 requirements, **2 traceable, 2 unresolved**,
acceptance state `NOT RUN` (`R:artifacts/traceability.json` → `counts`, `closure`,
`acceptance_state`). Conformance stays **`C0` — no product verdict**, stated in the package itself
(`R:artifacts/h0-package/README.md:5`). The report's own framing
(`R:artifacts/h0/report.md:8-11`): "This is a synthetic local input check. It is not system
acceptance, an independent handoff, or physical evidence."

## Beat 6 — the OAIF gates, and what they refuse to claim (0:20)

```sh
/tmp/zarc-700/venv/bin/python -m engineering oaif authority
```
**Expected, verbatim** (`R:steps/s12-oaif-gates.log`):
```
PASS: OAIF 7.0.0 at 1afe750752a7501aa4808703b4e66c90703f5c52, 10 verified schemas
```
Companion gate, verbatim (`R:run-manifest.json:101-119`):
```
PASS: 459/459 portable cases; portable contract cases only; no runtime qualification or product acceptance
```
**Say:** the gate prints its own limit. **Do not say** 459/459 is conformance —
"459/459 is ZARC-executed portable contract cases, not a conformance claim"
(`R:run-manifest.json:95`), and OAIF's `release.json` records
`independentReview: not-performed-owner-review-accepted`
(`ZARC:docs/traceability/paired-release-manifest-7.0.0-2027-01-01.json` →
`gate_scope_separation.conformance`).

## Beat 7 — tamper with the archive and watch it fail closed (0:15)

```sh
/tmp/zarc-700/venv/bin/python -m engineering exchange verify-archive \
  --archive R/artifacts/h0-archive.bin \
  --archive-sha256 0000000000000000000000000000000000000000000000000000000000000000 \
  --manifest-sha256 357d0675e3525a6184fad9e34ac38bac8577e282ce008f69391ea272d1bb1112
```
**Expected:** exit **2**, stderr verbatim (`R:steps/s11b-tampered.log`):
```
error: archive digest or size mismatch
```
Contrast with the honest run, `s10c-verify-archive` `PASS` (`R:steps/s10c-verify-archive.log`):
`"interpretation": "PASS"` alongside `"acceptance": "NOT RUN"`, `"independent_review": "NOT RUN"`
and `"semantic_loss": "NOT ASSESSED beyond scoped package verification"` on the same document.

## Close (0:15) — say the limits before they are asked for

> "35 steps, 34 `PASS`, 0 `FAIL`, 1 `NOT RUN` (`R:run-manifest.json:742-747`), one Linux host,
> `SYNTHETIC_HOST`, no board, no physical bus. This run does **not** establish OAIF conformance,
> runtime functionality on target silicon, hardware/HIL/timing qualification, any independent
> review, or product acceptance — those five are the run's own words
> (`R:run-manifest.json:94-99`). Conformance is `C0`. Every requirement row in both registers is
> still `DRAFT` / `Evidence=NOT RUN` (382 of 382 ZARC, 1 183 of 1 183 master SRS;
> `ZARC:docs/traceability/demo-scope-matrix-7.0.0-2027-01-01.md:31-34`)."

---

## Timing note for the operator

Four recorded steps print **nothing** to stdout — `s03b-zonal`, `s06-signals`, `s07-recording`,
`s08-variants` all show an empty `--- stdout ---` block in their logs
(e.g. `R:steps/s03b-zonal.log`, `R:steps/s06-signals.log`). Their evidence is the **artifact file**,
so have `artifacts/signal-outputs-summary.json`, `artifacts/recording-replay.json` and
`artifacts/variant-comparison.json` open in a second window before you start; otherwise those legs
look like silent no-ops.

**If you lose time, cut Beat 2 and Beat 6.** Beats 3, 4, 5 and 7 are the four that show judgement
(admits *and* refuses, identical bytes, `PASS` beside `BLOCKED`, fails closed) rather than volume.

## Two things this script must never be summarised as

- Not a conformance certificate. Conformance here is **`C0`** on every emitted document
  (`R:artifacts/package-verification.json`, `R:artifacts/h0/report.md`), and `C0` explicitly carries
  "no product verdict".
- Not runtime or hardware evidence. `physical_timing` is `NOT ASSERTED` on both the signal summary
  and the SocketCAN artifact (`R:artifacts/signal-outputs-summary.json`,
  `R:artifacts/socketcan-exchange.json`), and `native_ecu_execution` is `NOT RUN`.
