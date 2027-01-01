# Python packaging boundary

Status: engineering boundary for the build configuration. This document records
what the `zarc-engineering` distribution is intended to contain. It does not
qualify, approve or certify the distribution, and a passing packaging test is not
product acceptance.

## Why this boundary exists

The independent audit of the December 2026 checkout (finding ZARC-REV-000007)
reported that `src/engineering/platform/` had no `__init__.py` while
`pyproject.toml` selected packages with `[tool.setuptools.packages.find]`.
Setuptools discovery does not treat an unmarked directory as a package, so the
72 modules of the platform tree would be missing from a built wheel without any
build-time signal.

At the revision this guide was written, `src/engineering/platform/__init__.py`
is present again, and a wheel built from this checkout does contain the platform
modules. The named omission is therefore already closed. What remained was the
defect underneath it: the installed surface fell out of the filesystem layout by
accident. A directory could disappear from the distribution simply because a
package marker was never created, and no check compared the built content with
the intended content. This guide states the boundary, and the gate below
enforces it.

## Declared installed surface

The build discovers packages under `src/` only, and only these two roots:

| Root | Packages | Content |
| --- | --- | --- |
| `engineering` | `engineering`, `engineering.integration`, `engineering.integration.oaif`, `engineering.local_exchange`, `engineering.pipeline`, `engineering.platform`, `engineering.services`, `engineering.simulation`, `engineering.tooling` and its eleven `engineering.tooling.*` subpackages, plus `website` and `website.locales` | The Python engineering modules of the checkout, including the repository verification and publication tools reached by the `zarc` console script and by `python -m engineering`. OAIF is one package: the four era-named surfaces it used to install are retired, so no install carries a second revision pin beside the vendored 6.0.0 bytes. Dated correction 2026-12-28: this cell said "5.0.0". `src/engineering/integration/oaif/contract/VERSION` reads `6.0.0` at this tip and `authority.json` names the same release with interface format `oaif/3.0.0`; the edition-five vendor directory this sentence referred to (`docs/upstream/oaif-5.0.0`) is no longer in the tree, and the surviving `docs/upstream/oaif-2.0.0` is a repository record that no install carries, because the build discovers packages under `src/` only. |
| `website` | `website`, `website.locales` | The portal generation modules used by `engineering publication build`, plus the per-locale page-resource package (`website.locales`, currently the `de` resource module) that `website.build` and `website.layout` import; a locale is added as a resource module there, never as literals inside the builders. |

The relationship between these two roots is reciprocal and is declared here as such: the
`engineering` distribution imports `website` (`engineering.tooling.publication.build_requirements_site`
and `engineering.tooling.publication.verify_site`, 5 measured imports), and `website` imports back
into `engineering` (`website.data`, `website.engineering_evidence`, 4 measured imports). Both roots
ship in the one `zarc-engineering` wheel, so this is an intra-distribution cycle, not a boundary
between independently versioned packages. The import census that gates package direction covers
`src/engineering/` only and therefore does not measure it; the pair is recorded in
[package layering §1.1](../architecture/package-layering.md). Declaring it here keeps the
installed-surface document from implying that `website` is a leaf the engineering root merely
drives.

That is the whole surface: 22 packages (20 under `engineering`, 2 under `website`), which is
exactly the set the table above enumerates, with Python module membership checked against the
actual source tree. The count is a measurement, not an invariant: `tests/test_distribution_packaging.py`
holds that set as `EXPECTED_PACKAGES`, and `test_discovery_matches_the_recorded_public_surface`
and `test_the_census_reads_the_shipped_module_set` fail when the tree, the discovery rule or the
built wheel disagree with it — so re-derive there rather than trusting a number quoted here.
Packaging them does
not promote them. The tree stays a source-checkout engineering framework, and
`README.md` states which command classes need the checkout: the verification commands read
controlled schemas, fixtures and repository documents that the wheel does not ship, except for the four explicitly pinned OAIF offline authority files. The wheel
mirrors the checkout layout so that `pip install` produces the same importable
modules that `PYTHONPATH=src` provides, not a second, smaller product
application programming interface (API).

