# Vehicle mode coordination

Candidate for ZARC-SVC-018 and ZARC-SVC-019. The logical coordinator uses an
externally pinned policy for NORMAL, SLEEP, WAKE, SERVICE and DEGRADED.
Endpoint types separate hosts, controllers, services and networks. Selected
mode transitions require authorization, a bounded window, and fresh
post-request observations for every endpoint; availability also requires
its declared dependencies. A controller or host restart has its own epoch,
invalidates an in-flight transition, and does not invent new observations
for other endpoints. A denied transition leaves the previous state unchanged.

Network wake reasons are individually allocated. The bounded queue records
multiple reasons, rejects repeats and stale epochs, reports drops and latches
unresolved loss after gaps, saturation or restart. Reconciliation requires a
trusted current-epoch sequence floor and a drained endpoint queue. A wake
observation never itself changes mode. No physical commands, actual selective
wake driver, authentication, autonomous recovery, or approval are provided.
Tests use a synthetic policy and logical observations only. An approved
mode matrix, actual target network provider and independent peer verification
remain external evidence. Acceptance remains NOT RUN.
