# Functional LIN cluster policy reference

WP-07 (#408), candidate development mapping to ZARC-ADOPT-012 and ZARC-INT-001.
This in-process reference composes the existing LIN frame and slot model with
a configured controller, publisher and subscriber set. Exactly one publisher
is allowed per frame ID. The model rejects unknown nodes, duplicate pending
responses and invalid slot requests. Successful slots identify recipients;
late or missing responses produce no delivery. Pending response bytes are
consumed once, including on timeout; sleep invalidates all pending responses.
A configured node can request abstract wake. The controller schedules slots.
Time advances only by the logical slot durations.

Run from repository root:

```sh
PYTHONPATH=src:. python -m unittest tests.simulation.test_lin_cluster -v
```

This is a deliberately bounded cluster policy, not normative LIN behavior in
all networks. It has no physical wake waveform, go-to-sleep diagnostic command,
network inactivity timer, actual node callback delivery, native UART driver,
LDF loader, SIL Kit connection or independent protocol peer. Node names are
simulation configuration labels, not authenticated identities. It is not a
real-time or electrical model. All such capabilities remain open, as do
independent conformance, product acceptance and physical qualification.
The frozen requirements remain unchanged.

Selected functional model capacity: 64 nodes, 62 frame bindings, 63
subscribers per binding, 64 characters per node label. Iterable admission
reads at most the limit plus one before refusal; no silent truncation.
These are fixture resource limits, not normative LIN network limits.
