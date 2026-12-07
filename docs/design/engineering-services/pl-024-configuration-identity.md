# ZARC-PL-024 — staged configuration identity reconciliation

Candidate host-only review boundary using separately pinned local inventory records. The plan allocates all five distinct stages (intended, configured, built, deployed, observed) per controller with separate expected configuration, component and, from build onward, image digests. Each stage names the expected origin, organization, scope and maximum observation age. Evidence records carry those same identities, quality, normalized UTC timestamp and declared uncertainty. Null means inaccessible for a required field, not matching; before build the image field is explicitly not applicable. Nonvalid evidence must not carry trusted identities.

The reconciler preserves both expected and observed records, detects missing or unexpected controllers/stages/components, stale or uncertain time, source mismatches and identity mismatches. It never replaces one stage with another. A MATCH means only the supplied pinned records agree within the declared policy. Actual native manifest/diagnostic export integration, source authentication, time correlation, approved release configuration and independent cross-organization review remain open. No update, device access or deployment authority. Acceptance NOT RUN.

Run: PYTHONPATH=src:. python -m unittest tests.platform.test_configuration_identity -v

CLI: python -m engineering.platform.configuration_identity --plan plan.json --evidence evidence.json --plan-sha256 EXPECTED --evidence-sha256 EXPECTED --as-of-ms UTC_EPOCH_MS --output new-report.json

Pins use the repository canonical JSON convention. Input files are bounded, duplicate JSON keys are refused, existing output is never overwritten, and a held comparison exits 1.

## Local build artifact collection

`engineering.platform.local_build_identity` collects the built-stage observation directly from bounded local configuration, image and component files. An externally pinned inventory allocates controller, origin, organization, scope and expected component IDs; actual identities are SHA-256 digests of the supplied file bytes. Missing or inaccessible files remain null; unexpected component IDs remain visible for reconciliation. The output record is inserted into the existing evidence inventory and independently pinned before reconciliation. This collector does not infer deployment, authenticate the source or clock, establish completeness of a compiled image or prove an immutable build snapshot. Real build-system and native inventory integration, independent review and approved configuration remain open.

Verification: `PYTHONPATH=src:. python -m unittest -v tests.platform.test_local_build_identity`.
