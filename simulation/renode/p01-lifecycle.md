# Selected P01 diagnostic and lifecycle candidate

The native runtime's bounded four-lane recorder is attached before start.
The owner drains records without external callbacks on producer paths.
Fault and log records are exported over native UART; there is no claim of
persistent diagnostic storage or a production DTC/UDS protocol.

The front/rear board switch is a local maintenance input. Pressing it
pauses the runtime output service using the checked lifecycle API, which
deasserts native GPIO and PWM. Loss of valid CAN samples for 1000 ms
also requests the same hold after the first valid frame. A fresh valid
zero-demand observation, with maintenance released, is required before
resuming the service. A held output is reported as zero. Repeated or
malformed frames cannot refresh the loss timer. This is a benign reference
interlock, not a qualified safe-state or authenticated restart procedure.

The native Robot scenario observes actual GPIO hold, a diagnostic record,
no reactivation on maintenance release while demand remains asserted,
fresh zero-demand rearm and repeated operation. Host regressions cover
timeout, wraparound and stale/held rearm policy. Native timeout injection,
ECU reset epoch reconciliation, durable DTC history, signed update and
rollback, independent recovery authority remain open. No real vehicle use.
