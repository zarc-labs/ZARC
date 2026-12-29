# Python tooling layout

The repository is a source-checkout engineering framework. The Python product
modules in `src/engineering/` and portal modules in `src/website/` retain
their existing public interfaces; native runtime, simulation fixtures, and
regression tests remain in their existing trees.

## Canonical locations

| Domain | Location | What lives there |
| --- | --- | --- |
| requirements | `src/engineering/tooling/requirements/` | verification and generation tools for the requirements baseline |
| architecture | `src/engineering/tooling/architecture/` | architecture verifiers and trace generators |
| verification | `src/engineering/tooling/verification/` | repository-wide verification gates and inventories |
| dependencies | `src/engineering/tooling/dependencies/` | SBOM, pin and advisory gates |
| evidence | `src/engineering/tooling/evidence/` | evidence collection and reporting |
| governance | `src/engineering/tooling/governance/` | task register, approval and review-record gates |
| pipeline | `src/engineering/tooling/pipeline/` | assessment and reconciliation gates |
| quality | `src/engineering/tooling/quality/` | the gates that measure this catalog and the Python coverage claim |
| studio | `src/engineering/tooling/studio/` | studio installation and portability tools |
| publication | `src/engineering/tooling/publication/` | site and publication verifiers |
| simulation gates | `src/engineering/tooling/simulation/` | **verification tools for** VHL/simulation evidence (`vhl_orchestrator`, `verify_model_scope`, …) |
| simulation library | `src/engineering/simulation/` | **the product-side simulation code** (CAN, telemetry, twin, reference hosts). Not a tool directory; nothing in it is a registered command |
| Existing pipeline | `src/engineering/pipeline/` | the pre-existing pipeline modules carried at their original path |

The two "simulation" rows are different trees with different jobs. The tooling
row is a gate over evidence; the library row is the thing that evidence is about.
Only the tooling row is in the catalog.

The explicit catalog in `src/engineering/tooling/catalog.py` maps each supported
operation to one canonical module and distinguishes executable commands from
libraries. There are no compatibility entry points or standalone Python scripts
in the former tools directory. CI setup scripts and dependency manifests live
under `.github/scripts/` and `.github/dependencies/`. Historical review
identities are never re-pinned merely because a file was moved.

## Supported entry points and internal scripts

`executable=True` in the catalog has one meaning: the module carries a real
top-level `if __name__ == "__main__":` guard **and** is reachable as a
`zarc`/`python -m engineering` command. A module with a guard but no catalog
entry is an *internal script*: runnable, but not a supported interface, and no
promise is made about its arguments, output or stability.

That boundary is a gate, not a convention:

```sh
python -m engineering quality verify          # or
python -m engineering.tooling.quality.check_tooling_surface
```

It enumerates every guarded module under `src/engineering/` by AST parse and
requires each to be either catalogued or listed in
`src/engineering/tooling/quality/uncatalogued-modules.json`. The register is the
reviewed exception list: one entry per module, a `reason`, and `exercised_by` —
the test files that reference it, taken from a scan of `tests/`, or the literal
`["NONE"]` when the scan found nothing. A guarded module that is not registered
fails the gate; so does a register entry whose module has been deleted, has lost
its guard, has since been catalogued, or claims a test that no longer names the
module. Regenerate candidate entries with
`--scaffold` and review the diff. Never paste scaffold reasons you have not read.

The gate also closes the other half of the boundary, over the tooling tree itself, which
is what makes completeness machine-checked instead of conventional. A module directly
under `src/engineering/tooling/<domain>/` must carry a catalog entry -- the same boundary
`tests/test_tooling_layout.py::test_inventory` asserts, so the gate is never the looser of
the two -- and a module deeper in a nested package under a domain must at least sit inside
the transitive import closure of a registered command. That catches a newly added
`tooling/<domain>/*.py` file even when it carries no `__main__` guard and would therefore
be invisible to the guard census. The rule needs no exemption list: measured at `27994bcd`, all 128
modules under the tree qualify, and no entry of the exclusion register names a module under
`engineering.tooling.`. The census keys are `tooling_modules` and
`tooling_modules_unregistered`.

The census is emitted, not remembered. From the checkout root with `PYTHONPATH=src`:

```sh
python -m engineering.tooling.quality.check_tooling_surface
```

```json
{
  "catalog_entries": 132,
  "catalog_executable": 109,
  "exclusion_register_entries": 60,
  "guarded_and_catalogued": 109,
  "guarded_modules": 169,
  "schema": "zarc.uncatalogued-modules/1",
  "tooling_modules": 128,
  "tooling_modules_unregistered": 0
}
```

