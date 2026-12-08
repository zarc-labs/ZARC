# Native occurrence and grouped signal candidates

ZARC-RT-017: a serialized owner records occurrences separately from work notification. The fixed 32-bit pending count saturates with a latched overflow indication; retrieval is refused while the exact count is unknown. A successful bounded retrieval consumes only the returned count. Native ISR and consumer synchronization, occurrence inventory and recovery authority remain open.

ZARC-CON-028: a serialized owner stages up to 16 selected group members under one epoch and generation. A newer generation discards incomplete staging; stale generation and conflicting duplicate inputs are refused. Publication seals the generation and reports completeness and received-member mask; absent values are not valid. Native concurrent producer synchronization and selected interface integration remain open.

The linked test assertions are executed through the candidate core test entry point on host and selected virtual target. They are references, not proof of execution on this revision or requirement acceptance. No physical qualification is claimed.
