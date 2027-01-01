# ZARC 7.0.0 RC — Quickstart (install + first run on *this* host)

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

**Record class: AGENT EXECUTION RECORD — not a review, not an approval, not a product
acceptance, not a certification, not hardware qualification.**
Source of every "measured" line below: `docs/verification/demo-run-7.0.0-2027-01-01/run-manifest.json`
and the step logs / artifacts beside it (ZARC repo root
`/run/media/sharp/white/projects/zarc/ZARC`).

**Citation convention.** `ZARC:<repo-relative-path>:<line>`, `Studio:<path>:<line>`,
`OAIF:<path>:<line>` (read at the pinned commit, see below). `R` abbreviates
`ZARC:docs/verification/demo-run-7.0.0-2027-01-01`. Anything not traceable to a file is marked
`NOT ESTABLISHED`.

**This page separates three things in every table, and they are never merged:**

| Axis | Meaning | Best value measured here |
| --- | --- | --- |
| Conformance | schema/contract-surface agreement | `C0` only — no C1–C3 evidence resolves (`R:../..:docs/traceability/demo-scope-matrix-7.0.0-2027-01-01.md:83`) |
| Runtime functionality | a product actually executing | `PARTIAL` — synthetic reference-model path only (`ZARC:docs/traceability/paired-release-manifest-7.0.0-2027-01-01.json` → `gate_scope_separation.runtime_functionality`) |
| Hardware qualification | board / bus / timing | `NOT RUN` — no board, no physical CAN, no serial link (`paired-release-manifest…json` → `gate_scope_separation.hardware_qualification`) |

---

## 0. Host facts you need before typing anything

These are measurements, not assumptions. They decide which commands work.

| Fact | Measured value | Source |
| --- | --- | --- |
| OS / arch | `Linux-7.0.0-56-generic-x86_64-with-glibc2.43`, `x86_64` | `R:run-manifest.json:73-74, 67-71` |
| Interpreter used for the run | `/tmp/zarc-700/venv/bin/python`, **CPython 3.14.4** | `R:run-manifest.json:80-81` |
| **There is no `python` binary on this host** | `/tmp/zarc-700/pyshim` supplies one | `R:run-manifest.json:75` |
| `pytest -p xdist` is broken here | `INTERNALERROR KeyError WorkerController` while exiting 0 → all suites ran **serially** | `R:run-manifest.json:76` |
| Absent optional prerequisites | `torch`, `tkinter`, no `google-chrome`/`chromium`/`chromium-browser` (only `/usr/bin/firefox`) | `R:run-manifest.json:39-70`; `R:artifacts/missing-prerequisites.json` |
| ZARC revision the run executed against | `3405d0461864b96f803c1029a6dc201d7c90207f` on `release/7.0.0-rc` | `R:run-manifest.json:753`; `R:steps/s01-revision.log` |
| Current RC tip while this page was written | `3f39a2ea3d8cc578158f48f45cbb54c2eff65e3d` — **moved by 7 commits after the run measured `3405d046`** | `git rev-parse HEAD`; `R:run-manifest.json:165` (`revision_note`) |
| Tree state at run time | tracked tree **DIRTY, 2 files**: `docs/guides/installation.md`, `src/engineering/simulation/genesis_reference_scenario.py` | `R:run-manifest.json:748-752`; `R:steps/s01-revision.log` |

> **Read this before you demo the determinism leg.** The determinism result in §3 depends on a
> source repair that was **uncommitted at the revision the run pinned**. Verified directly:
> `git grep -c subsystem_parameters 3405d046… -- src/engineering/simulation/genesis_reference_scenario.py`
> returns nothing (exit 1), while `git log 3405d046..HEAD -- <same file>` names
> `58d59e9d Put subsystem parameter values into the pinned scenario snapshot`. The file the run
> cited (`R:run-manifest.json:166-178`, `root_cause_fixes`, lines 211–247) is therefore a
> **working-copy dependency at `3405d046`, a committed fact only at `58d59e9d` and later**.
> Do not present the determinism claim as reproducible from `3405d046` alone.

---

## 1. Prerequisites

From `ZARC:README.md:11-12` and `ZARC:docs/guides/getting-started.md:22-27`:

- A **full** Git checkout of the history (not a shallow clone) — enforced via
  `ZARC:src/engineering/cli.py` root resolution (`ZARC:docs/guides/surface-prerequisites.md:19`).
