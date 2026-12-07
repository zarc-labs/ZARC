# Power-domain observation and sequencing

Candidate ZARC-SVC-023 and ZARC-ADOPT-007 logical observation support.
A caller-pinned synthetic allocation defines each domain's dependencies,
steady and inrush current limits, voltage and temperature bounds, feedback
freshness, transition window and reviewed fallback classification. The
observer refuses unallocated or incompatible transition proposals,
serializes proposals, reserves the declared aggregate inrush allocation,
requires dependency-aware startup and reverse shutdown observations, and
confirms only fresh matching steady-state feedback. Lost, regressed or
out-of-allocation feedback holds affected domains; explicit observed-off
reconciliation is required. The observer retains independent protection as
an external responsibility. It does not generate electrical commands,
switch hardware, claim calibrated sensor values or authorize recovery.
The zero-voltage/current off observation is a deliberately restricted
synthetic contract, not a universal electrical acceptance threshold.
Actual low-voltage bench, physical current sensing, fault protection,
approved product sequencing and qualification remain outstanding.
Acceptance remains NOT RUN.
