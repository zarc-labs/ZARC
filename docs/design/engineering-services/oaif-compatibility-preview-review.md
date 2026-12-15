# Native compatibility preview — engineering review only

Refs ZARC #1301, OAIF #92/#93. Parent ZARC candidate c862d4c5dcd3abfe755fa63a966c1307f5e3bf22.
The existing public native APIs are unchanged. The new header is scoped to
the existing native test targets; no runtime product registration or
execution path is added. It provides explicit review results, not OAIF
statuses or production permissions.

Lifecycle preview validates a finite local registry, dependency resolution
and acyclicity, common stored health states, caller-declared version and
nonwrapping uint32 clock range, previous completion, all preconditions and
inclusive deadline. Only READY→STOPPED/DEGRADED and DEGRADED→STOPPED/READY
are eligible. STARTING, FAILED, UNAVAILABLE and direct STOPPED→READY are
not silently translated. A requested change that requires a dependency
degradation cascade is refused. The existing native transition runs only
on an isolated copy; no expiry disposition or refusal accounting is applied
to the source. It checks the resulting health/restart fields. This is a
limited local preview, not an implementation of OAIF immutable event
history, governed configuration identity, clock calibration or cancellation.

Provider preview compares an explicit local profile snapshot, requires
every requested role bit, realized mandatory features and compatible
direction, and runs existing admission and exchange functions on a
copy. It does not activate a live link, recover a live session, authorize
an identity or invoke any provider. A local numeric semantics ID is not a
digest. OAIF two-endpoint exact semantic/representation digest negotiation
and reviewed feature-to-bit mappings remain necessary before an approved
provider adapter can exist. No asserted mapping is added here.

Both native test targets now exercise the preview and verify original
objects remain unchanged. The existing offline combined runner is pinned
to the earlier candidate; it must be updated after these additional review
changes before a combined checkout run. Existing native semantics,
requirements and production pins remain unchanged. Independent qualification
and full interoperability remain NOT RUN.
