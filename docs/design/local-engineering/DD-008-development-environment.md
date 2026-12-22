# DD-008 — Development environment and build specification

Status: Draft.

## 1. Host and runtime

| Item | Requirement |
| --- | --- |
| Python | 3.10 or newer (CI uses 3.12); CPython |
| Runtime dependencies | none beyond the standard library |
| Development dependencies | H0 standalone tests use `unittest` and the standard library; the repository CI additionally requires the locked coverage tool, version-pinned Poppler and OpenSSL |
| Operating systems | Candidate Windows, Linux or macOS; Ubuntu CI feasibility evidence on PR #316; supported-host qualification remains open |
| Network | not required; external network isolation required for qualification |

The H0 checkout commands use the standard library. The earlier broader CI verification job pinned CPython 3.12.8 and the Linux x86-64 coverage wheel in `.github/dependencies/verification-requirements.txt`. Its retired Poppler installer fetched three packages from the 2026-12-05 Ubuntu archive snapshot and verified each against `.github/dependencies/verification-poppler-lock.txt` before installation. The [historical installer](https://github.com/zarc-labs/ZARC/blob/69bcacce7b4f9faa0a9d655793781e1e10d76ee9/tools/install-verification-poppler.sh) is not part of active CI. The hosted image supplies system library dependencies. A missing dependency or mismatched package fails the check. The coverage artifact records the runner image, resolved tool versions, executable digest and lock-file digests. Qualification of the complete hosted environment remains open.

Run the H0 candidate from the repository root using the source path below. Schemas, demonstration fixtures and requirements data are loaded from the checkout. The package metadata and H0 CLI use the declared product version `zarc-engineering 1.0.0`, taken from the single authoritative `version` line in `pyproject.toml`; the CLI derives it rather than restating it. Requirements version 3.0.0 identifies the controlled document set and is a separate namespace.

## 2. Repository layout used by H0

| Path | Content |
| --- | --- |
| `src/engineering/local_exchange/` | prototype engines and CLI |
| `interfaces/schemas/local-engineering/` | versioned JSON schemas and `registry.json` |
| `tests/fixtures/local-engineering/` | synthetic workspace, cases, same-author expected inventory |
| `tests/local_exchange/` | unit and integration tests |
| `docs/design/local-engineering/` | DD-001..DD-010 |
| `docs/verification/local-engineering/` | verification procedure and status |
| `build/h0/` | generated evidence (git-ignored) |

Directories are created only when they hold work. No empty placeholder directories are
committed. The prototype does not import or modify `website/`, `docs/` or `tools/`.

## 3. Commands

Set the source path from the repository root. In a POSIX shell:

```sh
export PYTHONPATH="$PWD/src:$PWD"
```

In PowerShell:

```powershell
$env:PYTHONPATH = "$PWD/src;$PWD"
```

Then use the following commands in either shell:

```sh
# H0 test suite
python -m unittest discover -s tests/local_exchange -t . -v

# single module
python -m unittest tests.local_exchange.test_package -v

# end-to-end demonstration (writes build/h0)
python -m engineering.local_exchange demo

# individual stages
python -m engineering.local_exchange validate
python -m engineering.local_exchange inspect
python -m engineering.local_exchange trace --strict
python -m engineering.local_exchange impact --case tests/fixtures/local-engineering/cases/H0-03.json
python -m engineering.local_exchange view --role internal-review --role supplier-export
python -m engineering.local_exchange mutate
python -m engineering.local_exchange package --out build/h0/package
python -m engineering.local_exchange verify-package --package build/h0/package
```

`python -m engineering.local_exchange --version` prints the derived product version, currently `1.0.0`.

## 4. Continuous integration

The gate defined by `.github/workflows/verify-local-engineering.yml` runs on pull requests and on every push to `main`, so the H0 suite below produces exact-main results. The same steps remain the manual exact-revision procedure on a clean checkout when the workflow cannot run; retain that output together with the revision it ran against. The steps are:

1. check out the repository;
2. set up Python 3.12;
3. run the H0 test suite;
4. run the demo with a fixed `--created` timestamp;
5. run `verify-package` on the generated package;
6. run `validate` on the fixture workspace;
7. execute H0-01 in an externally enforced read-only mount and isolated network namespace;
8. reproduce the fixed-timestamp package and compare its contents;
9. upload the report, execution record, package manifest and isolated-inspection summary
   as run artifacts, when available.

The workflow uses `permissions: contents: read`, a pinned action commit, and no
credentials persisted on checkout.

## 5. Quality gates

| Gate | Rule |
| --- | --- |
| Tests | all tests pass |
| Demo | `Overall: PASS` |
| Package | `verify-package` returns `PASS` |
| Validation | `validate` returns `PASS` |
| Trace | `trace` returns `PASS`; `--strict` is expected to fail while closure is `BLOCKED` and must not be used as a release gate |
| Scope | no change outside H0 paths, except the workflow and REUSE annotation |
| Licensing | every new path covered by `REUSE.toml` |

## 6. Licensing and provenance

Repository code and documentation are MIT. H0 adds no third-party code. `REUSE.toml`
is extended with aggregate annotations for `docs/design/**`, `src/engineering/**`, `interfaces/schemas/**`,
`tests/fixtures/**`, `tests/**` and `docs/verification/**` so every file has an SPDX expression.

The exchange package records `dependencies: "Python standard library only; no hosted
account or network service."` in its exit record.

## 7. Determinism and reproducibility

- Canonical JSON with sorted keys; no locale-dependent formatting.
- Package README contains no absolute paths.
- `--created` pins the timestamp for reproducible package identity in CI.
- Tests create temporary directories and remove them in teardown.
- The demo never modifies `tests/fixtures/local-engineering/`; negative stimuli run on copies.

## 8. Failure handling in the verification run

- A failing test fails the run.
- A demo failure uploads the partial report before failing so the cause is visible.
- A package verification failure fails the job even if the demo printed PASS, because
  verification runs again as a separate step.

## 9. What this environment does not provide

- A target toolchain, Zephyr SDK, hardware debugger or timing instrumentation.
- A signed release process or artifact attestation.
- A recipient environment for H1.

Those belong to the LAB increment and require architecture approval (DD-009).

## 10. Checkout command regression check

The retired H0 command runner ([historical script](https://github.com/zarc-labs/ZARC/blob/69bcacce7b4f9faa0a9d655793781e1e10d76ee9/tools/verify_development_commands.py)) executed the documented H0 command set in subprocesses with an explicit checkout source path, isolated output directory, version comparison and expected blocked strict trace. It is not part of the current CI workflows. Standalone installation is not part of this candidate's support scope.