Output above measured at `27994bcd` on 2026-12-24 (the gate also prints `scan_root`, the absolute
path of the checkout, which is elided here). Read as: the catalog holds 132 entries of which 109 are
executable; `src/engineering/` holds 169 modules with a real `__main__` guard, 109 of them catalogued
and 60 excluded by the register. The same paragraph was written at `d22d54fa` with 115 entries, 95
executable and 155 guarded modules; that figure is kept in the branch history rather than restated as
current. At base `38927068` the catalog held 112 entries;
the three added here are `review_register`, `check_tooling_surface` and
`measure_coverage`, and `src/engineering/` held 467 Python files against 470 at that revision and 545
at `27994bcd`. The
guarded census at base was not re-measured, so no before/after is claimed for it.
Those 60 sit in
`src/engineering/simulation/` (37), `src/engineering/platform/` (9),
`src/engineering/local_exchange/` (10), `src/engineering/integration/` (2),
`src/engineering/services/` (1), plus the one `src/engineering/__main__.py`
launcher. Those five script-holding trees plus the launcher account for every
entry. The four product packages `src/engineering/platform/`,
`src/engineering/services/`, `src/engineering/simulation/` and
`src/engineering/integration/` hold 335 modules and 49,058 lines of Python
between them at `27994bcd`. The gate prints the live census; treat the numbers above as the
measurement behind this paragraph, not as an invariant.

Re-measured at `6c5da93c` on 2026-12-28 after the GENESIS command surface landed: the catalog
holds 143 entries of which 121 are executable; `src/engineering/` holds 190 guarded modules,
121 catalogued and 69 excluded by the register; all 141 modules under
`src/engineering/tooling/` are registered or reachable. The eight new commands are
`genesis-capture`, `genesis-deployment`, `genesis-diagnostics`, `genesis-scenario` and
`genesis-virtual-replacement` under `simulation`, and `oaif6-candidate`, `oaif6-can-binding`
and `oaif6-data-projection` under `oaif`; each is a thin forward (via
`engineering.tooling.module_forward`) onto the underlying module's own `argparse` front end,
so the JSON reports and their `NOT RUN` / `NOT_ESTABLISHED` tokens stay the underlying
module's. The nine new register rows cover the guarded modules under
`src/engineering/simulation/` and `src/engineering/integration/oaif/` that the wrappers
forward to, plus `engineering.simulation.p01_interactive_cli`, which was landing without
either a catalog entry or an exclusion; the rows came from the gate's own `--scaffold`
scan, reviewed, and no older reviewed entry was rewritten.

Re-measured by the docs lane (Z-WP15) on 2026-12-28. One revision stamp above is wrong, and it is
the stamp rather than the figures: the paragraph beginning "Re-measured at `6c5da93c`" reports 143
entries, 121 executable, 190 guarded modules, 121 of them catalogued and 141 modules under
`src/engineering/tooling/`. Measured at `6c5da93c` the catalog holds 135 entries of which 113 are
executable. All five of the quoted figures match `152a926e` -- the merge that landed the eight
commands that paragraph names -- exactly, so the reading is real and its label is one merge early.
The sentence is kept as written; the correction is recorded here rather than in place.

At `3f922db8` the same measurements give 145 entries, 123 executable, 193 guarded modules with 123
catalogued, 69 register exclusions, and 144 modules under `src/engineering/tooling/` -- one of which
is reachable by no command: `engineering.tooling.evidence.wp14_register_binding`, which the WP14
binder landed guarded at the command-shaped depth without a catalog entry. This lane registered it
as `zarc evidence wp14-register-binding` rather than exempting it or moving the file, so at the
docs-lane tip the census is 146 entries, 124 executable, 124 of the 193 guarded modules catalogued
and zero unregistered tooling modules. See
[the candidate surface guide](../governance/oaif6-candidate-surface-guide-2026-12-28.md) section 3
for what that command reports and what it explicitly does not measure.

These counts were re-derived from the definitions the gate documents in
`src/engineering/tooling/quality/check_tooling_surface.py` (`has_main_guard`, `scan_guarded`,
`scan_tooling_modules`, `import_closure`) applied to catalog ASTs and to `git ls-tree` and
`git show` blobs read per revision. No gate was executed in this lane, so the numbers above are
this lane's own measurement, not the gate's printed census.

