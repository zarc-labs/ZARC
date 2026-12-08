# IPC provider incarnation lifecycle

Trace: ZARC-CON-012, ZARC-CON-018, ZARC-INT-001.

The private Unix socket and gRPC fixtures share a provider-incarnation admission check. Each newly created endpoint has a fresh identity, independent of the logical registry epoch. A stale client's mutation is refused before reaching the registry, even when both processes begin at epoch one. Refusals carry the current provider identity, allowing a client to invalidate a stale session without automatically replaying a request. Ordinary application refusals with an unchanged provider identity preserve the existing fixture semantics.

A regression starts two independent Unix endpoint processes on the same allocated path and proves the old session cannot reset the new registry. The existing actual gRPC fixture test covers the shared admission code and RPC lifecycle when the pinned SDK is installed. No authentication, persisted request deduplication, production interoperability, approved ICD or safety evidence is implied. Acceptance NOT RUN.
