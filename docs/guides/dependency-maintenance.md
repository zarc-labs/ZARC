# Dependency and supplier maintenance

Status: candidate process. The [dependency and licensing register](../architecture/25-dependencies-licensing.md) is the architecture inventory, not the resolved bill of materials of a product release.

The Tooling owner inventories actual direct and transitive components for each selected configuration and toolchain, exact version/commit, source, digest, purpose, distribution model, license/notice obligations, supplier/support status and replacement route. The Security owner checks upstream advisories and vulnerability applicability; Legal and Programme owners confirm use and redistribution rights. Review monthly, before a tool or dependency change, before a release, and when security or end-of-support notices arrive. Record date, source, affected configuration, impact, owner, decision and follow-up.

An update must have issue/change request, version/digest and provenance, license review, affected interfaces/configurations, regression and compatibility tests, migration/rollback and exact-revision evidence. Do not import an unapproved provider or advertise unsupported native ports. If upstream terms or support prevent use, record alternative or explicit refusal.

## Verification environment inventory

The pinned verification environment is declared in `.github/dependencies/verification-requirements.txt`, `.github/dependencies/platform-verification-requirements.txt`, `.github/dependencies/native-verification-requirements.txt`, `.github/dependencies/studio-mdf-verification-requirements.txt` and `.github/dependencies/inference-verification-requirements.txt` for coverage, Protobuf, Cryptography, lxml, JSON Schema, the Studio MDF peers and CPU PyTorch. Tracked workflows install these with `--require-hashes --only-binary=:all:` and retain the resolved installation reports for the native and platform peers, the Studio MDF peers and PyTorch; a verification run also checks installed dependency compatibility with `pip check`, and records the full installed package inventory. Review these exact-revision artifacts for direct and transitive dependencies before removing a pin or approving the verification environment. Package compatibility is not proof of dependency use or distribution approval. Every lock now carries full SHA-256 wheel-hash pins for its direct pins and transitive closure, resolved for CPython 3.12 on Linux x86-64. Where a package publishes several x86_64 glibc wheels (for example cryptography's manylinux 2_17/2_28/2_34 variants), every wheel compatible with CPython 3.12 on linux-x86_64 is enumerated on the pin line; pip accepts a match against any enumerated hash, so the install succeeds whichever compatible variant the runner's glibc selects. Closure completeness is judged against the runner environment, not the authoring host: a transitive member pulled only by an environment marker that holds on the CPython 3.12/Linux runner (for example `typing-extensions` under `referencing`'s `python_version < "3.13"` edge, or `zstd` under `asammdf`'s platform edge) must be pinned even when resolution on a newer authoring interpreter skips it; defect MD-D5-02 turned the hashed installs red on exactly such omitted members until the pins were added. Keep the resolved version, wheel identity, dependency edges and applicable notices together for any supported configuration. Do not copy a prior environment's inventory into a new revision or infer that a package is unused from the absence of a direct source import.

Open obligations: DEP-003 SDK component mix, DEP-008 CARLA/Unreal, DEP-022 vendor NPU runtimes, DEP-026 OpenSSL distribution, DEP-027 AAOS/Google services and optional SOAFEE/OCI components. No legal acceptance or production dependency selection is assumed. Issue #372 tracks the authorized disposition. For a release, generate NOTICE/attribution and SBOM from the exact resolved component inventory with license review; do not fabricate notices for unused or unidentified components.

## Pin sets outside the verification environment

`git ls-files .github/dependencies` reports nine tracked manifests; the five files in the
section above are the verification environment, `verification-poppler-lock.txt` is an apt
digest manifest reviewed under the repository's own pin-verification process, and three are
pip files that are installed for purposes other than running verification:

- `build-requirements.txt` — the build environment for the wheel and sdist.
- `ci-python-tools-requirements.txt` — exact-version CI tooling for native, Renode,
  simulator and lab-image provisioning steps. It deliberately carries no `--hash=` entries,
  so its install authority is `--no-deps --report` (recorded in the file's own header and
  enforced by the pip-authority rule in `tests/test_workflow_actions.py`).
- `container-build-requirements.txt` — the tooling the containerised local lab image builds
  with (`docker/dockerfile`, the `container-image` job of
  `verify-distribution-packaging.yml`).

Dependabot's `pip` entry for `/.github/dependencies` is a directory entry, so all nine are
inside its stated scope; what differs is the review route. The verification locks are
re-resolved and hash-verified with each pin change, while the three above are reviewed by
the Tooling owner against the workflow that installs them, and a job must not switch to an
unlisted manifest without adding it here. `.github/dependabot.yml` carries the same
enumeration, and `tests/test_workflow_actions.py::DependabotEnumerationTests` fails if the
config's count or list drifts from `git ls-files .github/dependencies`.
