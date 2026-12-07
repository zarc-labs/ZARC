# Native resource provider selection

Candidate increment for ZARC-PL-002, ZARC-SYS-002 and ZARC-SVC-004.
The static resource bank gives the existing native application broker a
versioned provider interface. It checks the complete declared logical mask,
exact ABI, provider and physical identities, semantic identifier and value
range. Physical identities are unique within the declared bank. Substitution
while stopped preserves the logical semantic contract and range, and cannot
occur until prior acquisitions have been released. Startup acquires in
resource order; cleanup reverses that order and retains failed acquisitions
for explicit retry. Write failure withdraws that resource until stop/start,
without changing independently allocated resources.

The host regression calls the real native runtime ownership path with two
logical resources and a replacement provider. It tests denial, invalid
range, failed acquisition/release, restart, scoped provider failure and
substitution without changing application descriptors. The platform owner
must stop the runtime before changing or stopping the broker, and start the
broker before starting the runtime. No direct service calls into the bank
are authorized. Callbacks are synchronous and trusted; no hardware
discovery, cross-bank physical ownership, shared arbitration, preemption,
or physical effect confirmation is implied. Actual selected physical and
simulated provider builds, dependency audits, feedback and qualification
remain open.
