# Candidate virtual ECU topology

IDC-07 / WP04. This reference declares the existing four-role vehicle fixture
and its one isolated CAN FD network. The validator compares the explicit
role capabilities against coverage-matrix.json, rejects unsupported target,
protocol, inventory and allocation changes, and does not mutate either input.

The coverage matrix is the trusted repository input, not a supplier declaration.
A configuration check is not execution evidence. Arbitrary ECU models, multiple
networks, provider control, firmware build integration, and profile admission
remain open. Acceptance NOT RUN; C0.

Run from repository root with PYTHONPATH=src:.:
```sh
python -m unittest tests.simulation.test_topology -v
```
