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

## Select the receive profile explicitly

The host reference above is sequence-based. Its receive deadline bounds
lateness from a nominal slot start. The native `zarc_cyclic_receive`
interarrival profile has no sequence, boot epoch, or uncertainty input.
Its deadline bounds time between observations, independently of transmit
spacing. Equal timestamps conflict. A late observation moves the admission
baseline only. Availability still measures age since the last accepted
observation. Polling and receipt count each crossed deadline once.

For a 10 ms source observed at 0, 10 and 20 ms, a 5 ms slot deadline
admits all three host observations. A 5 ms interarrival budget instead
expires the second and third native observations. Select a 10 ms native
interarrival budget for exact 10 ms spacing. Do not copy a slot deadline
to that field or claim equivalence of the two profiles. The native state
layout now includes a separate baseline. Recompile all clients together.

Development verification:
`PYTHONPATH=src:. python -m unittest -v tests.test_b05_cyclic_exchange`
and
`PYTHONPATH=src:. python -m unittest -v tests.simulation.test_cyclic_signal`.

Requirement acceptance: NOT RUN.
