<!-- SPDX-License-Identifier: Apache-2.0 -->
# Scoped first-party Apache header integration — 2026-12-16

This increment integrates the existing owner-directed, conservatively screened migration, not a blanket relicensing or a release acceptance. The controlling policy is [LICENSING.md](../../LICENSING.md) and the [owner declaration](licensing-closure-2026-12-12.json). The original MIT grant, historical tags, third-party notices and controlled assessment pins remain unchanged.

- Original candidate: `624807e3570e554718e9f6228bb19410779ea1cb`; source screening revision: `3a820cf7dac82f06b996e660d119b0d660d60899`.
- [Migration workflow run 49630162078](https://github.com/zarc-labs/ZARC/actions/runs/49630162078), job 152848746172, completed successfully. Artifact 16923111857 (apache-header-migration-report) was retrieved and inspected: 1,479 candidates; 93 residuals. The migration commit was `1c28c4324b4765ba8d0048a8828abe6f7adc517e`.
- The 1,479 candidate paths in the REUSE override inventory match the tree delta. 1,474 candidate blobs apply without overlap. Five files changed on main since screening; the original branch delta in each was only its SPDX header. On the newer main files the same single header replacement preserves all later code and tests.
- Residuals are intentionally unchanged: 57 workflow definitions, 18 possible external-origin notices, 13 out-of-scope paths, 3 author-history exceptions, 1 attribution exception, 1 ambiguous header. These are review items, not evidence of clearance. The one-time migration runner and standalone script are retained in original commit ancestry, not reactivated or installed in the current tree.
- The branch-specific drift ledger must be recomputed against the integrated tree, not copied from the old candidate. No historical pins or review bases are refreshed.

Overlap reconciliation:
- `simulation/peripheral-models/environmental-sensor/test_environmental.c`
- `src/engineering/platform/memory_image_evidence.py`
- `tests/platform/test_memory_image_evidence.py`
- `tests/test_distribution_packaging.py`
- `tests/test_repository_naming.py`

The screening evidence is based on the recorded owner declaration and author/header filtering; it is not independent legal clearance. Full build, distribution, SBOM, runtime, and independent acceptance remain unverified. No task or requirement is marked DONE on the basis of these changes.
