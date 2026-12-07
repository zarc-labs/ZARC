# ZARC-CON-030: selected cyclic signal timing gate

The selected host development reference admits at most one transmit attempt per
nominal period and observes the receive deadline on one declared local clock
and boot epoch. Admission uses conservative timestamp uncertainty, inclusive
configured windows within half-open slots, and bounded time arithmetic.
Late slots are consumed without retry; skipped slots are explicitly counted
when the next slot is observed. Invalid and unavailable observations carry no
value. Duplicate observations invalidate the current value; reordered samples
cannot replace it. A selected valid sample expires at the next period boundary.
No synchronized remote clock or output authority is implied.

This is a candidate for one signed integer signal and a single owner. It does
not schedule an operating system task, transmit a physical frame or establish
actual driver deadline compliance. The product must separately admit signal
profiles, bind native transport and clock/epoch ownership, account for terminal
loss when no later slot occurs, and measure timing and uncertainty with an
independent peer on the selected network.

Development verification:
`PYTHONPATH=src:. python -m unittest -v tests.simulation.test_cyclic_signal`.

Requirement acceptance: NOT RUN.
