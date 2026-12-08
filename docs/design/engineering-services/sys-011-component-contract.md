# SYS-011: reusable component descriptor and composition

The candidate placement-independent contract validates stable identity,
release, typed ports, runnable triggers and execution limits, resource
allocations, lifecycle deadlines, dependencies, criticality, failure policy,
state schema digest and accountable maintainer. Composition rejects invalid
routes, unconnected mandatory inputs, dependency cycles, duplicate component
or exclusive resources, and over-budget allocations. Each implementation
identity binds to the exact descriptor digest; the same descriptor supports
standalone and multi-component admission. Changing implementation identity
does not change unrelated descriptors or route identities.

Unit fixtures validate standalone and two-component composition, replacement
identity, and negative cases. These are engineering admission checks, not
native component execution, independent third-party compatibility evidence,
schedulability or isolation under RT-026. Actual independently authored
implementation replacement and native runtime build/execution remain open.
Acceptance NOT RUN.
