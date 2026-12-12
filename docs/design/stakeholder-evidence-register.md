# ZARC-ENG-029 — stakeholder evidence register

Candidate implementation of ZARC-ENG-029 / V-ZARC-ENG-029. It complements
the technical stakeholder need assessment, which is not external validation.

Provide a JSON record with schema `zarc.stakeholder-evidence-register/1`,
an integer revision, needs_sha256 (digest of the controlled needs.csv), a
coverage list and an evidence list. Each coverage row declares region, sector,
role, need_id, owner and next_evidence_step. Each evidence row declares id,
region, sector, role, need_id, kind, attribution, subject, source_type,
source_ref, source_sha256, source_date, finding, confidence_limit and
external_owner. Dates are YYYY-MM-DD. Available evidence requires source
identity and date; UNAVAILABLE explicitly uses null for all three source
identity/date fields.

Kinds are DOCUMENTED_PAIN, BENCHMARK_INFERENCE, ENGINEERING_HYPOTHESIS,
PARTNER_CONFIRMATION and UNAVAILABLE. Attributions are SPECIFIC_STAKEHOLDER,
SURVEY_POPULATION and PROGRAM_OBSERVATION. Partner confirmation requires a
specific stakeholder and a PARTNER_RECORD source type; the tool reports only
declared, unverified confirmation. It does not authenticate any record.

```sh
python -m engineering.tooling.requirements.stakeholder_evidence_register --register register.json --needs docs/requirements/5.0.0/needs.csv --as-of YYYY-MM-DD --output report.json
python -m unittest tests.test_stakeholder_evidence_register -v
```

For revision 2 and later, add `--previous previous-register.json`. Both snapshots
must validate against the same controlled needs baseline and have consecutive
revision numbers. The report identifies the previous snapshot digest and
added, removed and modified coverage keys and evidence IDs. This is a
comparison of supplied snapshots, not authentication or proof of historical
custody. Retain the snapshots for review; a changed needs baseline requires
a separate controlled migration decision.

The report lists missing or unavailable selected evidence as OPEN, with
owner and next evidence step, and also lists unselected controlled needs.
Exit 1 identifies selected open gaps; exit 0 does not imply comprehensive
coverage or stakeholder validation. Invalid metadata is refused.
Store reviewed register versions and source records under authorized access;
do not commit confidential partner evidence to the public repository.

The included synthetic tests do not establish actual partner confirmation
or source accuracy. Actual region/sector/role selection, evidence gathering,
owner reviews and controlled process integration remain open. No physical
device is needed; acceptance remains NOT RUN.

## Worldwide stakeholder validation direction

The [owner direction](../governance/worldwide-stakeholder-validation-2026-12-12.json) and [initial register](stakeholder-evidence/worldwide-register-revision-1.json) establish an initial open evidence collection queue across eleven regions and all 54 controlled needs. Coverage selection is not confirmation or representative sampling. The initial register intentionally contains no evidence records; the existing validator should report open gaps. Use consecutive reviewed snapshots for new evidence and preserve lawful source rights, independent corroboration and paid-pilot gates.
