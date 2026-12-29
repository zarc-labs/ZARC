# Emulator evidence scope and retained-artifact status


Commit pin: c8e5fabbe92a03237879eb3819d53eeb5c8d43bd
**Audit findings addressed:** ZARC-REV-000003 (P2, simulation evidence scope) and
ZARC-REV-000006 (P3, undocumented Renode platform and prerequisite guards).
**Basis revision:** the commit this document is recorded against; the gate re-resolves
every bound revision from git on each run.
**Status:** remediation complete for the documentation and gate scope; the Linux
campaign demonstration remains an open external blocker. See §4.

## 1. Measured retention state

`simulation/` tracks no `build/` directory and no `.jsonl`, `.tsv`, `.mf4` or `.dat`
artifact. Every emulator result quoted in this repository's documentation therefore
resolves to one of three things, recorded in `simulation/evidence-claims.json`:

| Resolution | Meaning | Count at this revision |
| --- | --- | --- |
| `retained_in_tree` | A tracked artifact file whose SHA-256 the register records and whose bytes the gate re-hashes | **0** |
| `external_ci_run` | An explicit hosted run id plus a revision that resolves in this git history; labelled `RETAINED EXTERNALLY - NOT REPRODUCIBLE IN-TREE` | **3** |
| `unretained_narration` | A result the authoring session observed, reworded so it no longer asserts evidenced completion; carries the `no retained artifact` qualifier | **7** |

Counts in this table are register entries. 2026-12-29 correction: `external_ci_run`
became 3 when the four-transport bus-campaign sentence in
`simulation/virtual-communication/README.md` was registered as `SEC-044` and bound to
hosted run `52522792804`, and `unretained_narration` is recorded as 7 rather than the 6
printed here before that date — re-measuring the register at this document's own basis
revision `c8e5fabb` gives 7 entries, across 7 distinct documents, every anchor carrying
the qualifier, so no predicate reproduces 6.

Acceptance criterion for ZARC-REV-000003 — "every simulation completion claim resolves
to an archived artifact digest recorded in-tree" — is **not** met in the strong form,
because no emulator artifact is archived in-tree and this remediation must not create
one that was not produced by an emulator. What is met is the enforceable half: every
completion claim now resolves to either a real in-tree digest or an explicit run +
revision binding, and a claim that resolves to neither fails the gate.

## 2. The gate

`src/engineering/tooling/simulation/simulation_evidence_claims.py`

```sh
PYTHONPATH=src python -m engineering.tooling.simulation.simulation_evidence_claims --root .
```

It scans `simulation/**/*.md` and
`docs/verification/vhl-physical-replacement-review.md`, lexes completion claims and
numeric CI/job/artifact references, and fails when:

- a detected claim has no register entry, a register entry's anchor vanished, or the
  line recorded for a still-matching anchor moved;
- a register classification no longer matches what the current wording asserts, so
  deleting a `no retained artifact` qualifier or a binding marker re-opens the gate;
- a completion claim has neither an in-tree artifact binding nor an explicit run +
  revision binding — an unspecific or "we ran it somewhere" claim never passes;
- a binding's run id is not 6-20 digits, its revision is not 7-40 hex, its revision does
  not resolve to a commit in this repository, or its workflow file is absent;
- an in-tree artifact is untracked, missing, or its recorded SHA-256 differs from its bytes;
- an external binding does not declare `reproducible_in_tree: false` and does not carry the
  `RETAINED EXTERNALLY - NOT REPRODUCIBLE IN-TREE` status token in the bound document.

An entry is identified by the exact text of its anchor, so the `line` field is derived
bookkeeping that any prose edit above a claim invalidates. Rather than counting lines by
hand, a documentation change reconciles it with:

```sh
PYTHONPATH=src python -m engineering.tooling.simulation.simulation_evidence_claims --root . --refresh-lines
```

The refresh only writes a line for an anchor that still matches exactly one detected
claim, and it never edits prose. It cannot register a new claim, resolve an ambiguous
anchor, or rewrite a classification, so a claim whose wording changed still fails the
gate after a refresh and has to be re-decided by a reader.

`tests/simulation/test_simulation_evidence_claims.py` proves each rejection with negative
fixtures, including a completion claim with no binding, a binding to a nonexistent
revision, a malformed run reference, and a refresh that leaves a reworded claim failing.

### What the gate cannot do

It is offline. It validates the **form** of a run reference and the **existence** of the
bound revision; it never confirms that a hosted run happened, that it succeeded, or that
the artifacts it retained match the claim built on them. A successful GitHub Actions run
is a development check, not evidence of product readiness.

## 3. ZARC-REV-000006 — platform and prerequisite documentation

The audit cited `src/engineering/simulation/renode/lab.py:280`; that path does not exist.
The Linux-only guard is `simulation/renode/lab.py:280-281`
(`parser.error("Use a Linux host or Linux virtual machine")`), repeated as
`require(sys.platform.startswith("linux"), ...)` in
`src/engineering/simulation/p01_demo.py:44`.

`simulation/renode/README.md` now states the guard locations, the exact pins (Renode
1.17.1, Zephyr v4.2.0 workspace, Zephyr SDK 0.17.2 `arm-zephyr-eabi`, `west`,
`qemu-system-aarch64`, SIL Kit 5.0.8, Buildroot, `sha256sum`, `ip`, `sudo`), the clean-tree
requirement, and that no successful campaign is evidenced in-tree. `simulation/renode/virtual-lab.md`
carries the same statement at the runner's point of use.

## 4. Open blocker — do not close this from a Windows host

**Part two of the ZARC-REV-000006 acceptance criterion, "the Linux path is demonstrated
once with retained evidence", is NOT satisfied by this change and could not be.**

- The remediation host is Windows 11 (win32, x64). The guard rejects the campaign before
  any tool lookup.
- `renode`, `renode-test`, `qemu-system-aarch64`, `sil-kit-registry` and `west` were
  confirmed absent on that host. Renode 1.17.1, Zephyr SDK 0.17.2, Buildroot, QEMU and
  SIL Kit 5.0.8 were not installed and were not downloaded to fake a run.
- No emulator was executed. No artifact was synthesized, hand-written or reconstructed,
  and none was committed as though an emulator had produced it.

To close the remaining criterion, on a Linux host with the pinned toolchain:

1. `simulation/renode/install-sdk.sh`, then a clean `west` workspace at Zephyr v4.2.0.
2. `python simulation/renode/lab.py --case smoke --zephyr-workspace … --renode … --sdk … --output …`
   from a clean tracked tree.
3. Commit the campaign summary and the named raw captures under a tracked evidence path,
   record each SHA-256 plus the exact `git rev-parse HEAD` in
   `simulation/evidence-claims.json` as a `retained_in_tree` binding, and reference the
   binding marker from the document that states the result.
4. `python -m engineering.tooling.simulation.simulation_evidence_claims --root .` must pass,
   and `tests/simulation/test_simulation_evidence_claims.py` must show the in-tree count
   rising above zero.

Until then, treat every emulator statement in this repository as either an externally
retained historical report or a host-side unit-test narration, never as a demonstrated
native campaign.
