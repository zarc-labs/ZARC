# Linux Ethernet link provider

Trace: ZARC-ADOPT-013, ZARC-CON-012.

Read-only sysfs carrier, interface index, speed and duplex integration for the existing Link state machine. Interface replacement, inaccessible attributes, carrier loss and unsupported speed invalidate the previous generation. Recovery is an explicit approved operation, not a network-interface mutation.

PHY identity remains a trusted external allocation; Linux sysfs carrier/speed does not establish automotive electrical or transceiver identity. Tests use synthetic sysfs attributes, not physical measurements. No actual PHY conformance, throughput or independent peer evidence. Acceptance NOT RUN.
