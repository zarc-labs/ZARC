# Native CANopen CC observation fixture

Trace: ZARC-CON-027.

Follow-up to the passive heartbeat monitor. Two real Linux SocketCAN sockets on the preallocated dedicated vcan-zarc exchange fixed synthetic boot-up and heartbeat frames and one two-byte transmit PDO from node 1. The selected mapping uses a little-endian unsigned observation and admits it only in the operational state. Heartbeat expiration uses explicit logical time; restart invalidates the earlier generation. Dedicated CI treats absent virtual-bus prerequisites as failure.

No physical bus, arbitrary frame sender, NMT commands, SDO access, device profile, external stack or conformance claim. Logical ticks do not constitute measured hardware time. Acceptance NOT RUN.