- Python **3.10+** (`ZARC:pyproject.toml` `requires-python`; floor row at `ZARC:docs/guides/installation.md:90`).
- OpenSSH (`ssh-keygen`) for the governance gates; Poppler (`pdftotext`) for PDF/terminology gates
  (`ZARC:docs/guides/getting-started.md:24-26`).
- Node.js optional, website only (`ZARC:docs/guides/getting-started.md:26`).

Optional surfaces on **this** host: `torch`, `tkinter`, Chrome/Chromium are absent, so the
capabilities they gate stay `NOT RUN` — see `known-limitations.md`, items E1–E4.

---

## 2. Install — the exact sequence the run executed (all steps `PASS`)

Two different products exist and they are not interchangeable
(`ZARC:docs/guides/installation.md:14-24`): a **source checkout** runs the gate surface; an
**installed wheel** runs the console dispatcher plus the two offline OAIF reads and, as measured,
**nothing else** (`2 of 139` completed from a wheel outside a checkout —
`ZARC:docs/guides/getting-started.md:12-16`, `ZARC:docs/guides/installation.md:163-176`).

### 2a. Checkout route (use this for anything below "first run")

```sh
cd /run/media/sharp/white/projects/zarc/ZARC
export PYTHONPATH="$PWD/src:$PWD"     # PowerShell: $env:PYTHONPATH = "$PWD/src;$PWD"
```

Both lines are transcribed from `ZARC:README.md:27` (and the Windows form from the same line).
No flag is invented anywhere on this page; each command below is either a recorded run step or a
line read from a repo file.

### 2b. Console-entrypoint route — recorded steps `s02a`…`s02f`, every one `PASS`

| # | Command (as recorded) | Measured status | Measured result |
| --- | --- | --- | --- |
| 1 | `git ls-files -z \| tar --null -cf - -T - \| tar -xf - -C /tmp/zarc-700-lane-c/srccopy` | `PASS` | exit 0; copy completed; `pyproject` present `True` (`R:run-manifest.json:196-212`) |
| 2 | `python -m pip wheel --no-deps --no-build-isolation -w <dist> <srccopy>` | `PASS` | `zarc_engineering-7.0.0-py3-none-any.whl`, **2 662 835 bytes**, sha256 `f0ead9b1df2639e1be6b757db2f9c668ba327f0373101f405cd9b42c3142ab48` (`R:run-manifest.json:213-223`) |
| 3 | `python -m venv <venv>` | `PASS` | exit 0 (`R:run-manifest.json:224-234`) |
| 4 | `python -m pip install --no-index --no-deps <wheel>` | `PASS` | exit 0, offline, no index (`R:run-manifest.json:235-251`) |
| 5 | `zarc --version --json` | `PASS` | exit 0 → see transcript below (`R:run-manifest.json:252-268`) |
| 6 | `zarc list` | `PASS` | exit 0; **140 command lines** across 12 domains (`R:artifacts/console-list.txt`, counted; `R:run-manifest.json:269-285`) |

Substitute `python` with the interpreter that exists on this host (`/tmp/zarc-700/venv/bin/python`,
per `R:run-manifest.json:80`), because bare `python` is absent (`R:run-manifest.json:75`).

**Verbatim output of step 5** (`R:steps/s02e-version.log`, `R:artifacts/console-version.json`,
sha256 `9ca90cba…d55660`):

```json
{"product": "7.0.0", "requirements_revision": "3.0.0-draft.1", "source_commit": "3405d0461864b96f803c1029a6dc201d7c90207f", "surface": "checkout"}
```

This single line is the **three-namespace proof**: product version, requirements revision and the
`oaif/*` data-format identifiers stay separate fields
(`R:run-manifest.json:88-93`; `ZARC:docs/traceability/paired-release-manifest-7.0.0-2027-01-01.json`
→ `identity_namespaces.separation_rule`).

> **Two caveats you must state out loud if you show this line.**
> 1. `surface` is `checkout` although the wheel was installed in step 4: the wheel was built from a
>    tree that was **dirty** (`R:run-manifest.json:748-752`), and `git ls-files`-style copying takes
>    the working-copy bytes, not the committed blobs.
> 2. `R:run-manifest.json:196-212` records `tracked paths copied 3706`. **3706 is not a tracked-file
>    count.** `R:run_demo.py:190-191` counts `(SCRATCH/'srccopy').rglob('*')`, which includes
>    directories. Reproduced at `3405d046`: 3 423 tracked files + 283 directories = **exactly 3 706**.
>    Quote "3 423 tracked files", not "3 706 paths".

---

## 3. First run — five minutes of real output