Dated note 2026-12-28 (Edition 6 candidate, `3f922db8`): fifteen modules landed under
`src/engineering/` in that wave, and the package set above did **not** change — measured,
`git diff --name-only a4e693ab..3f922db8` contains zero `__init__.py` paths, so all fifteen fall
inside already-declared roots (`engineering.integration.oaif`, `engineering.local_exchange`,
`engineering.services`, `engineering.simulation`, `engineering.tooling.evidence`) and every one of
them is installed by the wheel. Being installed is not being runnable: four of them read repository
files the wheel does not ship — `engineering/simulation/scenario_snapshot.py:91-92` names
`docs/requirements/requirements.csv`, `engineering/simulation/virtual_lab_surface.py:161-162` names
`docs/governance/master-task-register.csv`, and `engineering/integration/oaif/edition6_interop_ledger.py:63`
names `docs/governance/oaif6-interop-capability-ledger-2026-12-28.json`. Those modules are therefore
**installed but checkout-dependent**: `import` succeeds from an installed distribution, the call
refuses or finds nothing without the checkout. This guide records that as a fourth category rather
than pretending the wheel carries the capability.

The other half of the split is equally measured. `src/runtime/core/` carries **387 tracked paths**
(MEASURED at `3f922db8` with `git ls-tree -r --name-only HEAD src/runtime/core/ | wc -l`) of C,
CMake and Zephyr sources — real, native, and excluded by name at `pyproject.toml:126`, so no wheel
built from this tree ships a single byte of it, and no document may imply that `pip install
zarc-engineering` provides a runtime core. Conversely the repository-root `simulation/` tree is
outside `where = ["src"]` and is never installed: the new
`simulation/virtual-lab/surface_report.py` is a **checkout-only script**, not an entry point. It has
no console-script target and no catalog entry, and `tests/test_scenario_snapshot.py:29-35` loads it
by file path with `importlib.util.spec_from_file_location` rather than importing it as a module —
which is the proof that the installed surface does not contain it.

The integration packages contain checkout-oriented draft consumers and campaign
harnesses, not an accepted production interface. Register governance commands
are now under the registered engineering tooling namespace and remain
checkout-dependent.

## Deliberately excluded

These trees are named as exclusions or fall outside the include patterns, and
the packaging test asserts they never appear in the installed surface:

| Path | Reason |
| --- | --- |
| `src/runtime/` | Native runtime sources (C and C++, CMake and Zephyr module inputs) plus a small number of host-side verification scripts. Built and run from a checkout, not from an installed distribution. Listed in `exclude` so its absence is a recorded decision, not a side effect of a missing `__init__.py`. |
| `tests/` | Regression tests. Not installed by the wheel. A source distribution carries the top-level `tests/test_*.py` files because that is the setuptools default for source archives; those files are never installed. |
| `simulation/`, `interfaces/`, `docs/`, `docker/` | Simulation models, schemas, controlled documents and container inputs, plus the two native interoperability probe trees `simulation/native-score/` and `simulation/native-adaptive/` recorded above. Consumed from the checkout path, not as importable packages. |
| `website/` (repository root) | Static portal assets and scripts with no Python modules. The packaged `website` package comes from `src/website/`. |
| Documents inside package directories | `src/engineering/services/README.md` and `src/engineering/services/signed-evidence.md` are engineering guidance read from the checkout. They are not declared as package data, so they stay out of the wheel, and the gate asserts it. The declared package data is the two PEP 561 markers, `src/engineering/py.typed` and `src/website/py.typed`, and the vendored OAIF subtree in `engineering.integration.oaif`: `authority.json` plus every file under `contract/` that the record names as executed. The patterns are scoped to `contract/` so none can reach outside it, and the gate holds their expansion equal to that recorded path list and byte-checks each one in the wheel; no other checkout schemas, fixtures or documents are installed. |

