# ZARC-ADOPT-081 / ZARC-TEC-009: prepared supplier pilot measurements

Candidate measurement evaluator for a selected supplier pilot. It complements
the matched workflow cost calculator without mixing elapsed first-build time,
porting labor, manual actions, diagnosis or reverification.

The `zarc.prepared-pilot-plan/1` binds a pilot identity, task and staffing
model digests, exact expected outputs per phase, trial count (1–30),
role/count staffing allocations (at most 16 people), prepared environment
identities for ZARC and incumbent, and an optional equivalence review
reference. An unavailable incumbent or equivalence review does not permit a
comparison. Plan identity uses the existing canonical object digest.

Each pinned JSON observation (`zarc.prepared-pilot-observation/1`) binds the
plan, workflow, trial, exact prepared environment, participant, organization
and independence declaration. The four phases have explicit COMPLETED,
FAILED or UNAVAILABLE outcomes. Measured phases provide elapsed offsets,
role-separated person-seconds, manual action count, failure count, artifact
digest and exact output when successful. Missing measurements are retained
as unavailable, not zero; labor cannot exceed the role's allocated time and
phases cannot overlap. First-build starts at the prepared time origin; a
bounded sequence of successful/failed build attempts carries log digests.
The first successful attempt ends the elapsed measurement. The 1,800-second
target is evaluated separately from porting effort.

Porting compares only complete exact-output tasks with the declared
equivalence review and both observations. Differences are expressed in
person-seconds and manual actions (ZARC minus incumbent); diagnosis and
reverification remain separate. The evaluator preserves measured failures
and does not authenticate participant identities, approve baseline
equivalence, or establish economic benefit. In a real pilot the independent
observer and responsible owner must retain the actual artifacts, staffing
records, approved task and baseline equivalence decision.

Call `engineering.local_exchange.prepared_pilot.evaluate` with the plan,
raw JSON observation bytes, externally retained canonical plan digest, and
raw-byte SHA-256 pins. Each observation is limited by the existing benchmark
evidence parser. The result has a canonical digest and acceptance NOT RUN.

Tests: `PYTHONPATH=src:. python -m unittest tests.local_exchange.test_prepared_pilot -v`.
The local engineering workflow discovers these synthetic tests. Real partner
participation, independent measurement, authenticated evidence and acceptance
remain open. Frozen requirements are unchanged.
