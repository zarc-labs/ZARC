# Candidate native CAN FD contract binding

CMP-009/010/018, INT-003/025/014 precursor. Two native H743ZI nodes exchange
the portable core's 20-byte versioned request and 8-byte response using a
local isolated virtual bus. Eight cases exercise admission, identical retry,
conflicting identity, unsupported major, expiration, unauthorized principal,
wrong DLC and a fresh valid request. The receiver records a bounded local
diagnostic FIFO; the client checks typed responses and actual roundtrip
virtual uptime. The response is **admission**, not physical completion.
The receiver now runs the existing synchronous request through a bound
policy and real local handler; the identical retry returns retained handler
status without reexecution. Exactly two handler calls and final local value
25 are asserted. The fixed principal is a declared fixture input, not a
cryptographic identity. The wire response remains admission-only.
No raw-device operation, real diagnostic session, external network or
physical vehicle is supported. CAN IDs and wire layout are non-normative.
CI retains raw UART, both ELFs and linker maps, static sections and actual
main-stack observation if available. No production transport, timing,
security or diagnostic compliance claim; acceptance NOT RUN.

The selected receiver uses the bounded RequestLink over the shared LinkSession.
The on-wire response remains admission-only; the declared peer is not authenticated.
Host tests exercise retained outcomes, timeout, reconnect and snapshot conflicts.
