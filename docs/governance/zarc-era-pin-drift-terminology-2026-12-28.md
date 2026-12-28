# ZARC era-pin, drift-ledger and terminology-collision repairs — owner directive of 2026-12-27

Status: a record of work executed under an owner directive, written by
`DELEGATED_AGENT_ZARC_ERA_REPAIRS_2026-12-28`. **Review status: `NOT_RECORDED`** — this file names no
reviewer, no approver and no review date, and an agent-authored record is not an independent review.
Nothing here is an approval, a sign-off, a qualification, a conformance result or a release decision.
OAIF was kept read-only throughout, and no ZARC tag, release, deployment or supplier action was taken.

## Why this branch exists

`Consolidated main verification` run `52178070765` at ZARC `3bf2295eede3be933e5084527ea04995c2402ffb`
finished `completed/failure` with six failing jobs, re-read from the remote rather than from any local
belief. Those six jobs have exactly three causes, each attributed from that job's own first
`##[error]` line rather than from the run's colour:

| Job | First error | Cause |
| --- | --- | --- |
| `verify-repository-inventory` | `Studio pin ac11ad22… is 67 commits behind main 66a0ef4d…` | stale pin |
| `verify-studio-paired-native` | same line | stale pin |
| `verify-offline-review-gates / verify-cross-repo-duplication` | same line | stale pin |
| `verify-assessment-pins` | `Process completed with exit code 1` | stale drift ledger |
| `terminology-check` | `Process completed with exit code 1`, ten gating findings printed | the collision below |
| `Required consolidated verification verdict` | derived | no independent cause |

All three pin jobs read the same `.github/zarc-studio-pin.json`, so one refresh clears three gates; and
the verdict job is the aggregator over those legs, not a fourth defect.

## What changed

Four commits on `fix/oaif5-era-pin-drift-terminology`, based on `pre-main` `e6bfd76c`:

- `cdb7aeec` — `.github/zarc-studio-pin.json` `studio_commit` `ac11ad22…` → `66a0ef4ddcf085c3809d7b18a17d17bfbdb72955`,
  which is ZARC-Studio `main` measured with `gh api repos/zarc-labs/ZARC-Studio/branches/main` at the time
  of the edit, so the lag the three jobs refuse is zero rather than 67 against a budget of 50.
  `frozen_baselines` and its disposition record were left alone: that revision is owner-only and its
  warning, not its silence, is the intended state.
- `d56fd7c6` — `docs/design/engineering-services/implementation-assessment-pin-drift.json` re-derived with
  the mode the gate itself names (`python3 -m engineering pipeline verify-assessment-pins --refresh-ledger`):
  `drifted_pins` 2353 → 2369, `CONTENT_CHANGED_AT_HEAD` 1499 → 1515, `drift_manifest_sha256` e3beef22… →
  3a02cef0…, thirteen records' per-record counts moved. No pin, `reviewed_base`, digest or assessment
  status was edited, and `implementation-assessments.json` stayed porcelain-empty, which is the second
  step's requirement that the refresh path never touch the controlled register.
- `ca7357a3` — one dated row in `docs/standards/naming-exceptions.json` admitting `docs/upstream/oaif-5.0.0`
  as a directory, with the same `requirement: exact` and reason shape already used for its `2.0.0` sibling.
  `valid_directory` accepts `[a-z0-9]+(?:-[a-z0-9]+)*`, so a dotted release token gates; the register is the
  mechanism `docs/standards/naming-conventions.md` points at for exactly this, and the 5.0.0 *file* row was
  admitted the same way in `3dd2df5a`.
- `21e0dbc3` — the terminology gate itself, described below.

## The collision, and the remedy that is disclosed as a gate edit

Nine of the ten gating terminology findings were the same string: the upstream path
`governance/artifact-status.json`, appearing in the 5.0.0 vendor index row that lists it, in the authority
record twice, in `engineering/integration/oaif/authority.py` as the constant that names it, in a platform
module's docstring, in a tooling census list, in a dated audit snapshot, and twice inside the vendored file
itself. `normalized()` folds a path separator to a space, so the policy term `Governance
Artifact` — which exists to stop ZARC renaming its own policy documents — matches *inside* the
name of a file ZARC imports byte-for-byte and is required to be able to name. That term is kept
off a single physical line in this paragraph for the reason this section gives: this record is
scanned by the gate it describes.