Namespace discovery is disabled (`namespaces = false`). An unmarked directory is
never installed by surprise, and the gate fails when an unmarked directory
appears inside a declared root.

Dated note 2026-12-29 (measured on this tree, not narrated): the interoperability
wave had placed two native probe trees inside a declared root, as
`src/engineering/platform/native-score/` and `src/engineering/platform/native-adaptive/` — a Bazel
target fragment plus C++ probe with `check_capture.py`, and a CMake tree plus C++ probe with
`verify_capture.py`. That is exactly the shape the sentence above refuses:
`PackagingBoundaryTests.test_no_surface_package_is_undiscoverable` failed with
`['engineering/platform/native-adaptive', 'engineering/platform/native-score']` on
`python -m unittest tests.test_distribution_packaging`. Neither can be repaired by adding the
package marker the gate would accept. Measured in this checkout with setuptools 78.1.0:
`find_packages(where="src", include=["engineering*"])` returns
`engineering.platform.native-score` once such a marker exists, so the wheel would ship a package no
interpreter can import — that name is not a valid dotted identifier — and
`test_discovery_matches_the_recorded_public_surface`, which holds the package set as an exact
census, would reject the widening of the published surface that nobody imports from.
The two trees now live at `simulation/native-score/` and `simulation/native-adaptive/`, the row of
the exclusion table that already covers native sources with a co-located checkout-only verifier —
the same shape as `simulation/providers/lockstep/` (CMake inputs plus `reference_host_benchmark.py`)
and `simulation/typed-observation-native/`. Nothing imported them before the move and nothing does
after; the two dispatch-only workflows name the scripts by path, and those paths, their
`ZARC-DISPATCH-ONLY` paragraphs, `docs/verification/configuration-control.md` and the
`BUILD.extension` row of `docs/standards/naming-exceptions.json` were updated in the same commit.
After the move the same test measures zero unmarked directories under the declared roots.

## The two published trees and the root-derivation rule

The published portal is built from two trees, and the split is deliberate rather than
historical:

| Tree | Content | Packaging |
| --- | --- | --- |
| `src/website/` | 14 Python modules that generate the published surface (`build.py`, `layout.py`, `data.py`, `architecture_sections.py`, the page modules and `website/locales/`). | Packaged: the `website` and `website.locales` roots of the table above. |
| `website/` | The static assets those modules copy into the site: `style.css`, `app.js`, `lab.js`, `executive.css`, `executive.js`, `experience.js`, `assets/` and the three `vendor/` files. | Not packaged: excluded at the `Deliberately excluded` table above, because a wheel has no use for bytes the generator reads from the checkout. |

Because the asset tree sits *outside* `src/`, no module can reach it as package data. Each one
therefore derives the checkout root from its own position and walks out to it, and the number of
levels is load-bearing — it is what makes `ROOT` the repository root instead of the package root:

| File | Declaration | Reaches |
| --- | --- | --- |
| `src/website/data.py` | `ROOT = Path(__file__).resolve().parents[2]` | `src/website/data.py` → `website` → `src` → repository root. Every `website.*` module imports this `ROOT`. |
| `src/engineering/tooling/publication/verify_site.py` | `ROOT = Path(__file__).resolve().parents[4]` | the same repository root, from a tool four levels below it. |
| `src/engineering/tooling/publication/build_requirements_site.py` | `ROOT = Path(__file__).resolve().parents[4]` | the same repository root, and the same depth reason. |

Three different depths, one directory: `tests/test_site_verification.py` asserts the three
derived roots are equal, so moving a file a level changes a test rather than silently changing
what `ROOT` means to the publication gate. The corollary is a rule: a file in either tree is not
moved without re-deriving its `parents[n]`, and the gate is not given its own root arithmetic.

