# Risk and change review worklists

Candidate implementation for #369 (MAN.5) and #367 (SUP.10). ARC-023 and ARC-024 remain authoritative draft registers. Their risk ratings, proposed changes and owner roles are not changed by this utility. Candidate links to issues and #408 technology work packages are engineering suggestions, not owner-approved traceability.

Run at architecture gates, on a risk trigger or proposed change, and at a proposed 30-day cadence. Supply the actual revision, date and separately retained review records; use an empty JSON list when records are unavailable.

```sh
python -m engineering.tooling.governance.governance_review --risks docs/architecture/5.0.0/23-risks.md --changes docs/architecture/5.0.0/24-change-requests.md --reviews reviews.json --revision ACTUAL_40_HEX_COMMIT --as-of YYYY-MM-DD --output governance-review.json
```

Each review record must have string fields `id`, `revision`, `register_sha256`, `date`, `owner_role`, `evidence_sha256`, and `finding`. The digest refers to the actual retained review evidence. The tool validates metadata and input consistency, not authenticity or the existence of external evidence. Missing, stale, changed or unmapped records are held. Exit 0 means review inputs are present, never risk acceptance or a CR decision. Exit 1 means at least one hold. Malformed input is refused. Outputs must be distinct from inputs.

Risk owners assess triggers and mitigation, record evidence, and escalate materialized risks as findings under ARC-027 and scope changes under ARC-024. CR owners record impact, authority, rationale and date, and follow the existing controlled rebaseline process (ZARC-R3-GV-07) for any approved normative change. Only authorized people may accept residual risk, decide a CR, or approve publication; this tool does none of these. In particular RISK-009 remains subject to real independent reviewer availability (#318/#319). The C integration coordinator should review candidate links and integrate the report without silently updating register statuses.

Run scoped tests with `python -m unittest discover -s tests -t . -p test_governance_review.py`.
