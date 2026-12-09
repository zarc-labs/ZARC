# Release evidence inventory check

Candidate IDC-20 / #373 / ZARC-VER-003 tooling, following `docs/verification/release-plan.md`. It verifies retained local evidence bytes against a supplied candidate manifest, not product release eligibility.

Use `python -m engineering.tooling.verification.check_release_evidence --root <evidence-directory> --manifest <manifest.json> --revision <full-commit-sha>`. The manifest has schema `1`, `revision` (the full candidate Git SHA), and `artifacts` (a mapping from role names in the tool's `ROLES` tuple to objects containing `path` relative to the evidence root and lowercase `sha256`). Missing roles are reported explicitly. Paths may not traverse the root or use symbolic links. Files must be nonempty and at most 128 MiB. Run against a stable, trusted local snapshot; concurrent filesystem mutation is outside this check's scope.

Exit zero means all listed required roles have matching bytes, not that any role is authentic, complete or approved. A missing or mismatched role returns nonzero. The report always retains `release: HOLD`; no authorization, signature verification, reproducibility assessment, independent acceptance, safety/security qualification, deployment or tag creation is performed. Retain the report with the actual candidate and review each role against the release plan. Existing pending requirements and draft architecture remain external gates. This is not a new normative requirement or a release decision.

Scoped tests: `python -m unittest discover -s tests -p test_check_release_evidence.py`.