`verify_site.py` additionally runs `sys.path.insert(0, str(ROOT / "src"))` before importing
`website.*`. That is the same consequence, not a second mechanism: the tool lives in the
`engineering` root and imports the sibling `website` root by module name, which is true in the
wheel and true from a checkout only while `src` is importable (`PYTHONPATH=src`). The insert makes
the publication gate read the same modules the build reads instead of a re-implementation of the
layout — which is the point of the gate.

The copy list has exactly one home: `DOWNLOADS` in `src/website/build.py` (declared at the module
level, consumed by the single loop that writes the published tree). It is where a static asset is
added. `verify_site.py` holds no parallel asset list — measured: no `vendor/`, `style.css`,
`app.js`, `lab.js` or `assets/` reference appears in it — so the gate validates the generated
pages, and the manifest of inputs is not stated twice.

## Third-party imports and how they are provisioned

`zarc-engineering` declares **no required runtime dependency**: `[project]` carries no
`dependencies` key, so installing the wheel pulls the wheel. That is a measurement, not
an aspiration. An AST walk over the 590 tracked modules (re-measured at `2d7a79825` on
2026-12-28; the live census is `git ls-tree -r --name-only HEAD src/engineering src/website`
filtered to `.py`) under `src/engineering` and
`src/website` finds 23 top-level import names outside the standard library and the two
roots, and **no third-party library among them is reachable at module scope**: every one
sits inside the function that needs it. `tests/test_distribution_packaging.py` recomputes
that import census in `test_every_import_name_is_adjudicated`, so a drifted name list fails a
gate; the module count above is the dated measurement behind this sentence, not an invariant.

That is a stronger claim than the one this paragraph carried until 2026-12-27, and it is
stated because the revision that retired the 2.0.0-era OAIF candidate reader made it
true. Two of its three bullets were already stale when measured at the merge base
`4499ea7f`, which is recorded here rather than quietly rewritten:

* `yaml` was genuinely module-scope at that base, inside a
  `try: import yaml / except ImportError: yaml = None` guard in
  `src/engineering/integration/oaif_candidate/source.py`. That module left the tree with
  the era candidate path, so the name left the census: 24 import names became 23, and
  `PyYAML` was withdrawn from the `verification` extra in the same change. The library is
  still a root of `platform-verification-requirements.txt` — for the checkout harness, as
  that lock's own header explains — but the wheel reaches no code that imports it.
* `jsonschema` is **not** imported at the top of
  `src/engineering/tooling/verification/declaration_conformance_fixtures.py`. It is
  imported inside `run_suite` (line 82), and the module's header comment says so and why:
  loading the module from an installed wheel must not raise. The same holds for `lxml`
  (`platform/arxml_schema.py`) and `cryptography` (`platform/signed_update_review.py`).
