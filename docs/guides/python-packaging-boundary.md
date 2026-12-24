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
| `engineering` | `engineering`, `engineering.integration`, `engineering.integration.oaif_candidate`, `engineering.integration.oaif_consumer`, `engineering.local_exchange`, `engineering.oaif2`, `engineering.pipeline`, `engineering.platform`, `engineering.services`, `engineering.simulation`, `engineering.tooling` and its eleven `engineering.tooling.*` subpackages | The Python engineering modules of the checkout, including the repository verification and publication tools reached by the `zarc` console script and by `python -m engineering`. |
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

That is the whole surface: 24 packages (22 under `engineering`, 2 under `website`), with Python module membership checked against the actual source tree. Packaging them does
not promote them. The tree stays a source-checkout engineering framework, and
`README.md` states which command classes need the checkout: the verification commands read
controlled schemas, fixtures and repository documents that no wheel ships. The wheel
mirrors the checkout layout so that `pip install` produces the same importable
modules that `PYTHONPATH=src` provides, not a second, smaller product
application programming interface (API).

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
| `simulation/`, `interfaces/`, `docs/`, `docker/` | Simulation models, schemas, controlled documents and container inputs. Consumed from the checkout path, not as importable packages. |
| `website/` (repository root) | Static portal assets and scripts with no Python modules. The packaged `website` package comes from `src/website/`. |
| Documents inside package directories | `src/engineering/services/README.md` and `src/engineering/services/signed-evidence.md` are engineering guidance read from the checkout. No package data is declared, so the installed content is Python modules only, and the gate asserts it. |

Namespace discovery is disabled (`namespaces = false`). An unmarked directory is
never installed by surprise, and the gate fails when an unmarked directory
appears inside a declared root.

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
   `src/runtime/` content, the installed entries are Python modules only, and
   the `zarc` console script target resolves inside the wheel.
5. The source distribution contains the same package tree, excludes
   `src/runtime/`, and adds nothing beyond the documented allowance. The
   source archive may include `LICENSE-MIT`, the retained notice for legacy
   material distributed under the original MIT grant; it is not an installed
   source package or an additional import surface.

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