Every command below is a recorded step whose verdict is `PASS`.

**Step 1 — deterministic synthetic scenario (three separate processes).**

```sh
/tmp/zarc-700/venv/bin/python -m engineering.simulation.genesis_reference_scenario \
  --source-commit 3405d0461864b96f803c1029a6dc201d7c90207f \
  --out artifacts/scenario-baseline.json
```
Expected, verbatim from `R:steps/s05-baseline.log`:
`Genesis reference scenario evidence: …/artifacts/scenario-baseline.json`

Measured across `s05-baseline` / `s05-rerun1` / `s05-rerun2`: `all_identical: true`; each run reports
`checks_passed 5/5` and `evaluation_verdict REFERENCE_MODEL_PASS`, with identical `file_sha256`
`058ba9c3…851a0`, `evidence_digest` `sha256:20f8dc2b…8b0e9`, `transcript_sha256` `sha256:a7e51448…02697`,
`scenario_definition_digest` `sha256:85cc5cbd…629820` (`R:run-manifest.json:2-37`).
**Clock is `SYNTHETIC_HOST`, claim class `modeled`** (`R:artifacts/h0/report.md:16`;
`R:artifacts/variant-comparison.json` → `explanation`). Determinism of a model is not runtime
functionality and not hardware timing.

**Step 2 — refuse invalid input, and show that the refusal is the feature.**

```sh
/tmp/zarc-700/venv/bin/python -m engineering.simulation.genesis_reference_scenario \
  --source-commit deadbeef --summary
```
Expected: exit **2**, stderr verbatim
`Genesis reference scenario refused: a 40-hex source commit is required for traceable evidence`
(`R:steps/s11a-bad-commit.log`; step verdict `PASS` at `R:run-manifest.json:656-666`).

```sh
/tmp/zarc-700/venv/bin/python -m engineering oaif native-admit artifacts/invalid-declaration.json
```
Expected: exit **1**, stdout `… "outcome": "PARSE_REFUSE", … "scope": "document admission only; no
product acceptance" …` (`R:steps/s04-refuse.log`).

**Step 3 — OAIF gates (contract surface only).**

```sh
/tmp/zarc-700/venv/bin/python -m engineering oaif authority
```
Expected, verbatim: `PASS: OAIF 7.0.0 at 1afe750752a7501aa4808703b4e66c90703f5c52, 10 verified schemas`
(`R:steps/s12-oaif-gates.log`, `R:run-manifest.json:101-119`). Companion gate:
`PASS: 459/459 portable cases; portable contract cases only; no runtime qualification or product acceptance`
(`R:run-manifest.json:101-119`, `contract_gate.stdout_verbatim`). **459/459 is a portable-corpus count,
not a conformance claim** (`R:run-manifest.json:94-99`).

**Step 4 — H0 exchange demonstration end to end.**

```sh
/tmp/zarc-700/venv/bin/python -m engineering exchange demo --out artifacts/h0
```
Expected, verbatim from `R:steps/s09a-h0-demo.log`:

```
H0-01 PASS (oracle match: True)
H0-02 PASS (5/5 stimuli)
H0-03 PASS (oracle match: True)
H0-04 PASS
Traceability closure: BLOCKED (acceptance NOT RUN)
Package PKG-H0-53414C1F484F verification: PASS
Overall: PASS
```
`Overall: PASS` and `closure: BLOCKED` are **both** true and must be shown together. See
`known-limitations.md` §2.

---

## 4. Screenshot placeholders

Rule for this page: a `SCREENSHOT:` line may point only at an evidence file that **exists on disk
today**. No placeholder points at a capture nobody has taken.

### 4a. ZARC CLI legs — no screenshots, use verbatim transcripts

The ZARC side of this run produced text evidence only. Every CLI step above is already a
transcript; the file to quote (or to render as a terminal image later) is the step log named in
each block. There are **zero** ZARC-side screenshot artifacts in `R:artifacts/`, so any "terminal
screenshot" in the sponsor pack would be a **new capture** — mark it as such.

### 4b. ZARC-Studio legs — existing images, reusable with no new capture

All five live in `Studio:evidence/browser-demo-2027-01-01/` and each has a recorded byte count and
sha256 in that directory's `manifest.json` (re-checked against disk at 15:08 on 2027-01-01 —
all 11 entries matched at that instant).

SCREENSHOT: `Studio:evidence/browser-demo-2027-01-01/demo-center.png` — Demo Center open on the
shipped product, guide list **before** the flagship run (caption verbatim from
`run.json` → `demoArtifacts[0].caption`; 244 147 bytes, sha256 `284b5a18b355…`).

