# ZARC-RT-002 — candidate runnable allocation admission

Versioned build-bound runnable descriptors require identity, owner, context type, trigger identity, periodic interval or approved inapplicability, deadline, native priority, blocking bound and explicit CPU, stack, heap, queue and I/O limits. Units are nanoseconds, bytes and items. A missing field is never accepted as inapplicable; a rationale and approval reference must be supplied. Independent stack-owning contexts require a positive allocation. Duplicate IDs, unknown fields, unsupported quantities, out-of-domain priorities and inconsistent timing allocations are refused. The generated approved inventory uses the format for RT-019 reconciliation. Native observations, exact target allocations, approval verification, completeness and release admission remain open; validation of descriptors alone is not acceptance.


## Retained native allocation manifest

The existing native generation and retention entry point now emits
`runnable-allocation-manifest.json` alongside `runnable-allocation-binding.json`.
The manifest is the validated full runnable allocation document with the actual
retained executable SHA-256 as its build identity. The binding includes the
additional canonical JSON `manifest_sha256` field. Both outputs use the existing
atomic JSON file writer (individual files, not a multi-file transaction).
Consumers must retain and compare the exact manifest pin and independently
selected startup, steady-state and memory observations through
`reconcile_runnable_manifest`. This does not authenticate approval, verify
native collection completeness or establish acceptance. The host regression
uses an explicitly synthetic artifact fixture, not a native build.

The allocation source reader consumes at most 1 MiB plus one sentinel byte.
It refuses non-object documents and duplicate JSON object fields, including
nested allocation fields, before generating native declarations. Valid
source byte identities and generated declarations retain their previous semantics.
