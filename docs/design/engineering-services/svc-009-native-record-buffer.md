# ZARC-SVC-009: static record buffer

Selected C11 record-only boundary with separate preallocated fault, trace, log and telemetry partitions, per-class sampling and retention, priority drain, bounded payload and drop/expiry accounting. No I/O, allocation, callbacks or waiting in the producer path. A native host compiler executes overload, priority, expiry and reconciliation tests. The selected owner must serialize access; actual native scheduler allocation and measured control timing remain outside this fixture. No physical device required. Acceptance NOT RUN.
