# ZARC-SVC-013: selected independent host-process containment fixture

Each independently allocated benign service runs in a distinct spawned process with its own bounded byte pool and one pending operation. The serialized fixture owner observes actual monotonic completion times, refuses work beyond the allocated pool and pending slot, terminates and reaps a failed or timed-out worker, and enforces a finite restart allocation. Independent service generation and process identity are preserved across the affected service's failure and restart.

Run `PYTHONPATH=src:. python -m unittest discover -s tests/engineering_services -t . -p test_host_isolation.py -v`. The three tests exercise timeout, pool and pending-slot exhaustion, finite restart, independently completed operations within the selected host deadline, and invalid input.

The selected fixture has independent services only. This is measured synthetic host-process execution, not embedded scheduler isolation, OS-wide memory enforcement, product profile admission, dependent-function degradation integration or physical evidence. Those scopes remain open. Requirement acceptance NOT RUN.
