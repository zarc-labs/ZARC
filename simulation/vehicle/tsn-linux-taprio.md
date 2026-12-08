# Linux TAPRIO read-only verification

Trace: ZARC-ADOPT-015, ZARC-NET-007.

Compares actual Linux tc JSON readback of one root software TAPRIO schedule with the allocated gate entries, class and queue map, time base and cycle. Unsupported flags, offload, pending admin schedules and mismatched allocation are rejected. The adapter never changes any interface. Dedicated CI alone provisions an isolated network namespace and virtual Ethernet pair with a known schedule, then invokes the read-only provider.

This checks kernel configuration, not actual transmission scheduling, PHC synchronization, hardware offload, competing traffic latency or switch conformance. Acceptance remains NOT RUN.

Public reference: https://www.man7.org/linux/man-pages/man8/TAPRIO.8.html and https://github.com/iproute2/iproute2/blob/v6.12.0/tc/q_taprio.c