SCREENSHOT: `Studio:evidence/browser-demo-2027-01-01/demo-flagship-export.png` — Demo Center
**after** the flagship report export download (`run.json` → `demoArtifacts[2].caption`;
252 181 bytes, sha256 `e065d08101b7…`).

SCREENSHOT: `Studio:evidence/browser-demo-2027-01-01/vehicle.png` — the vehicle workspace render at
desktop size; provenance note says "byte-identical in 8 run directories … so the capture is
reproducible" (`manifest.json` → `provenance`; 956 459 bytes, sha256 `01ec01819ee7…`).

SCREENSHOT: `Studio:evidence/browser-demo-2027-01-01/mobile.png` — 390×844 full-page vehicle capture,
mobile reach; provenance note says this byte pattern occurs **only** in `build/browser/studio-gGA9T5`
(`manifest.json` → `provenance`; 881 685 bytes, sha256 `aafa8cff7b1b…`).

SCREENSHOT: `Studio:evidence/browser-demo-2027-01-01/command-search-filtered.png` — command search
with a filter applied, mapped by the smoke check
`categorized-command-search-and-keyboard-navigation` (`run.json` → `checks`); 245 778 bytes,
sha256 `2003a9a9be28…`; "byte-identical in 8 run directories".

**Reusable vs new — the honest count.**

| Need | Existing file? | Action |
| --- | --- | --- |
| Studio demo centre / export / vehicle / mobile / command search | yes, 5 PNGs above | reuse, no capture |
| Studio 66-frame × 6-viewport visual matrix | **report only** (`visual-matrix-run.json`, 66 `visualReview` rows with digests); the frames themselves are in `build/browser/studio-2rfJPc/` and are **uncommitted** (`Studio:evidence/browser-demo-2027-01-01/commands.txt:110-112`) | new capture, or link the digests |
| ZARC terminal transcripts | text only, no PNG | new capture if an image is wanted |
| Anything labelled "GPU" or "real rendering" | **NOT ESTABLISHED** | cannot be captured on this host — `run.json` → `renderer "WebGL2"`, `telemetryLine "WebGL2 · 2 · software-minimum · authored reference geometry · low"`; software rasterization only |

**Mandatory caption on every Studio image**, quoted from
`Studio:evidence/browser-demo-2027-01-01/manifest.json` → `honesty[0]`:
"Screenshots are captures of the running product under software rasterization: not GPU
qualification, not render qualification, not an accessibility audit, and NOT REVIEWED by a human."
Every `visualReview` row carries the same review state, verbatim
`"NOT REVIEWED; captured for inspection"` (`visual-matrix-run.json`).

> **Provisional — say so in the deck.** This directory is being regenerated by another workstream
> while this page is written. Observed directly: `manifest.json` was 3 128 bytes at 14:15 recording
> `runDir build/browser/studio-C1DJpY`, `commands.txt` 4 495 bytes, `visual-matrix-run.json`
> 83 153 bytes; at 15:08 the same file was 14 123 bytes recording `runDir
> build/browser/studio-gGA9T5` / `matrixRunDir studio-2rfJPc`, `commands.txt` 8 937 bytes,
> `visual-matrix-run.json` 83 687 bytes. The new manifest's own
> `inventory_correction_2027-01-01` states "Every recorded byte count and digest had gone stale
> against the files in this directory". Re-verify byte counts and digests immediately before
> publishing anything that quotes them.

---

## 5. What this quickstart never establishes

Quoted from `R:run-manifest.json:94-99` (`not_established_by_this_run`) — reproduce all five lines
in any material built from this page:

1. "OAIF specification conformance -- 459/459 is ZARC-executed portable contract cases, not a
   conformance claim"
2. "runtime functionality of a product on target silicon"
3. "hardware, HIL, physical-timing or GPIO readback qualification"
4. "independent or third-party review of any recorded result"
5. "product acceptance, which stays NOT RUN on every document this run emitted"

Plus the run's own scope sentence, `R:run-manifest.json:179`, and OAIF's boundary at the pinned
commit: "OAIF is a contract-only specification for portable engineering information"
(`OAIF:README.md:3`), "No ZARC or ZARC-Studio consumer interoperability, physical qualification or
runtime realization is asserted by this contract-only release candidate" (`OAIF:README.md:40`), and
"An agent's authorship or a maintainer identity in a Git commit is not independent review"
(`OAIF:GOVERNANCE.md:9`).
