# ARC-026 - Commercial feasibility and differentiation

Status: draft. No revenue, price or market-share figure in this document is a forecast. Cost figures are absent where no measured basis exists; the document states what must be measured and by whom.

## 1. Honest position

ZARC is an MIT-licensed platform in architecture phase. It has no paying customer, no production user and no cost data from a real deployment. Any commercial claim today would be an assumption. The active requirements already forbid unsupported claims: benefit requires repeatable improvement against a matched incumbent workflow (ZARC-R3-EC-03), costs must be measured against that workflow (ZARC-R3-EC-01), and leadership claims require an adoption-readiness review (ZARC-ADOPT-082).

## 2. Value hypothesis (to be tested, not asserted)

| Hypothesis | Who benefits | Test | Requirement |
| --- | --- | --- | --- |
| Contract-first design lowers re-verification when a transport or RTOS changes | Tier-1 integrators, OEM platform teams | Substitute a provider under an unchanged contract and measure re-verification | ZARC-R3-SU-02, ZARC-ENG-011 |
| A small minimal core reduces per-ECU footprint and BOM pressure | Cost-sensitive body/zonal ECUs | Compare flash/RAM and unit cost on a matched target | ZARC-PRF-002, ZARC-RT-012 |
| Independent evidence cuts audit effort | Quality and safety organisations | Measure evidence preparation and review effort | ZARC-VER-001, ZARC-EVD-002 |
| Offline-first SDK helps suppliers in restricted networks | Suppliers in controlled environments | Timed offline build experiment | ZARC-TEC-011, ZARC-ADOPT-035 |

None of these is proven. Each has a planned measurement; none has a result.

## 3. Cost drivers (known categories, unknown magnitudes)

- **Engineering:** core runtime, bindings, tooling, verification kits, documentation.
- **Verification:** HIL fixtures, correlation campaigns, independent reviewers, conformance runs.
- **Legal/compliance:** licences (ASAM, AUTOSAR documents, possibly QNX), regional compliance kits, patent review.
- **Operations:** CI capacity across configurations, vulnerability response, LTS maintenance.
- **Adoption:** pilots, migration tooling, training, developer support.

Magnitudes must come from the pilot measurements (ZARC-R3-EC-01). Publishing a total cost of ownership before then would violate the requirement's own evidence standard.

## 4. Pilot structure

Three paid pilots are mandatory before an adoption claim: vehicle, industrial, and zonal/HPC (ZARC-ADP-001). Each requires agreed scope, approved budget, a named owner, measured outcomes and published results including negatives. Cost and resource limits are agreed with each organisation before evaluation, with acceptance by the party bearing any cost transfer (ZARC-R3-EC-02). A pilot that fails is published; a negative result is evidence, not a marketing problem.

## 5. Differentiation that is architectural, not aspirational

- **Contract/transport separation with admission of alternative providers** - measurable by provider substitution (ZARC-TEC-010, ZARC-ENG-011).
- **Evidence with independent acceptance** - the producer cannot self-accept (ZARC-EVD-002).
- **Profile composition that keeps non-core code out of the core image** - measurable by image contents and budgets (ZARC-PRF-002).
- **Explicit AI authority boundary** - AI cannot act directly on physical resources (ZARC-ADOPT-054).
- **Honest limitations** - support matrix generated from maturity records (ZARC-ADOPT-043, ZARC-PRF-003).

These differentiators are structural and can be verified by a sceptical customer. That is their commercial value: they are checkable.

## 6. Risks to commercial viability

- Cost of maintaining many configurations in CI may exceed subscription or support revenue (RISK-007, RISK-020).
- Safety and security assurance effort may be larger than a per-seat model can fund.
- Incumbent ecosystems have tooling lock-in and trained staff; switching cost may dominate any technical benefit (ZARC-ADOPT-082).
- Paid pilots may not materialise; without them the commercial case is unproven by definition (ZARC-ADP-001).

## 7. What would falsify the commercial case

- Pilots show no measurable advantage over a matched incumbent workflow after equal verification obligations (ZARC-R3-EC-03).
- Total first-use and recurring cost, measured by participating organisation, exceeds the matched workflow at the agreed horizon (ZARC-R3-EC-01).
- Adoption-readiness review finds a stakeholder group for which the platform creates more work than it removes (ZARC-ADOPT-082).

## 8. Access and participation

Accessibility, contributor cost and geographic participation barriers are identified with mitigations (ZARC-STD-059). A platform that only works for large, well-funded teams in one region has a commercial ceiling regardless of its technical merit.

## 9. Status

Commercial feasibility: **not demonstrated**. The architecture is designed so that the claims can be tested cheaply and honestly. Until pilots publish measured outcomes, this chapter is a test plan with a value hypothesis, not a business case.

## 10. External comparison boundary

ARC-029 records structural alignment with public SDV descriptions, including an industrialized features/OS/suite framing. Alignment is not a commercial result. ZARC has no production volumes, cost model, line-cycle data or supplier agreements, and nothing in this package supports a claim that a ZARC-based programme will achieve another supplier's cost, scale or industrialization outcomes (ZARC-ADP-001, ZARC-R3-EC-01).

## 11. CR-010 owner direction

The [commercial pilot direction](../../governance/cr-010-commercial-pilot-direction.json) records the approved paid-pilot strategy, with three unallocated candidate segment slots and a separate free/sponsored preliminary evaluation route. No preliminary evaluation is counted as a paid pilot without qualifying evidence. Contract value, timing, budget and acceptance criteria remain engagement-specific and require explicit approval before commitment. The existing measurement tools are preparation only. CR-010 remains open; no actual commercial engagement or benefit is asserted.
