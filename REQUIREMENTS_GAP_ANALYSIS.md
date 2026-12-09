# ZARC 5.0.0 - Requirements Realization Gap Analysis

**Generated file.** `python -m engineering evidence gap-analysis` rewrites it;
`--check` fails when the committed copy no longer matches the registers.

- Controlled obligations: **380 requirements + 46 clauses = 426**
- Stakeholder needs: **54**
- Input digest: `sha256:a2a3669229d107c01514001a8c3b39188a34616f51e798bb9b0fef57956ee2e3`
- Controlled verification state: reported as found, never promoted here.

## 1. Cross-reference integrity

| Check | Observed | Expected |
| --- | --- | --- |
| requirements allocated in trace | 380 | 380 |
| trace rows recording a verdict | 0 | 380 |
| obligations carrying a candidate link | 426 | 426 |
| obligations carrying an assessment | 426 | 426 |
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
| DRAFT | 380 |

| Evidence | Count |
| --- | --- |
| NOT RUN | 380 |

## 3. Realization layers (linkage, not evidence)

A candidate link says a design, a source file or a test *names* the
obligation. It is not execution evidence and it is not acceptance.

| Layer | Obligations | Share |
| --- | --- | --- |
| design | 426 | 100.0% |
| source | 426 | 100.0% |
| test | 363 | 85.2% |
| workflow | 356 | 83.6% |
| tri_artefact | 363 | 85.2% |

## 4. Assessment dispositions

| Disposition | Count |
| --- | --- |
| EXTERNAL_GATE | 1 |
| NOT_DEMONSTRATED | 114 |
| NOT_VERIFIED | 134 |
| PARTIAL | 176 |
| PHYSICAL_GATE | 1 |

## 5. Scope distribution

| Scope | Count |
| --- | --- |
| D | 29 |
| H0 | 15 |
| H1 | 17 |
| LAB | 121 |
| P | 153 |
| PORT | 40 |
| R | 5 |

## 6. Verification method distribution

| Method | Count |
| --- | --- |
| Analysis and Test | 28 |
| Analysis, Test and HIL | 16 |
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

None: all 426 obligations carry a candidate link.

## 8. What this report does not claim

- A link is not a test result, and a test reference is not an executed test.
- No obligation here is verified, accepted, or independently reviewed.
- Product acceptance remains `NOT RUN`; physical and independent layers remain
  gated on hardware and a named human signer.
