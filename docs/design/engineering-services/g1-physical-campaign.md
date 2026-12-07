# G1 physical campaign evidence assessment

Candidate implementation for ZARC-RT-010, ZARC-RT-012, ZARC-RT-013,
ZARC-SVC-028 and ZARC-SVC-029. Requirement acceptance NOT RUN.

Use engineering.platform.physical_campaign.assessment with an externally
reviewed plan digest, independently acquired timing rows, and a physical
evidence bundle. The reviewer must verify the plan, artifact bytes, source
revision, board identity, workload, calibration and authorization before
relying on the arithmetic. The plan digest is not a signature or proof of
authority. Do not construct it from the supplied evidence at the trust boundary.

The timing trace uses canonical ASCII sequence,release_ns,completion_ns
lines, each ending in LF, starting at sequence zero. The measurement window
is half open; capture the last completion even if after the window. This
candidate supports one periodic benign task with an approved fixed period
and maximum positive release jitter. Independent acquisition must detect
all releases and completions, clock changes, resets and data loss.
A conservative uncertainty overlap is HOLD. Independent response-time
analysis remains a separate approval, not a WCET proof.

Record nonoverlapping flash/RAM allocations from the linker map and
approved available budgets, including reservations and full stack/pool
allocations. Verify runtime high-water trace covers the allocated stacks
and pools; the checker does not parse the linker map or measure the hardware.
For each allocated queue, use the actual lifetime/nominal campaign peak and
usable capacity; saturation is a separate RT-005 campaign.
Existing native queue metrics are an available source, not a physical verdict.

For each indicator domain record owner, unit, interval, tolerance, source
and independent sample timestamps, integer measurements, and loss count.
An unavailable allocated metric is HOLD with reason. This checker compares
one pair per domain; the actual continuous sampling, bounds and instrumentation
remain to be integrated and independently verified.

Reuse the default-denied observation catalog with the reviewed inventory
and policy. Verify product inventory completeness and authorization basis
externally; the catalog result remains REVIEW_REQUIRED.

Run candidate unit tests with PYTHONPATH=src:. python -m unittest
tests.platform.test_physical_campaign -v (on one shell line).
Fixtures are synthetic and never physical qualification evidence.