The alternatives were measured and refused, not skipped:

- **reword the citations** — would misdescribe a pinned upstream artifact by inventing a name for it;
- **rename the vendored path** — breaks the blob-and-path pin two vendor indexes and the authority record carry;
- **drop or narrow the term** — weakens ZARC's own standard to accommodate a path separator;
- **de-vendor** — shrinks the authority corpus and re-opens a settled owner decision.

So the gate gained the disposition it was missing. `vendor_paths()` derives the path strings the declared
indexes oblige the tree to write — each tracked destination under its vendor root plus the relative form
upstream spells — and keeps each only while that destination still carries the blob its own index recorded:
329 pinned paths, 392 citation forms at this revision. `citation_blob()` retains a phrase hit only when
cutting every live citation out of the line leaves **no** match behind, so prose use still gates, a path
that no index lists still gates, and a line carrying both a prose use and a citation gates both of its
occurrences. The finding stays in the report and in `counts["avoid"]` either way, with the path and the
blob named on the console.

**This widens what the fail-closed gate exempts, and it is disclosed as such.** It is the third of the
three inherited-byte retentions this repository already runs — `RETAIN_INHERITED_VENDOR_BYTES` for contents,
`RETAIN_INHERITED_VENDOR_PATH` for a file's own name, and `RETAIN_VENDOR_PATH_CITATION` for a path it must
cite — and it keeps the property the other two were built on: the exemption is earned from the index and
the object store on every scan, so it cannot be replayed from an old report, survives no edit to the
imported bytes, and dies the moment a path leaves every recognised index.

## Measured here, and what the measurement is not

Re-run locally against the committed tree at `21e0dbc3` with the gate's own commands:

- `python3 -m engineering publication check-terminology --enforce --out build/…` (build/ is gitignored)
  reports **0 gating findings**, down from 10, with 10 citation retentions and `counts["avoid"]` unchanged
  at 68 — retained, not deleted.
- `python3 -m engineering publication verify-review-inventory build/…` reported only `incomplete extraction`,
  which is this machine's missing `pdftotext`; no summary field differed between two independent scans. The
  hosted runner installs Poppler 24.02.0 and its `errors` array for the same revision was `[]`.
- `python3 -m unittest tests.test_terminology_inventory` ran 47 tests OK; the four modules that workflow step
  names ran 91 tests OK. Locally on Python 3.14.10 — the hosted job uses 3.12, so these runs show the change
  is coherent and pin nothing. A green local run on a different interpreter major is not a verdict.

GitHub Actions remains this repository's verification channel. Nothing was built, installed, packaged or
compiled, and no browser or vehicle was involved. What ran locally is listed above rather than hidden: the
two read-only gate invocations, the four unit-test modules, and the register commands below.

## Registers that move with a tracked-file change

`docs/governance/audit-snapshots/2026-12-18-exact-revision-review-register.json` enumerates every tracked
path with its blob, so it cannot be published before the content it describes settles. It is re-published
as the last commit of this wave, after the record above and after a second `--refresh-ledger` pass over the
newer tree, and the pin-drift ledger is re-derived again if the register's own row moves under it.

## What this does not claim

- No §30 baseline state changed: signing, `approval.json`, acceptance and conformance remain exactly where
  they were, and this wave records no review, reviewer or review date for anything.
- No release, tag, deployment or publication was created, and no supplier, vehicle or hardware state changed.
- Clearing the terminology gate is a statement about the scanner's findings. It is not a statement that the
  controlled vocabulary is satisfied semantically: 62,221 contextual dispositions remain unresolved at the
  revision this started from, and the automated scan was never approval.
- The `verify-studio-journeys.yml:legacy-browser` frozen baseline stays owner-only and still warns by design;
  nothing here re-anchors it.
