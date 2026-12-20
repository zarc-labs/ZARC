# ZARC 5.0.0 - Requirements Realization Gap Analysis

Commit pin: 41cb1dcd5d9e98087794da64d51759a9ce619dcb

**Generated file.** `python -m engineering evidence gap-analysis` rewrites it;
`--check` fails when the committed copy no longer matches the registers.

- Controlled obligations: **382 requirements + 46 clauses = 428**
- Stakeholder needs: **54**
- Input digest: `sha256:6c61b685f0dd6e8d226bf8c29da3e16583f93193ba6ce2137e65d7f0f9b68f75`
- Controlled verification state: reported as found, never promoted here.

## 1. Cross-reference integrity

| Check | Observed | Expected |
| --- | --- | --- |
| requirements allocated in trace | 382 | 382 |
| trace rows recording a verdict | 0 | 382 |
| obligations carrying a candidate link | 428 | 428 |
| obligations carrying an assessment | 428 | 428 |
| clauses whose parent requirement exists | 46 | 46 |
| link rows naming an unknown obligation | 0 | 0 |
| assessments naming an unknown obligation | 0 | 0 |
| needs referenced but not declared | 0 | 0 |
| needs covered by a requirement | 54 | 54 |
| register counts agreeing with the manifest | 1 | 1 |

## 2. Controlled verification state

The register is the authority for verification, and it has not been touched:

| Status | Count |
| --- | --- |
| DRAFT | 382 |

| Evidence | Count |
| --- | --- |
| NOT RUN | 382 |

## 3. Realization layers (linkage, not evidence)

A candidate link says a design, a source file or a test *names* the
obligation. It is not execution evidence and it is not acceptance.

| Layer | Obligations | Share |
| --- | --- | --- |
| design | 428 | 100.0% |
| source | 428 | 100.0% |
| test | 417 | 97.4% |
| workflow | 412 | 96.3% |
| tri_artefact | 417 | 97.4% |

## 4. Assessment dispositions

| Disposition | Count |
| --- | --- |
| EXTERNAL_GATE | 3 |
| NOT_DEMONSTRATED | 103 |
| PARTIAL | 317 |
| PHYSICAL_GATE | 5 |

## 5. Scope distribution

| Scope | Count |
| --- | --- |
| D | 29 |
| H0 | 15 |
| H1 | 17 |
| LAB | 121 |
| P | 155 |
| PORT | 40 |
| R | 5 |

## 6. Verification method distribution

| Method | Count |
| --- | --- |
| Analysis and Test | 29 |
| Analysis, Test and HIL | 17 |
| Independent review and test when the acceptance criterion specifies a fixture | 18 |
| Review | 3 |
| Review and Analysis | 83 |
| Review and Test | 22 |
| Simulation | 10 |
| Test | 6 |
| Test and Analysis | 27 |
| Test and HIL | 1 |
| Test and Inspection | 137 |
| Test and Review | 11 |
| Test and Simulation | 18 |

## 7. Obligations with no candidate link

None: all 428 obligations carry a candidate link.

## 8. What this report does not claim

- A link is not a test result, and a test reference is not an executed test.
- No obligation here is verified, accepted, or independently reviewed.
- Product acceptance remains `NOT RUN`; physical and independent layers remain
  gated on hardware and a named human signer.
