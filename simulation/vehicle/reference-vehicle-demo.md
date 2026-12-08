# Whole-vehicle functional reference demonstration

Candidate WP04/WP05 integration fixture, not an approved production topology.
Twenty-one logical ECU roles occupy four CAN FD-labelled domains and one
Ethernet-labelled backbone. Thirty-nine declared routes bind 42 graph
connections. The existing graph master executes 24 logical 100 ms steps.
The scripted scenario covers acceleration, an obstacle indication, sensor
unavailability, lighting, braking to rest, gateway health indication and
recovery, charging and read-only cluster/telematics/observer output.

The models are intentionally simple scalar fixtures, not production control.
The network names represent topology labels: no wire exchange or gateway
conversion is simulated. Gateway health is an observed flag, not actual link
fault injection. The identity bytes are synthetic model labels, not executable
firmware. All provider, processor and OS declarations are abstract functional
models. No native timing, electrical fidelity, safety behavior, physical
correlation, independent acceptance or product qualification is claimed.

Run from the root of a full checkout:

```sh
PYTHONPATH=src:. python -m unittest tests.simulation.test_reference_vehicle_demo -v
PYTHONPATH=src:. python -m engineering.simulation.reference_vehicle_demo
```

The JSON evidence envelope contains the logical frames and exact configuration,
route and campaign digests. Native and acceptance states remain NOT RUN (C0).
Substitute admitted actual firmware/providers and scenario-specific oracles
before claiming native vehicle execution or any controlled requirement closure.
