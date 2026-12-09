# Dependency review inputs and draft attribution

Candidate process for ACQ.4 (#372), WP43 and IDC-19. The ARC-025 register is
an inventory of candidates, not a resolved bill of materials. Each named role
owner should review their actual selected versions, advisory sources, support
status, distribution obligations and update impact every 30 days, and after
an upstream change or advisory. The integration owner should reconcile reports
before release; accountable approval and legal review remain separate.

Run from the repository root with a separately prepared JSON inventory:

```sh
python -m engineering.tooling.dependencies.dependency_review --register docs/architecture/5.0.0/25-dependencies-licensing.md --inventory resolved.json --as-of 2026-12-06 --report dependency-review.json --notice NOTICE.draft.txt
```

The inventory is a list of objects with these string fields: `id`, `version`,
`owner`, `checked` (ISO date), `latest`, `advisories` (none-reported/open/unknown),
`support` (supported/ended/unknown), `license`, `source`, `evidence_sha256`,
`distribution` (distributed/not-distributed/unknown), `notice` (actual supplied
attribution text), `change` (unchanged/pending-review/unknown). The source and
hash refer to retained review evidence; this tool does not authenticate or
fetch that evidence. Do not mark an unselected candidate as resolved without
recording a truthful disposition. Composite register entries need a separate
component inventory and review before any release decision.

Missing, expired, changed, unsupported or unresolved inputs are held. Exit 1
means at least one hold; exit 0 means only that review inputs passed the bounded
checks. Each run writes a new pair of records: report or notice paths that already
exist are refused, so earlier snapshots are preserved for separate review rather
than replaced. The report binds the exact input bytes. Draft attribution includes only
eligible distributed entries and is not a complete legal NOTICE. The owner must
review the actual licence texts, notices, component inventory and obligations,
including DEP-003, DEP-008, DEP-022, DEP-026 and DEP-027. Updates require change
impact review under ZARC-VER-021; release evidence remains under ZARC-VER-003.
No online check, legal approval, release authorization or independent assessment
is asserted by this tool. Test with `python -m unittest discover -s tests -p test_dependency_review.py`.
