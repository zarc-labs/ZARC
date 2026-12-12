# Maintenance turnaround measurement candidate

ZARC-ENG-035 (PORT, G5). The offline host evaluator
`engineering.services.maintenance_turnaround.evaluate` measures declared
diagnosis, authorized recovery and observed restoration milestones using a
single declared observer clock and nanosecond budgets. It accepts a
revision-bound, digest-pinned plan and checks milestone order, target and
clock identity, role allocation, timestamps and evidence-reference syntax.
Missing or unavailable stages never establish restoration. Per-stage and
overall budget overruns are explicitly reported.

The evaluator does not control an ECU or authorize a maintenance operation.
Declared identities, evidence hashes and timestamps are not authenticated
or independently measured by this API. A qualified observer must resolve
the raw evidence, establish clock validity, verify role authorization and
measure the selected commercial/off-highway workflow independently. No
whole-vehicle uptime or formal product acceptance is inferred.

Run the synthetic tests:
`PYTHONPATH=src:. python -m unittest tests.engineering_services.test_maintenance_turnaround -v`.
The existing engineering-services discovery workflow runs this test module.
Exact-revision execution and authoritative trace reconciliation are pending.
