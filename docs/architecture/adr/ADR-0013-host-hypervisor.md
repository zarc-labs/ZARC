# ADR-0013 - Host, HPC and hypervisor integration as an optional profile

Status: Accepted (draft architecture).
Decision owners: Platform Owner.

## Context

ZARC-SYS-001 requires autonomous controller behaviour without a host. ZARC-RT-001 mandates native Zephyr for the embedded reference. ZARC-HOST-001..015 require broker-mediated host links, guest lifecycle independence, resource-isolation substantiation, VHAL/SOME/IP mappings and telemetry constraints. ZARC-TEC-010 requires independent admission of external execution providers.

## Decision

- The core never depends on a host or hypervisor. Host integration is the P-HPC / P-ZONAL profile with CMP-019 as adapter.
- Broker-mediated deployments assign exclusive host-link ownership to the trusted broker; guest lifecycle is independent of physical host state.
- Actual resource assignment and isolation are substantiated from the hypervisor configuration, not assumed from scheduling theory.
- VHAL, SOME/IP, SDV and telemetry mappings preserve approved semantics and authority; compatibility with pinned external releases is explicit.
- An external execution provider is admitted against the same contracts, authority, timing and evidence obligations.

## Consequences

- The reference MCU product is viable without any host stack.
- Host profiles carry additional integration and evidence cost and are never default-enabled.
- Multi-vendor host stacks create compatibility matrices that must be pinned and tested.

## Alternatives considered

- Host-dependent architecture: rejected by ZARC-SYS-001 and the H0 boundary.
- Treating hypervisor partitioning as proven isolation: rejected by ZARC-HOST-011's substantiation requirement.
- Direct guest hardware access: rejected because broker ownership and authority would be bypassed.

## Requirements addressed

ZARC-HOST-001, ZARC-HOST-007, ZARC-HOST-011, ZARC-HOST-013, ZARC-TEC-010, ZARC-SYS-001, ZARC-RT-001.
