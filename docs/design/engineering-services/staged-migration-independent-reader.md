# Issue #896 — independent DBC interpretation

The existing staged native migration campaign already builds and executes the generated C receiver with the original synthetic CAN/LIN fixtures. This increment checks the actual retained CAN observations from all three stages with a separate DBC implementation, cantools 40.7.1 (MIT, upstream tag 40.7.1; inspected pyproject.toml Git blob ed4e0803212fdce73d3dfb0cc27b3248f6decce3). The direct test dependency is pinned and its resolved transitive dependencies and download identities retained in the installation report. No new runtime dependency or bus access.

Compare the exact original DBC identity, frame allocation, scaling, units, logical schedule, missing update and two predeclared readings against both the actual native report and the independent decoder. Two clean runs must produce identical reports. Command: PYTHONPATH=src python -B tests/simulation/staged_migration_peer_candidate.py after installing the optional test dependency.

This is independent offline CAN interpretation, not an independently driven restbus. Existing LDF and compiled replacement behavior are retained. External LIN peer, vcan transport, native target, ARXML, H1 and physical qualification remain NOT RUN or OPEN. No result or acceptance is claimed until execution evidence exists.