Re-measured by the inventory lane on 2026-12-29 at `74d2eac1`, with the gate itself rather
than by hand: `python -m engineering.tooling.quality.check_tooling_surface --scaffold --report
src/engineering/tooling/quality/uncatalogued-modules.json`, then the same module without
`--scaffold` for the census below. The catalog holds 146 entries of which 124 are executable;
`src/engineering/` holds 196 modules with a real top-level `__main__` guard, 124 of them
catalogued and 72 excluded by the register (124 + 72 = 196); all 144 modules under
`src/engineering/tooling/` are registered or reachable, so `tooling_modules_unregistered` is
zero. The three guarded modules the census counted and the register did not carry were
`engineering.platform.native-adaptive.verify_capture`,
`engineering.platform.native-score.check_capture` and `engineering.platform.xil_native`. The
first two are spelling rather than new code: `aef07ffc` renamed
`src/engineering/platform/native_adaptive/` to `src/engineering/platform/native-adaptive/`
and `native_score/` to `native-score/` to satisfy the naming gate, register keys are dotted
module names derived from those paths, and the rename therefore has to be carried through by
re-running the generator instead of being patched into the file. The third is genuinely new:
`src/engineering/platform/xil_native.py` landed guarded in `8c842d16` and reached neither a
catalog row nor an exclusion until this regeneration. Grouped by the package holding the
script, the 72 exclusions sit in `src/engineering/simulation/` (44),
`src/engineering/local_exchange/` (10), `src/engineering/platform/` (10),
`src/engineering/integration/` (2), `src/engineering/integration/oaif/` (2),
`src/engineering/services/` (1), one each in the renamed script trees
`src/engineering/platform/native-adaptive/` and `src/engineering/platform/native-score/`,
plus the `src/engineering/__main__.py` launcher; those nine groups sum to 72.

One limit of that generator has to be named here because two of the rows above depend on it.
The evidence scan indexes identifier tokens (`[A-Za-z_][A-Za-z0-9_]*`) and requires a file to
name both the module segment and its parent package segment, so a directory whose name
contains a hyphen can never appear as a token.
`.github/workflows/verify-adaptive-native.yml:65` runs
`src/engineering/platform/native-adaptive/verify_capture.py` verbatim, and
`.github/workflows/verify-score-native.yml:65` runs
`src/engineering/platform/native-score/check_capture.py`, yet both register rows carry
`"invoked_by": []` and the scaffold reason "no catalog entry, no test reference and no
.github reference found by this gate's scan". That sentence reports what this scan can see;
it is not a claim that nothing invokes the module. Widening the token matcher is the gate
owner's decision and was not taken in this lane, so no evidence was invented here and no
scaffold row was hand-written either: every entry in the register is the generator's output
at this revision.

## Developer interface

From the checkout root, set `PYTHONPATH` to include `src` and the root
(see README). Run:

```sh
python -m engineering --help
python -m engineering list
python -m engineering requirements verify
python -m engineering architecture trace --check
python -m engineering dependencies audit --help
python -m engineering dependencies check-campaign-pins --help
python -m engineering publication build --output build/requirements-site
python -m engineering quality verify
python -m engineering exchange --help
python -m engineering simulation genesis-capture --help
python -m engineering oaif oaif6-candidate --help
```

A `-h`/`--help` request is answered without running anything. The dispatcher
forwards the flag when the target module builds its own `argparse` parser, so you
see that module's real option list, and prints the command's usage itself when the
module declares no parser, because such a module would otherwise read `--help` as an
ordinary argument and return a gate verdict nobody asked for. Tokens after a `--`
separator are data for the command and are forwarded untouched.
`tests/test_tooling_catalog_reachability.py` measures the rule over the whole
executable catalog.

`dependencies check-campaign-pins` is listed here on purpose. The module has
always had a `__main__` guard and CI has always invoked it by raw module path,
but the catalog flagged it `executable=False`, so the dispatcher answered
`Unknown ZARC command` for the one command a full-campaign run depends on.
`tests/test_tooling_catalog_reachability.py` now reconciles every flag against
the guard that actually exists, in both directions.

## Report destinations

Catalogued commands that write a report take an explicit destination, resolve a
relative destination against the repository root rather than the working directory,
accept a destination outside the working tree, and refuse a destination only when it
is a tracked file or a new file inside a tracked directory; `build/` stays open, and
every command that writes a single report file has a route that writes nothing.

