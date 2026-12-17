<!-- SPDX-License-Identifier: Apache-2.0 -->
# License aggregate disposition — issue #1370 (2026-12-17)

- Record type: owner-decision record executed under delegation (DELEGATED_AGENT provenance).
- Decision authority: owner directive of 2026-12-17, "Take all the owner decision by you
  on behalf of me", anchored by `docs/governance/owner-delegation-2026-12-17.md` and
  `docs/governance/delegated-decisions-2026-12-17.md`. Executed by the
  `fix/zarc-roadmap-licensing` wave agent (DELEGATED_AGENT_EXECUTED_2026-12-17). No human
  identity is asserted for this decision.
- Basis commit: ZARC `343a7e5bcbc489439e0f1c5c41f58ca0fd64a774` (origin/main).

## Question put to the owner (issue #1370)

`REUSE.toml` carries an aggregate annotation declaring `SPDX-License-Identifier = "MIT"`
over `src/**` (and most of `docs/`, `tests/`, `website/`, `simulation/`), while the root
`LICENSE` is Apache-2.0 and `LICENSE-MIT` preserves the original grant. 63 `.py` files
under `src/` carry no inline SPDX header. The issue asked whether the src aggregate
contradicts the dominant inline grant and root license, and requested an owner disposition:
either (a) complete the Apache-2.0 header migration for the remaining files and narrow the
src aggregate, or (b) formally declare the src aggregate as a per-file-class
MIT-with-Apache-2.0 dual posture.

## Measured facts at the basis commit

- `src/` contains 866 tracked files, of which 484 are `.py`. Exactly 63 `.py` files carry
  no `SPDX-License-Identifier` header — matching the count reported in issue #1370. The
  full list is reproduced in the appendix below. A further 10 non-`.py` files under `src/`
  (CMake/`.c`/`.h`/`.cpp`/`.hpp`/`.conf` and similar) also lack inline headers.
- `REUSE.toml` contains a separate owner-approved `precedence = "override"` annotation
  (Apache-2.0) covering the 1,479-path migrated first-party inventory recorded in
  `docs/governance/apache-header-integration-2026-12-16.md`. REUSE precedence is
  override-over-aggregate, so cleared files resolve to Apache-2.0 regardless of the
  aggregate.
- The 2026-12-16 scoped migration explicitly retained residuals as review items, not
  clearance: 57 workflow definitions, 18 possible external-origin notices, 13 out-of-scope
  paths, 3 author-history exceptions, 1 attribution exception, 1 ambiguous header
  (`apache-header-integration-2026-12-16.md`).
- `docs/governance/licensing-closure-2026-12-12.json` records the owner declaration
  (ownership of original project code; third-party excluded) and the constraint: "No
  blanket relicense of vendored material, assets or contributions not owned or authorized
  by the declaring owner." Migration strategy A (file-level provenance review, then
  migrate authorized material) is the confirmed owner direction; LC-01-B/C remain OPEN.
- `LICENSING.md` (maintainer direction 2026-12-15): Apache-2.0 is the default for
  eligible new first-party material; existing files retain their applicable original
  licenses until individually cleared and explicitly relicensed; the original MIT grant is
  preserved verbatim in `LICENSE-MIT`.

## Disposition

**Option (b) is adopted, and option (a) is rejected as premature.** The `src/**` (and
peer-directory) MIT aggregate annotation in `REUSE.toml` is confirmed as an **intentional,
REUSE-compliant dual posture**, not a contradiction:

1. The root `LICENSE` (Apache-2.0) is the default license for the project going forward
   and for all eligible new first-party material, per the 2026-12-15 maintainer direction.
2. `LICENSE-MIT` preserves the original MIT grant verbatim; both standard texts are
   available under `LICENSES/`.
3. The MIT aggregate annotation is the REUSE fallback that applies **only** to files that
   carry no inline SPDX header and no override annotation — i.e., first-party legacy
   material not yet cleared through the LC-01-B/C provenance screening. For those files the
   applicable grant is the preserved original MIT grant.
4. Every cleared, newly authored, or owner-approved file is governed by its inline Apache-2.0
   SPDX header and/or the `precedence = "override"` Apache-2.0 annotation in `REUSE.toml`;
   REUSE precedence makes the aggregate irrelevant for those files.

