# Linux TAPRIO read-only verification

Trace: ZARC-ADOPT-015, ZARC-NET-007.

Compares actual Linux tc JSON readback of one root software TAPRIO schedule with the allocated gate entries, class and queue map, time base and cycle. Unsupported flags, offload, pending admin schedules and mismatched allocation are rejected. The adapter never changes any interface. Dedicated CI alone provisions an isolated network namespace and virtual Ethernet pair with a known schedule, then invokes the read-only provider.

This checks kernel configuration, not actual transmission scheduling, PHC synchronization, hardware offload, competing traffic latency or switch conformance. Acceptance remains NOT RUN.

`test_native_taprio_readback` in `tests/simulation/test_tsn_linux.py` skips with "dedicated isolated TAPRIO fixture required" unless `ZARC_REQUIRE_TAPRIO=1`, because the readback needs a namespace holding the provisioned `zarc-tsn0` pair that the test observes. The dedicated `verify-tsn-taprio.yml` gate provisions that fixture and sets the variable together; outside that job the configuration cases above run while the readback case reports a stated skip, and that skip is not native readback evidence.

Public reference: https://www.man7.org/linux/man-pages/man8/TAPRIO.8.html and https://github.com/iproute2/iproute2/blob/v6.12.0/tc/q_taprio.c