`engineering.output_policy` carries that rule once, and
`tests/test_output_policy.py` measures it over the catalog. Before it, seventeen
commands each refused every destination outside `<tree>/build`, several of them against
`Path.cwd()`, so an audit checkout, a read-only worktree or two revisions reported in
parallel could not run them; `pipeline generate-implementation-register`,
`pipeline merge-assessment-batches`, `pipeline reconcile-assessment-identities`,
`pipeline reconcile-assessment-pins` and `quality source-quality` still write a register
directory as soon as their destination is parsed, and are recorded as the remaining
debt in that test rather than as commands that honour the rule silently.

`engineering.tooling.governance.review_register` decides whether a content change needs a
follow-up commit, because the register rows every tracked path. A **commit-bound**
register reproduces a named commit, so it can only be published *after* the content it
describes: measured at `dd5561e5`, 24 of the last 60 non-merge `main` commits touched
nothing else. A **tree-bound** register (`--staged`) reproduces the tree that carries it
and names no commit, so one commit can hold both the change and its register:

```sh
PYTHONPATH=src python -m engineering.tooling.governance.review_register \
  --write --staged --replace-existing --date YYYY-MM-DD
git add docs/governance/audit-snapshots/2026-12-18-exact-revision-review-register.json
git commit
PYTHONPATH=src python -m engineering.tooling.governance.review_register --check
```

Stage the content first: the rows come from the index, and anything added after the
publish still reads as drift. Both bindings are read back from a commit object, so neither
can attest bytes that were never committed — `tests/test_review_register_currency.py`
holds the case that proves it.

## Installed surface

The `zarc` console script is `engineering.cli:main`, so it uses this same
dispatcher. Previously the dispatcher hard-refused every command unless it could
derive a source checkout from its own file location, and an installed script —
which lives under `site-packages`, never above a checkout — therefore could not
run anything at all, while `docs/guides/python-tooling.md` documented the
commands as available. That has been repaired:

* a **module-backed** command (`-m engineering.tooling.…`) dispatches from either
  surface. In an install it runs with the ambient environment and the current
  working directory; no checkout `PYTHONPATH` is injected.
* a **file-backed** command — `requirements verify`, which executes
  `docs/verify_requirements.py`, a repository file no wheel ships — fails with
  exit code 2 and a message naming the missing file and the alternative, instead
  of a blanket refusal that no installed user could satisfy.
* individual commands still read repository documents. Running one from an
  install outside a checkout will fail in that command's own terms; the
  dispatcher no longer pre-empts that with a layout error.

`tests/test_distribution_packaging.py` proves the wheel *declares* the console
script and that its target is installed. Executing the installed script is a
different claim and is made by a CI step against the built wheel, because this
repository does not build or install locally.

Dated note 2026-12-28 (Edition 6 candidate, `3f922db8`): that wave added fifteen
`src/engineering/` modules, and only one of them is a command. MEASURED, all fifteen
names are absent from `src/engineering/tooling/catalog.py` at the tip they landed on; the
fourteen others are libraries and none may be documented as a `zarc` verb, because
`tests/test_tooling_catalog_reachability.py::DocumentedCommandCurrencyTests` refuses a
documented command the catalog does not serve. The exception is the Z-WP14 register binder,
which arrived as a guarded module sitting directly under `tooling/evidence/` — the one depth
the exclusion register cannot cover — and was registered rather than exempted:

```sh
python -m engineering evidence wp14-register-binding
```

Registering it promises the dispatcher path and nothing else. The module reads source text,
writes no file (measured: zero `open(` calls in `engineering/tooling/evidence/wp14_register_binding.py`),
cannot raise a register tier, and its report keeps `measurement`, `independent_review` and
`acceptance` at `NOT RUN` with `budget_verdict: NOT ASSESSED`. See
[Edition 6 candidate surface](../governance/oaif6-candidate-surface-guide-2026-12-28.md) §2.5.

The same wave added a script outside the installed surface entirely:
`simulation/virtual-lab/surface_report.py` is the consumer that makes
`engineering.simulation.scenario_snapshot` and `engineering.simulation.virtual_lab_surface`
reachable from a command rather than only from a test, and it is checkout-only because the
repository-root `simulation/` tree falls outside `where = ["src"]`. Run it as
`python simulation/virtual-lab/surface_report.py --help` with `PYTHONPATH=src`; it is not a
catalog entry, not a console script, and has no hosted invocation.

## Coverage measurement

