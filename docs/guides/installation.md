# Installation and supported surface

Status: engineering record for the `zarc-engineering` distribution. This document states what the
packaging on this revision actually delivers and where that delivery has and has not been measured.
It is not a qualification, an approval, or product acceptance; product acceptance remains `NOT RUN`
(see [Status and claims](../../README.md#status-and-claims)).

Every number below is a measurement taken on this revision, not an inherited claim. Where the
sentence names a host, that host is the only one the statement covers.

## The two ways to run ZARC, and why they are different products

| | Source checkout | Installed distribution |
| --- | --- | --- |
| Obtained by | `git clone` of the full history | `pip install zarc-engineering` |
| Command form | `python -m engineering …` with `PYTHONPATH` set to the repository root and `src` | the `zarc` console script, plus `python -m engineering` |
| Repository documents | present — `docs/`, `interfaces/`, `simulation/`, `tests/`, `src/runtime/` | **absent** — the wheel ships `engineering` and `website` only |
| What runs | the documented gate and campaign surface | a small measured subset, listed below |
| Native runtime core | buildable from `src/runtime/core/` | not shipped at all |
| Described in | [Surface prerequisites and platform reach](surface-prerequisites.md) | this document, plus [Python packaging boundary](python-packaging-boundary.md) |

The split is deliberate and is metadata, not folklore: the one-line project summary in
`pyproject.toml:70` states that an installed wheel supports the console surface only, and the same
sentence is what `tests/test_distribution_packaging.py` holds against `README.md`.

## Declared distribution identity

Measured from the built artifact at this revision, not from this page:

| Field | Value | Where declared |
| --- | --- | --- |
| Distribution name | `zarc-engineering` | `pyproject.toml:15` |
| Version | `7.0.0` | `pyproject.toml:16` |
| Built wheel | `zarc_engineering-6.0.0-py3-none-any.whl`, 2 576 287 bytes, 767 archive entries | `python -m build` on this tree |
| Built source distribution | `zarc_engineering-6.0.0.tar.gz`, 3 076 486 bytes, 1 042 files | same build |
| Console entry point | `zarc = engineering.cli:main` | `[project.scripts]` |
| Installed top-level packages | `engineering`, `website` (22 package directories holding modules) | `top_level.txt` in the built wheel |
| Required runtime dependencies | **none** — `pip show` reports an empty `Requires:` and `pip list` afterwards shows only `pip` and `zarc-engineering` | `[project]` carries no `dependencies` key |
| Licence expression | `Apache-2.0 AND MIT` (PEP 639 form; `License ::` classifiers are refused by the pinned backend) | `pyproject.toml` `license` |
| Build backend | `setuptools==84.2.1`, agreed with the lock and the gate | `[build-system]` |

**Dated note, 2026-12-31.** The `Version` row above is the authority as this revision declares it. The
two `Built …` rows are the measurements of the build taken while the authority carried the previous
declaration, recorded in
[docs/verification/clean-install-2026-12-31.json](../verification/clean-install-2026-12-31.json); no
artifact has been built or digested against the new number, so their byte counts, entry counts and file
names are not restated for it here. GitHub Actions takes the build, and a clean-install record at the new
declaration is owed before any release asset is described as reproducible.

**Dated note, 2026-12-31T04:41Z (release act) — the published-identity paragraph below is superseded in
one respect.** GitHub Release [v6.0.1](https://github.com/zarc-labs/ZARC/releases/tag/v6.0.1) (id
`504915331`) now exists at the annotated tag `v6.0.1` → `cff09ef6ea69cde7400375b598a6e9520d37e0fa`
(the tip this page sits on), carrying CI-built artifacts at the new declaration —
`zarc_engineering-6.0.1-py3-none-any.whl` (2 583 447 bytes) and
`zarc_engineering-6.0.1.tar.gz` (3 089 214 bytes), from GitHub Actions run
[52892952883](https://github.com/zarc-labs/ZARC/actions/runs/52892952883) (`sha256sum -c` exit 0
against the distribution's own `SHA256SUMS`). The paragraph's remaining statement stands: those
assets are release-file downloads, not an index, so `pip install zarc-engineering` from an index is
still not a route a person can take, and the two `Built …` rows above are still the previous
declaration's local build. The distribution is unsigned per its own
`provenance/signature-status.json` (`"signed": false`).

**The published identity does not match the declared one.** The only GitHub Release on
`zarc-labs/ZARC` is `v1.0.0`, whose assets include `zarc_engineering-1.0.0-py3-none-any.whl`, while
this tree declares `6.0.1` — moved from `6.0.0` on 2026-12-31 — and carries an unsigned `v6.0.0` tag that
publishes no release and no
artifact. `pip install zarc-engineering` from an index is therefore not a route a person can take
today; the commands below install the locally built artifact. See
[Status and claims](../../README.md#status-and-claims) for the same record and its date.

**Dated correction, 2027-01-01.** Neither sentence above describes the estate now, and both are kept as
the reading of the state each measured. Re-measured with `git ls-remote --tags origin 'refs/tags/v*'`
(two refs, naming only `v6.0.1`) and `gh api repos/zarc-labs/ZARC/releases/tags/v1.0.0` (HTTP 404): the
`v1.0.0` Release and the unsigned `v6.0.0` tag no longer exist on origin, so the only published Release is
`v6.0.1` at `cff09ef6ea69cde7400375b598a6e9520d37e0fa`. The packaging authority in this tree moved to
`7.0.0` on 2027-01-01, so the published identity still does not match the declared one and now trails it by
one further release; the gap is recorded as `PRD-059-version-tag-gap` = `OPEN_OWNER_DECISION` in
[release-identity-2026-12-25.json](../governance/release-identity-2026-12-25.json), because cutting the
`v7.0.0` tag and Release is an owner release act this page does not take. No `7.0.0` artifact, signature,
review or product acceptance is claimed here, and index installation remains unavailable for the reason
stated above.

## Supported operating systems and processor architectures

The honest answer is that the **supported** set and the **measured** set are different sizes, and
only the measured set is evidence.

| Configuration | Status | Basis |
| --- | --- | --- |
| Linux x86-64, CPython 3.10 | **Verified by CI** | the packaging gate's `python-floor` job installs the certified wheel on the declared floor and imports the installed console target; `smoke-test.yml` compiles every tracked module on 3.10 |
| Linux x86-64, CPython 3.12 | **Verified by CI** | the dependency locks are resolved for CPython 3.12 / linux-x86_64 and the verification workflows run on that pair |
| Windows x86-64 (AMD64), CPython 3.14 | **Measured on this host only** — install, import, console script, run and uninstall all succeeded | the clean-install record below; one host, one interpreter, above every version CI proves |
| Windows and macOS, any interpreter | **Experimental** — documented as runnable, never installed-and-run from CI on either | [Surface prerequisites and platform reach](surface-prerequisites.md) marks these rows by command, and states a row being runnable is not a claim that it has been demonstrated |
| Linux/macOS arm64 for the Python distribution | **NOT VERIFIED** | no job in this repository installs the wheel on an arm64 runner; the arm64 record that exists, `docs/research/physical-reference-portfolio/rock-arm64-host-candidate.md`, concerns the native runtime host, not `pip install` |
| Any other platform, architecture or interpreter | **NOT VERIFIED** | absence of evidence, stated rather than inferred |

The interpreter floor `requires-python = ">=3.10"` declares no upper bound, deliberately; `pyproject.toml`
records that interpreters above 3.12 "stay recorded as NOT VERIFIED rather than declared unsupported".
This document keeps that wording. Nothing here narrows or widens the contract.

## Install procedure

From a source checkout, using an isolated environment. This is the sequence measured below:

```bash
python3 -m venv ./zarc-build-env
./zarc-build-env/bin/python -m pip install build          # a PEP 517 frontend
./zarc-build-env/bin/python -m build .                    # wheel + sdist, backend isolated
python3 -m venv ./zarc-run-env
./zarc-run-env/bin/python -m pip install ./dist/zarc_engineering-6.0.0-py3-none-any.whl
./zarc-run-env/bin/zarc --version
./zarc-run-env/bin/zarc list
```

On Windows the equivalents are `python -m venv .\zarc-build-env`,
`.\zarc-build-env\Scripts\python.exe` and `.\zarc-build-env\Scripts\zarc.exe`.

Installing from the source distribution (`pip install ./dist/zarc_engineering-6.0.0.tar.gz`) is the
route CI certifies, because the gate builds the wheel *from* the sdist; it requires a working build
frontend and network or wheel-cache access to resolve `setuptools==84.2.1`.

Installing the extras (`.[verification]`, `.[coverage]`, `.[mdf]`) pulls exact pins restated from the
hash-pinned manifests under `.github/dependencies/`. CI never installs through an extra; it installs
the manifest with `--require-hashes --only-binary=:all:`. The extras are a convenience naming of those
inputs, and `tests/test_distribution_packaging.py` fails if a pin here stops equaling the manifest it
comes from. `torch`, `mdfreader`, `pyyaml` and eleven adapter libraries are deliberately not offered
as extras, for the reasons recorded in [Python packaging boundary](python-packaging-boundary.md).

## Uninstall procedure

```bash
./zarc-run-env/bin/python -m pip uninstall -y zarc-engineering
```

Measured on the host named below: after the uninstall, `site-packages` holds neither `engineering/`
nor `zarc_engineering-6.0.0.dist-info/`, `zarc.exe` is gone from `Scripts/`, and
`importlib.util.find_spec("engineering")` returns `None`. The distribution writes nothing outside
its own environment — no config file, no service, no user-directory state — because no installed
module is reached during `pip install` and the console script reads its own location at run time.
Deleting the environment directory is therefore also a complete removal. The container route has its
own removal sequence, including the volume that holds retained evidence:
[Removing the image and its state](../docker/README.md#removing-the-image-and-its-state).

## Configuration locations

The installed distribution has **no configuration file and no configuration directory**. Measured
basis: the wheel ships 638 `.py` files, the vendored OAIF bytes and two `py.typed` markers, and no
settings, template or default-configuration resource; `pyproject.toml` declares no
`[project.entry-points."…"]` group beyond `console_scripts`; and the console dispatcher resolves the
repository root from module position rather than from an environment lookup.

What a user can configure, and where each value lives:

| Control | Mechanism |
| --- | --- |
| which command runs | the `zarc DOMAIN COMMAND` dispatcher; `zarc list` prints the catalogue |
| where it looks for the repository | the checkout it is run from — see the boundary below; there is no override variable |
| optional dependency sets | `pip install "zarc-engineering[verification|coverage|mdf]"` |
| interpreter | the environment you install into; the declared floor is 3.10 |
| container behaviour | environment variables, not files: `docker/README.md` “Configuration locations” |
| native runtime build | CMake and Zephyr inputs under `src/runtime/`, from a checkout; never installed |

## What an installed wheel can actually do

`zarc list` from the installed wheel prints **139 commands across 12 domains** — the 2026-12-31 census
figure, dated with the host below; the same list printed 140 when re-measured on 2027-01-01, as the
correction under that table records. Running all 139 from
that environment with the working directory outside any repository produced, on the host named below:

| Outcome | Count |
| --- | --- |
| Completed with exit status 0 | **2** — `oaif authority`, `oaif contract` |
| Refused with the designed "needs a source checkout" message | 1 — `requirements verify` |
| Raw Python traceback | 40 |
| Argument-usage refusal naming a repository file as a required argument | 73 |
| Other filesystem or `git` failure against a site-packages path | 21 |
| `ERROR:` line without the designed refusal | 2 |

> **Dated correction, 2027-01-01** (`Provenance: DELEGATED_AGENT_REMEDIATION_2027-01-01`). The 139
> counted above, and the 137 in [Surface prerequisites](surface-prerequisites.md), are dated measurements
> of 2026-12-31 on Windows 11 AMD64 / CPython 3.14.10 from base revision `8d338adcf7f5`, and they stand
> for that host and that revision. Re-measured on 2027-01-01 on Linux x86-64 / CPython 3.14.4 at the
> current `release/7.0.0-rc` tip, `zarc list` prints **140 commands across the same 12 domains** (152
> output lines, of which 12 are the `Usage:` domain headers) — counted both from the installed console
> script and from the checkout with `python -m engineering list`, identically; this was not a fresh
> clean-room install on a new host. The difference is one row:
> `oaif native-admit`, added by commit `ad5b74c9` on 2027-01-01, after that census — the `oaif` domain
> reads 8 where the record lists 7, and every other domain is unchanged. The 148 rows in
> `src/engineering/tooling/catalog.py` reconcile to the 140 printed as follows: 23 rows carry
> `executable=False` (library or report helpers with no `__main__` guard, which the dispatcher must
> refuse) leaving 125, and `src/engineering/cli.py` adds the 14 names of `catalog.ALIASES` plus one
> hardcoded `requirements verify`. The per-command outcome census in the table was **not** re-run from an
> installed wheel on the Linux host, so "2 completed" and the derived remainder of 137 stay 2026-12-31
> figures and are the only measured outcome numbers here. Same correction recorded against the
> demonstration run in `docs/traceability/demo-scope-matrix-7.0.0-2027-01-01.md` section F.4; row-level
> executability is enforced by `tests/test_tooling_catalog_reachability.py`.

Also reachable and correct: `zarc --version` (reports `6.0.0`, `source commit: NOT RECORDED`,
`requirements revision: NOT RECORDED`), `zarc --help`, `zarc list`, and plain `import engineering` /
`import website`.

**So the supported installed surface is the console dispatcher plus the offline OAIF authority
read, and nothing else has been shown to run.** The two OAIF commands succeed because their required
resources are the vendored bytes: `engineering/integration/oaif/authority.json` plus 118 files under
`engineering/integration/oaif/contract/`, including all 16 edition-6 bundle and example documents.
That data is declared in `[tool.setuptools.package-data]` for exactly this reason and byte-checked by
the packaging gate.

`zarc doctor` is a special case and a known defect: run from the installed wheel it reports `FAIL`
with `UNKNOWN python: {"declared": null}` and tells the user to read `requires-python` in
`pyproject.toml` — a file no wheel ships. It cannot answer the question it is asking. Tracked in the
Genesis L6 findings; not fixed here because the change belongs in `src/engineering/cli.py`.

Treat every other command above as **checkout-only**, which is what the four categories that are not
the designed refusal amount to. Until `zarc list` distinguishes them, do not read its output as an
installed-capability list; read this section instead.

## Example projects

**None are installed.** The wheel carries no ZARC example project, no sample workspace and no
template. The only bundled worked material is the vendored OAIF contract corpus — 20 files under
`contract/examples/`, 16 under `contract/edition6/`, plus the extension records and schemas — which
the offline authority read consumes and which is not a ZARC example application.

Examples live in the checkout: `simulation/virtual-lab/surface_report.py` (a checkout-only script with
no console entry), `docs/oaif-consumption.md`, and the guided paths in
[Getting started](getting-started.md). A document that presents any of these as available after
`pip install` would be wrong on this revision.

## Operational limitations

1. **The distribution is not published.** No index carries `zarc-engineering`; the only GitHub Release
   is `v1.0.0` and its wheel is `1.0.0`. Installation today means building from a checkout.
2. **One host is evidenced.** The clean-install record below covers Windows 11 10.0.26300 AMD64 with
   CPython 3.14.10. Everything else is inference from CI on Linux x86-64 or is unverified.
3. **Installed breadth is narrow.** 2 of 139 listed commands were shown to run from an installed
   wheel outside a checkout; 40 of them crash instead of refusing cleanly. The 139 is the dated
   2026-12-31 census; the same list printed 140 commands when re-measured on 2027-01-01, and the
   outcome counts were not re-run — see the dated correction under "What an installed wheel can
   actually do".
4. **No signing, provenance attestation or publication is configured.**
   `verify-distribution-packaging.yml` records those as NOT CONFIGURED and the retained digests as
   unsigned; the `v1.0.0` release is titled an unsigned engineering candidate.
5. **The native runtime never ships.** `src/runtime/core/` carries 387 tracked paths of C, CMake and
   Zephyr source, excluded by name from the build; no document may imply `pip install` provides it.
   The source distribution carries zero `src/runtime` files (measured).
6. **Eleven adapter libraries have no manifest here** — `aioquic`, `carla`, `cyclonedds`, `fmpy`,
   `grpc`, `osi3`, `paho`, `pxr`, `rclpy`, `websockets`, `zenoh`. Commands reaching them refuse with
   the missing name; installing an extra cannot supply them.
7. **Tests are not installed.** The sdist carries 270 top-level `tests/*.py` files and the wheel
   carries none of them; the packaging boundary states the installed product cannot be tested with
   its own bytes, which is why CI runs suites from the checkout with the wheel symlinked over `src/`.
8. **A container is not an installed distribution.** See
   [the lab image](../docker/README.md); it runs the checkout, not the wheel.
9. **Portal assets under a rights HOLD are not in the wheel.** `website/vendor/three.min.js`,
   `website/vendor/gltf-loader.min.js` and their notice are vendored for the published portal and are
   recorded `HOLD` for rights disposition in
   `docs/verification/dependency-distribution-closure.md`. They reach the site through the build's
   `DOWNLOADS` copy list (measured: exactly the 10 tracked files under `website/`, and `git ls-files
   website` returns exactly those 10 — no drift either way) and they reach **no** Python distribution,
   because the repository-root `website/` tree is outside `where = ["src"]`. An installed wheel
   therefore carries none of that exposure; a published portal does.
10. **This is an internal engineering record.** Nothing here, and no green gate above, is independent
   qualification or product acceptance.

## Clean-install record

Machine-readable form: `docs/verification/clean-install-2026-12-31.json`, with the build, install,
console, command-census and uninstall results in one object.

The run it records: build with a PEP 517 frontend in an isolated environment, install into a fresh
environment with `--no-index`, then the console probes, the 139-command census, and the uninstall
residue check. The census figure is dated with that run: `zarc list` printed 140 commands when
re-measured on 2027-01-01 on Linux x86-64 / CPython 3.14.4, one `oaif` row added since. Host of record,
from `platform.platform()` and `platform.machine()` on that machine:

```
Windows-11-10.0.26300-SP0  AMD64  CPython 3.14.10  pip 26.2.2
```

No other platform, architecture or interpreter is covered by that record, and none is claimed.