Completing the migration for the 63 remaining `.py` files now (option (a)) would require
per-file origin, copyright-holder and relicensing-authority review first. The current
residual set overlaps the deliberately retained screening residuals, and a blanket header
insertion would violate the recorded migration constraint against blanket relicensing of
contributions not yet individually cleared. Per-file migration therefore stays queued under
LC-01-B/C of `licensing-closure-2026-12-12.json`, executed one file class at a time with
recorded provenance.

## Consequences

- REUSE-compliance and distribution-packaging license claims may proceed on the documented
  dual posture: redistributions must carry both the Apache-2.0 root license and the
  preserved MIT notice for applicable legacy material (both already present at the root and
  under `LICENSES/`).
- `LICENSING.md` gains an explicit reconciliation section so the aggregate-vs-root
  relationship is stated where distribution readers look, rather than only inferable from
  `REUSE.toml` precedence.
- No file license changed by this record: no SPDX headers were added or edited, no
  aggregate or override annotation was narrowed, and no historical grant was altered.

## Honesty boundary

This is an owner governance disposition, not legal advice, not independent verification,
and not a rights clearance for any individual file. LC-01-B (classification), LC-01-C
(migration), LC-01-D (distribution rights) remain OPEN and LC-01-E remains NOT RUN in
`licensing-closure-2026-12-12.json`. Third-party and vendored material terms are untouched.
The whole-tree licensing inventory remains a review queue, not proof of rights.

## Appendix — the 63 `src/**/*.py` files without an inline SPDX header at 343a7e5b

```
src/engineering/__init__.py
src/engineering/local_exchange/__init__.py
src/engineering/local_exchange/cases.py
src/engineering/local_exchange/change_impact.py
src/engineering/local_exchange/cli.py
src/engineering/local_exchange/input_inspection.py
src/engineering/local_exchange/json_schema.py
src/engineering/local_exchange/model.py
src/engineering/local_exchange/offline.py
src/engineering/local_exchange/one_to_many.py
src/engineering/local_exchange/one_to_many_campaign.py
src/engineering/local_exchange/package.py
src/engineering/local_exchange/permissions.py
src/engineering/local_exchange/recipient_review.py
src/engineering/local_exchange/registry.py
src/engineering/local_exchange/report.py
src/engineering/local_exchange/serialization.py
src/engineering/local_exchange/trace.py
src/engineering/local_exchange/validate.py
src/engineering/local_exchange/verify_package.py
src/engineering/platform/arxml_inventory.py
src/engineering/platform/arxml_references.py
src/engineering/platform/arxml_schema.py
src/engineering/platform/campaign_journal.py
src/engineering/platform/coordinated_update.py
src/engineering/platform/dependency_inventory.py
src/engineering/platform/inference_evaluation.py
src/engineering/platform/interoperability.py
src/engineering/platform/local_tls.py
src/engineering/platform/mobility_formats.py
src/engineering/platform/native_variant.py
src/engineering/platform/oci_layout.py
src/engineering/platform/platform_dashboard.py
src/engineering/platform/platform_inventory.py
src/engineering/platform/platform_report.py
src/engineering/platform/signed_campaign.py
src/engineering/platform/signed_update_review.py
src/engineering/platform/supply_chain_statement.py
src/engineering/platform/update_review.py
src/engineering/platform/variant_resolution.py
src/engineering/platform/vhal_observation.py
src/engineering/platform/vhal_stream.py
src/engineering/platform/virtual_mobility.py
src/engineering/tooling/architecture/gen_architecture_traceability.py
src/engineering/tooling/architecture/verify_architecture.py
src/engineering/tooling/dependencies/dependency_review.py
src/engineering/tooling/governance/bootstrap_master_task_register.py
src/engineering/tooling/governance/governance_review.py
src/engineering/tooling/governance/reconcile_master_task_register.py
src/engineering/tooling/governance/update_master_task_register.py
src/engineering/tooling/publication/build_requirements_site.py
src/engineering/tooling/publication/verify_experience_browser.py
src/engineering/tooling/publication/verify_site.py
src/website/__init__.py
src/website/architecture_pages.py
src/website/architecture_sections.py
src/website/build.py
src/website/data.py
src/website/layout.py
src/website/overview.py
src/website/overview_pages.py
src/website/project_pages.py
src/website/prototype_plan.py
```