`python -m engineering quality measure-coverage`
(or `python -m engineering.tooling.quality.measure_coverage`) is the Python
coverage gate. It runs a **bounded, explicitly named** set of fast unittest
modules — the `SELECTED_TESTS` tuple in that file, no discovery — under
coverage.py, reads the line-coverage total out of coverage.py's own JSON report,
and writes `build/coverage/coverage.json` plus `build/coverage/coverage-gate.json`
with the verdict, the measurement and the floor comparison.

Rules the gate enforces rather than describes:

* `[tool.coverage.run]` in `pyproject.toml` is passed to coverage.py as its
  config file, so that table is read rather than decorative. Deleting it would
  change what the gate measures; the recommendation is to keep and use it, which
  is what this gate does.
* the floor lives in `src/engineering/tooling/quality/coverage-floor.json`. It
  may rise (`--ratchet`) and may never fall; `--bootstrap` fills an unrecorded
  slot once and refuses if a floor already exists.
* zero collected tests, an unloadable selected module, a non-green selected set,
  a missing coverage.py and an unrecorded floor are all **refusals** (exit 2),
  never passes. A gate that cannot measure says so.

Status of the number: **NOT MEASURED as a floor.** The gate was run on the review
host and it **refused** (exit 2, `build/coverage/coverage-gate.json` verdict
`REFUSED`, reason "the selected test modules are not green: 0 errors, 1 failures"):
`tests.test_generate_test_command_map` is red because
`docs/verification/test-command-map.md` does not yet list the test modules that
arrived with this gate. A refusal writes no number, so
`src/engineering/tooling/quality/coverage-floor.json` ships with
`"status": "NOT MEASURED"` and `line_floor: null`, and the gate keeps refusing
until CI establishes the baseline.

One defect found while re-checking that refusal, and corrected in this branch: the
measurement path called `coverage.Coverage.json_report(output=...)`. The parameter has
never been called `output` -- coverage.py 7.18.0 takes `outfile` and raises `TypeError`
on `output` -- so the refusal above was reached only because the gate bails out before
reporting; on a green selection it would have crashed instead of producing a number. The
fake backend in `tests/test_coverage_measurement_gate.py` had the same wrong signature,
which is why 18 green unit tests never noticed. The fake now mirrors the real signature
and asserts it rejects an unknown keyword.

The gate is also the producer, not a third verdict: it writes
`build/coverage/coverage-document.json` in the shape
`engineering.tooling.verification.structural_coverage_gate.evaluate` consumes, validated
by that module's own `lines()` and hashed by its `digest()`, so the existing evaluators
can score this measurement without a second coverage format existing. Those evaluators
are not invoked here because they require a reviewed plan whose build, execution and
coverage records are each sha256-pinned to a source commit; fabricating those pins to
call them would produce a verdict with no provenance.

Two measured facts belong with that. The host has coverage.py **7.18.0**, while
`.github/dependencies/verification-requirements.txt` pins `coverage==7.16.2` with
a hash — that lock named 7.6.12 when these two facts were first recorded, and
Dependabot #1517 moved it on 2026-12-19 — and when these two facts were first recorded
no workflow installed that file at all, so neither version was what an
enforced number would come from. Separately, an exploratory run over sixteen of
the seventeen named modules (the red one excluded, so **not** the selection's own
measurement) reported `percent_covered` 2.45 over 45,575 statements in 470 files.
That is a size signal, not a floor: it says this bounded selection exercises very
little of `engineering`, and the baseline should be established in the CI
environment that pins the toolchain. On the native side the existing `--coverage`
usage in `verify-native-core.yml` is the C compiler flag for `gcov` over one file
with no threshold assertion, so no native percentage is recorded either.

## Where the gate runs

Issue #1663 was never that the arithmetic was missing. It was that no admitted
environment invoked the gate at all, so its refusal could not clear and a floor could
not exist. The `verify-coverage-ratchet` job of
`.github/workflows/verify-offline-review-gates.yml` is the leg that closes that: it
installs the pinned lock with `--require-hashes --only-binary=:all: --no-deps`, runs
`tests/test_coverage_measurement_gate.py`, then runs the gate and maps its three exit
codes without flattening them.

* `0` -- measured at or above the committed floor.
* `1` -- a **measured regression** below the floor, or a candidate that would lower it:
  hard failure, because a ratchet that tolerates a drop is a chart.
* `>=2` -- refused, meaning nothing was measured. With a floor already committed this is
  a hard failure (a red selection, an absent tool, an unparsable report). With no floor
  committed it is the correct state, so the job instead writes a `--bootstrap`
  **candidate** under `build/coverage/` and uploads it under the run-upload name
  `zarc-coverage-ratchet-evidence`.

