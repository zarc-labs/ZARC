# Host processor observations — version 2

Audit finding ZARC-REV-000001: absolute host monotonic nanoseconds are not necessarily JavaScript-safe integers even when a short workload is measured. The producer now emits `zarc.host-processor-observations/2`. Each endpoint in the three window arrays is a canonical unsigned decimal string (0 through 2^64−1); `clock_encoding` declares UINT64_DECIMAL_STRING. Consumers must select the schema explicitly and parse strings losslessly (for example Python int or JavaScript BigInt). Do not convert them to floating point. Version 1 historical records remain unchanged and used numeric endpoints.

If the ordered clock sequence is invalid, window endpoints are null, clock_status is UNAVAILABLE with a reason, and core deltas and thermal verdicts are unavailable. Raw bounded samples are retained for diagnosis. Invalid CPU duration measurements are null with a reason, independently of the monotonic window. Completed and failed workload outcomes are retained, including the exception class where applicable. CPU durations retain the existing safe integer limit; no value is clamped or substituted with zero.

The selected host counters and thermal samples remain host-only, not ECU attribution or calibrated physical evidence. Acceptance remains NOT RUN. Repository code searches found no existing window-field or schema consumers outside the producer; external consumers must explicitly migrate to v2.

The fixed-priority analyzer also uses the existing runnable allocation identity validator (ZARC-REV-000002). Namespaced slash and colon identities are retained verbatim; identity length, duplicate rejection, scheduling restrictions, exact input pins and HOLD semantics remain enforced.