* `simulation` is not imported at module level by `local_exchange/studio_project.py` or
  `simulation/verification_package.py` either; both take it inside the function that runs
  the lab. It stays a checkout-only name the wheel never installs (see "Deliberately
  excluded" above), and it is listed in `CHECKOUT_ONLY_IMPORTS` for that reason, so it is
  outside the "no module-scope import" claim rather than an exception to it.

The pattern is the one `src/engineering/tooling/quality/measure_coverage.py` records in a
comment when it imports `coverage` deliberately late. Importing an installed module
therefore never requires a library the wheel does not ship; *running* a command can.

Those inputs come from hash-pinned manifests under `.github/dependencies/`, installed in
CI with `--require-hashes --only-binary=:all:`. The map below is the whole set; the gate
`DeclaredDependencyAgreementTests` fails if a manifest appears in that directory without
being named here.

| Manifest | What it provisions for the installed surface | Reached from | Installed by |
| --- | --- | --- | --- |
| `build-requirements.txt` | The build backend itself: `setuptools==84.2.1`, `build`, `wheel`, `packaging`, `pyproject_hooks`. Never imported by an installed module. | nothing at runtime | `verify-distribution-packaging.yml` (`BUILD_LOCK`, `:38`) |
| `platform-verification-requirements.txt` | `jsonschema==4.26.0`, `referencing==0.37.0` (directly imported by the native OAIF document validators), `cryptography==51.0.1`, `lxml==6.2.1` and their closures; `pyyaml==6.0.5` provisions the checkout harness only, since no installed module imports it after 2026-12-27 | `tooling/verification/declaration_conformance_fixtures.py`, `platform/signed_update_review.py`, `platform/arxml_schema.py` | `native-review.yml:178`, `record-requirement-execution.yml:42` |
| `verification-requirements.txt` | `coverage==7.16.2` | `tooling/quality/measure_coverage.py` | `verify-offline-review-gates.yml:111` |
| `studio-mdf-verification-requirements.txt` | `asammdf==8.8.35` and `mdfreader[fallback]==4.8.1` as direct pins, plus `numpy==2.5.5` and `lxml==6.2.1` in its closure | `local_exchange/studio_recording.py` (`asammdf`, `numpy`), `local_exchange/studio_mdf_peer.py` (`mdfreader`) | `verify-mdf-source-boundary.yml:23`, `verify-studio-recordings.yml:22` |
| `inference-verification-requirements.txt` | `torch==2.13.0+cpu` and its closure | `platform/inference_runtime.py` | `native-review.yml:183`, `record-requirement-execution.yml:47` |
| `zeromq-verification-requirements.txt` | `pyzmq==27.3.0`, hash-pinned release distributions; CI selects CPython 3.12 Linux x86_64 | `simulation/service_ipc.py` (`zmq`, optional loopback REQ/REP fixture) | `verify-priority-batch.yml` |
| `native-verification-requirements.txt` | `protobuf==7.37.1`, which provides the `google.protobuf` namespace | `simulation/communication_ipc.py`, `simulation/service_ipc.py` | `native-review.yml:177`, `record-requirement-execution.yml:41`, `verify-priority-batch.yml:41` |
| `ci-python-tools-requirements.txt` | Checkout-side CI tooling (`pyyaml`, `ruamel.yaml`, `pytest`, `cmake`, `west`); a hash-free exact pin list, not a hash lock | CI harnesses, not wheel modules | the `verify-*` provisioning steps, e.g. `verify-native-core.yml:99` |
| `container-build-requirements.txt` | `cmake==3.27.7` for the containerised local lab; partial by design, as its header states | container image build only | `docker/dockerfile:106` (COPY) and `:109-110` (`pip install -r`); `verify-distribution-packaging.yml` names the file only in the `container-scope` path filter (`:442`), and the `container-image` job is at `:465` |
| `verification-poppler-lock.txt` | An apt manifest: sha256 digests of Ubuntu poppler `.deb` packages. No pip distribution, no Python import. | `publication` PDF evidence steps | the poppler provisioning leg of `terminology-check.yml:26` and `verify.yml:25` install `poppler-utils` |

`[project.optional-dependencies]` restates three of those manifests under pip-side names
so an installed consumer can name what a command group needs instead of guessing:
`verification` (three roots plus the directly imported `referencing` member of `platform-verification-requirements.txt`),
`coverage` and `mdf` (`asammdf`, plus `numpy`, which is a closure member of that lock but is
imported directly by `local_exchange/studio_recording.py:325-326`).
`tests/test_distribution_packaging.py` proves each entry equals the version the
cited manifest pins, that the cited manifest exists, and that the import name is really
used by an installed module; a negative control proves a stale or invented pin is
reported rather than tolerated. Four provisioned libraries stay manifest-only:
`torch==2.13.0+cpu` resolves from the PyTorch CPU index rather than the default one, so
an extra naming it would advertise a `pip install` that cannot succeed; `mdfreader` is a
direct pin of the studio-mdf lock that only the local-lab peer imports; the protobuf
runtime is reached through the generated bindings rather than a direct import; and
`pyyaml` lost its extra on 2026-12-27 because the installed module that imported it at
module scope left the tree with the 2.0.0-era candidate reader, while the lock keeps the
pin for the checkout harness that still parses workflows with it.

Eleven adapter libraries have **no manifest in this repository at all**, measured as the
absence of any pin line naming them in any file under `.github/dependencies/`:
`aioquic`, `carla`, `cyclonedds`, `fmpy`, `grpc`, `osi3`, `paho`, `pxr`,
`rclpy`, `websockets`, `zenoh`.

(`mdfreader` was listed among them until this revision was measured:
`studio-mdf-verification-requirements.txt:7` pins `mdfreader[fallback]==4.8.1`, so its
absence claim was false, and it moved to the manifest-only list above.)

Each is imported inside the function that needs it and
each command answers a refusal naming the missing adapter when the import fails — for
example `simulation/service_native.py` (zenoh, cyclonedds), `simulation/communication_dds.py`
(cyclonedds), `simulation/communication_console.py` (websockets), `simulation/twin_assets.py`
(pxr/OpenUSD) and `simulation/service_ros.py` (rclpy and the generated
`zarc_service_fixture_interfaces`). This guide records that absence rather than implying
the wheel is install-ready for those command groups; standing up hashed manifests for them
is a CI provisioning change, not a metadata edit. `simulation`, `vehicle_observations` and
`zarc_service_fixture_interfaces` are checkout-generated or checkout-only names, listed in
the exclusion table above.
`DeclaredDependencyAgreementTests.test_the_recorded_absences_are_measured_absences`
re-runs that pin-line search over `.github/dependencies/` for every name in the list, so
this paragraph cannot rot into an unmeasured claim again.

Two vendor-installed assemblies are a different absence again, recorded apart from that
eleven-name set in `VENDOR_ASSEMBLY_IMPORTS`: `clr`, the Python.NET interop host a licensed
Typhoon HIL installation ships, and `TyphoonHIL`, that vendor's ASAM XIL 2.1 C# assembly
namespace. Neither can be pinned by a manifest, because no package index distribution
provides them: measured at this revision with `python -c "from tests.test_distribution_packaging
import manifest_pin_sites as s; print(s('clr'), s('TyphoonHIL'), s('pythonnet'))"` -> three
empty lists, and `git grep -in -e pythonnet -e typhoon -e ironpython -- .github/` -> exit 1,
no match. Both names are reached from exactly one installed module,
`src/engineering/platform/xil_native.py`, inside `_load_testbench` and behind the refusal
`expected installed Typhoon XILVersion_2.1.0/C# SDK` that fires when the vendor directory
holds neither assembly, and that module's body-level imports are standard library only. So
importing `engineering.platform.xil_native` from a clean wheel needs neither name; only
running the native XIL probe on the `xil-vhil` host does.
`DeclaredDependencyAgreementTests.test_the_vendor_assembly_imports_are_measured_absences`
re-runs the pin-line search, the importer census and the module-scope check, so this
adjudication is measured at every run rather than remembered.


## Enforcement

`tests/test_distribution_packaging.py` builds the wheel and the source
distribution and asserts:

1. `pyproject.toml` declares the boundary positively: `where = ["src"]`, the
   include patterns naming exactly the surface roots, the exclusion naming
   `runtime*`, and namespaces disabled.
2. Discovery equals the recorded package set, and every directory holding
   modules inside a declared root holds a package marker.
3. Every module of the declared packages is present in the wheel, including
   `engineering/platform/__init__.py`.
4. Nothing else is installed: the installed roots are exactly `engineering` and
   `website`, no `tests/`, `docs/`, `simulation/`, `interfaces/` or
   `src/runtime/` content, every installed entry is a Python module or one of
   the two declared PEP 561 markers or four exact OAIF offline authority files, and the `zarc` console script target
   resolves inside the wheel.
5. The installed surface is typed surface. `src/engineering/py.typed` and
   `src/website/py.typed` exist, are named by `[tool.setuptools.package-data]`,
   appear in the built wheel and in its `RECORD`, and are empty files. A type
   checker reads a wheel's annotations only through that marker, so the
   annotated modules in the checkout would otherwise reach a consumer as
   untyped; the declaration is what makes `pip install` carry the annotations.
6. The source distribution contains the same package tree, excludes
   `src/runtime/`, and adds nothing beyond the documented allowance. The
   source archive may include `LICENSE-MIT`, the retained notice for legacy
   material distributed under the original MIT grant; it is not an installed
   source package or an additional import surface.

   Dated measurement 2026-12-31 (this revision, `python -m build` with the declared
   `setuptools==84.2.1` resolved in an isolated environment, Windows 11 AMD64): the
   archive holds 1 042 files — `src/engineering` 743, `src/website` 16, `tests` 270
   (all top-level `tests/*.py`, zero nested), and **zero** files under `src/runtime`,
   `docs`, `simulation`, `interfaces`, `docker`, `.github` or the repository-root
   `website`. The excluded-tree rows above are therefore accurate as stated. The
   allowance sentence is not complete: the sdist additionally carries `README.md`,
   `pyproject.toml`, a generated `setup.cfg` and the generated
   `src/zarc_engineering.egg-info/` directory (6 files). None of those is an import
   surface and none is installed — the wheel built alongside it holds no egg-info at
   all — but "nothing beyond the documented allowance" overstates the check. The
   archive is build metadata plus source, not a distribution of the repository.

## What being installed buys, measured

Being in the wheel and being runnable from the wheel are different claims, and only the second one
matters to a person who installed the product. Running every command that the installed `zarc list`
prints, from a clean environment with the working directory outside any checkout: **2 of 139 complete**
(`oaif authority`, `oaif contract`), 1 issues the designed checkout refusal (`requirements verify`),
40 raise a raw traceback, 73 fall out as argument-usage errors whose required arguments name
repository files, and the remaining 23 fail against a site-packages path that they mistake for a
repository root. `zarc --version`, `zarc --help`, `zarc list` and plain `import engineering` /
`import website` are correct, and `zarc doctor` reports `UNKNOWN python: {"declared": null}` because
it reads `requires-python` out of a `pyproject.toml` no wheel ships.

This is the boundary the description at `pyproject.toml:70` asserts, and it is why the two commands
that do work are the two whose required bytes are declared as package data. `zarc list` does not
label its entries, so it is a catalogue of the checkout surface reached through an installed
dispatcher, not an installed-capability list. The census, the per-outcome counts and the clean
install/uninstall record are in `docs/verification/clean-install-2026-12-31.json`; the user-facing
statement of the supported surface, its operating systems and architectures, its install and removal
procedure and its limitations is [Installation and supported surface](installation.md).

The gate deletes stale `build/lib` and egg-info output before each build.
`bdist_wheel` archives whatever is under `build/lib`, so a module left by an
earlier build would otherwise still look installed after its package marker was
removed.

The gate carries negative cases built from a temporary fixture project, so a
check that stopped detecting a breach fails loudly: an unmarked subpackage is
dropped from the built wheel and the comparison reports it; restoring the
marker makes the same comparison pass; widening the include patterns leaks an
excluded root into the installed roots.

`.github/workflows/verify-distribution-packaging.yml` runs the gate on build
configuration, source-tree and gate changes.

## Changing the surface

Adding, removing or renaming a package is a public-surface change. Update the
`EXPECTED_PACKAGES` set in the gate, the tables above, and the `include` or
`exclude` patterns together, and state why the change belongs in the installed
distribution. No packaging result here constitutes independent qualification or
product acceptance.
