# P01 extension integration disposition

Integrated branch `feat/p01-persistent-diagnostics-image-equivalence` from
`f836daf6f547a94c33458ea0592f60c677d3eeec` into the current main candidate. The original branch commit remains
in Git history.

The ELF/Intel HEX/BIN equivalence implementation and auxiliary plant fixtures
were integrated through PR #719, including newer shared auxiliary coupling.
The gate now checks retained image bytes for the single controller and all
seven network roles/variants, while preserving all current Robot cases and
exact artifact inventories. The physical offline correlator requires that
file-image evidence before comparing readback. This is not a loaded-memory
or physical acceptance claim.

The older optional `ZARC_P01_PERSIST_DIAG` journal used the generic storage
partition and a separate synchronous record format. It is superseded in the
current tree by the dedicated `ZARC_P01_DIAG_FLASH` provider, the shared
`diagnostic_journal.h` format, durable boot markers and bounded flash consumer.
The obsolete alternate codec, profile, source, application changes and build
hooks are not reintroduced; their original bytes remain in the merged
history. No media compatibility or automatic migration is claimed.
Native flash execution and physical evidence remain open.

The previously deleted Renode workflow is not restored by this reconciliation.
No requirement baseline or full acceptance decision is changed.
