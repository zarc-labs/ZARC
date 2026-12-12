# ZARC and ZARC-Studio ownership separation

Development proposal; product acceptance NOT RUN. Source baseline: `c07b205633eedf47d8bffdb07a599aeab374a165`. Companion [Studio PR #120](https://github.com/zarc-labs/ZARC-Studio/pull/120), [cutover plan at exact head](https://github.com/zarc-labs/ZARC-Studio/blob/4f9f43470bd750a466e5cddfe8f2afee40c0333d/docs/zarc-migration-cutover.md).

## Boundary

ZARC retains controlled requirements and architecture, production runtime and HAL, product engineering services, public interfaces and reference builds, independent product regression tests, physical qualification procedures and historical evidence. Studio owns the engineering UI and project editor, virtual vehicle/ECU orchestration, synthetic environment, simulation-only models, measurement/scenario tools and integration campaigns. Shared provider adapters and fixtures require dependency review before reassignment.

## Retirement inventory and required evidence

| Candidate paths | Current disposition | Required replacement evidence |
| --- | --- | --- |
| docs/design/local-engineering/engineering-studio-plan.md | archive staged in Studio; retain pointer | identical blob; companion PR merged |
| website/studio.js, website/studio-workspace.js, src/website/studio_page.py | candidate cutover: migrated legacy implementation in [Studio #127](https://github.com/zarc-labs/ZARC-Studio/pull/127); product portal retains link only | identical source blobs; original contract and browser tests transferred; exact-head gates before merge |
| website/lab.js and shared vendor assets | retain | product architecture demonstrator still uses these assets |
| src/engineering/local_exchange/studio_*.py, src/engineering/local_exchange/engineering_studio.py, src/engineering/tooling/studio/ | retain pending dependency closure | product CLI and service independence, project/session/capture/replay compatibility |
| src/engineering/simulation/studio_*.py, src/engineering/simulation/reference_studio.py, simulation/virtual-lab/visualization/ | retain pending actual provider integration | existing Studio bridge extended, native and synthetic evidence distinguished, functional parity |
| simulation/vehicle/, simulation/providers/, simulation/renode/, simulation/os-profiles/, simulation/peripheral-models/, simulation/processor-profiles/ | split ownership only after dependency audit | product reference build/target fixtures retained; virtual-only provider migrations tested |
| tests/local_exchange/, tests/simulation/, tests/studio_*.py, tests/test_studio_*.py, .github/workflows/verify-studio-*.yml | retain pending regression replacement | exact inventory, required checks and equivalent coverage on paired revisions |

Reconcile active ZARC PR #961 and Studio PRs #109 and #115 before touching overlapping implementations. Do not copy entire shared trees, rewrite history, remove published tags, alter the controlled requirements register or discard evidence.

## Verification and merge order

1. Merge Studio archival/ownership increment first. Confirm the archive is byte-identical to the historical ZARC blob.
2. Before executable migration, inventory imports, command entry points, build manifests, assets, portal routes, schemas, tests and workflow consumers for every path; retain shared production dependencies.
3. Pair an immutable ZARC source/build digest with an immutable Studio source and provider/model versions. Studio executes the actual ZARC runtime in admitted virtual environments; synthetic model output must not substitute for unavailable native execution. Every applicable nonphysical verification obligation maps to a runnable procedure; physical-only checks remain outstanding.
4. Review the exact integrated heads, run ZARC independent core checks and portal verification, and run equivalent Studio integration/native/browser checks. Compare test coverage and report unavailable checks explicitly. Retire only the paths with evidenced replacement. This first increment changes documentation only; functional separation is not complete.

## Browser authoring cutover candidate

The compatibility implementation at Studio commit `9ba97ed85997a7c002fce5f4be40e25dc737a5fb` contains the exact upstream project editor, functional workspace and three regression scripts, plus a standalone page shell. The legacy migration workflow passed the original contract and browser tests; Studio-wide Foundation and browser checks passed on the reconciled migration revision; Studio #127 is merged. This candidate replaces the public portal route with a stable link, removes the two standalone editor scripts and their original tests, removes scoped editor-only CSS, and runs the migrated regressions against the exact ZARC candidate via the existing journey workflow. Shared vendor assets, product demonstrator, desktop/native providers and historical trace records remain. Do not merge this candidate before Studio #127 is merged and applicable CI is reviewed.

## Active trace reconciliation

The ZARC-VER-024 and ZARC-ADOPT-052 local candidate mappings exclude the retired browser source paths and original local unit selector. Their retained architecture, topology and provider tests remain mapped; the migrated browser contract and journey are executed separately in the revision-paired legacy-browser job. Historical audits and evidence identities are unchanged. The journey workflow also runs on main pushes to retain integrated coverage after cutover. No cross-repository test is represented as a local test or an acceptance verdict.