That candidate is the whole bootstrap path. The number in it was written by the gate from
its own measurement on the pinned toolchain, so adopting a floor means committing that
file -- never typing a percentage into a JSON document. Once `line_floor` holds a number
the check branch governs every consolidated run and the candidate branch stops executing.
`tests/test_coverage_measurement_gate.py::AdmittedInvocationTests` pins the leg's
presence, its `--require-hashes` install of the lock and the absence of any
`continue-on-error` or `|| true`, so deleting the step fails a test instead of silently
returning to an unwired gate.

Status of the number after this wiring: **still NOT MEASURED as a floor.** The committed
`src/engineering/tooling/quality/coverage-floor.json` keeps `line_floor: null` until the
first green admitted run establishes it, and
`tests/test_coverage_measurement_gate.py::FloorAndRatchetTests.test_shipped_floor_makes_no_claim`
asserts that it stays that way, so no revision can ship a percentage nobody measured.

## Static quality tooling

There is **no** formatter, linter or type checker configured anywhere in this
repository. Measured at base `38927068`: `ruff`, `flake8`, `mypy`, `black`,
`isort` and `pylint` each appear in zero configuration, requirement or workflow
files (the only nominally-related hits are the word `pyright` inside licensing
text for vendored JavaScript, which is not a Python type-checking setup). There
is no `pre-commit` configuration and no `[tool.ruff]`/`[tool.mypy]` table in
`pyproject.toml`.

Nothing is enforced, so the honest substitute is a measurement. Return-type and
parameter annotation density, computed by AST parse of every `*.py` file in each
tree (parameters excluding `self`/`cls`):

| Tree | Files | Functions | Return-annotated | Parameters | Parameter-annotated |
| --- | --- | --- | --- | --- | --- |
| `src/engineering/` | 470 | 3,235 | 12% | 5,804 | 10% |
| `src/engineering/tooling/` | 123 | 884 | 17% | 1,469 | 15% |
| `src/engineering/simulation/` | 162 | 1,189 | 3% | 2,040 | 4% |
| `src/engineering/pipeline/` | 7 | 40 | 0% | 63 | 0% |
| `tests/` | 527 | 4,878 | 1% | 1,437 | 3% |
| `src/engineering/tooling/quality/` (new in this change) | 3 | 24 | 100% | 41 | 100% |

What *is* enforced is a whitespace and encoding census:
`src/engineering/tooling/verification/source_quality.py` rejects trailing
whitespace, tab indentation, CRLF inside a file and a missing final newline, and
`.gitattributes` fixes LF. That catches formatting damage but not undefined
names, unreachable code, wrong argument counts or type errors. A new file that
passes every gate here can still be wrong in all four ways; the `quality`
package above is annotated at 100%/100% because it was written under this
finding, not because anything checks it.

This is a **documented known gap awaiting an owner decision**, not a fixed item.
The options and their real costs:

1. **Adopt `ruff` as a lint+format gate only on new and touched files.** Cost:
   one pinned requirement, one workflow step, and a per-PR diff-scope rule.
   Buys undefined-name and unused-import detection immediately. Risk: none to
   existing behaviour. This is the smallest honest step.
2. **Adopt `ruff`/`black` repo-wide.** Cost: a sweep over every Python file in
   `src/engineering` and `tests` — count them with
   `find <tree> -type f -name '*.py' | wc -l`, which measured 545 and 595 at
   `cd1940d1` — colliding with every concurrent branch in this programme and
   swamping the review register's change detection with formatting noise.
   Deferred deliberately.
3. **Adopt `mypy` gradually.** Cost: at 12%/10% annotation density, `mypy` on
   `src/engineering` is red by default; it needs a per-module allowlist and
   several weeks of annotation raising, which is a work package rather than a
   configuration change.
4. **Do nothing and keep this section as the record.** Cost: the density numbers
   above stay the only statement about static quality, and every claim about
   "clean code" remains unenforced.

Which of these the repository adopts is an owner decision. No tool is claimed to
be enforced here that is not.

## Review and validation

This is a layout and entry-point migration, not a feature or acceptance
change. Existing product APIs, tests, simulation models, controlled
requirements, signatures, manifests and prior evidence are not rewritten.
The smoke workflow runs the compatibility and inventory tests on Python
changes. Full regression, native and Renode verification, and source-path
and evidence review remain mandatory before merging.

No moved implementation or successful development test constitutes
independent qualification, physical validation or product acceptance.
