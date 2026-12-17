# License clearance queue (LC-01-B/C)

Generated register of first-party Python files that do not yet carry an inline
`SPDX-License-Identifier` header. These files remain covered by the aggregate
MIT annotation in [REUSE.toml](../../REUSE.toml) as the dual-posture fallback
described in [LICENSING.md](../../LICENSING.md) and the
[license aggregate disposition record](license-aggregate-disposition-2026-12-17.md);
this queue is a review input, not a rights clearance and not proof of release
qualification.

## Measurement

- Measured: 2026-12-17 at revision `27edbbcb`.
- Method: every tracked `*.py` file in the tree; a file counts as covered when
  its contents contain an `SPDX-License-Identifier` line (inline header or
  in-file declaration).
- Result: 1035 of 1109 Python files carry an inline SPDX identifier (93.3%);
  the 74 files below do not.
- Reproduce with:
  `grep -rl "SPDX-License-Identifier" --include="*.py" . | sort` against the
  full tracked-file list, then take the set difference.

Clearance follows the LC-01-B (classification) and LC-01-C (migration) items of
the [licensing closure record](licensing-closure-2026-12-12.json): record origin,
applicable license, copyright holders and authority to relicense before any
header is inserted. Blanket header insertion without per-file provenance review
is prohibited by the recorded migration constraints.

## Files without an inline SPDX header (74)

```text
simulation/hardware-validation/test_hardware_validation_run.py
simulation/os-profiles/run.py
simulation/os-profiles/test_os_profiles_run.py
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
tests/local_exchange/__init__.py
tests/local_exchange/helpers.py
tests/platform/__init__.py
tests/simulation/test_p01_live.py
tests/simulation/test_p01_project_build.py
tests/test_e01_contract_parity.py
tests/test_master_task_register_bootstrap.py
tests/test_master_task_register_updates.py
```