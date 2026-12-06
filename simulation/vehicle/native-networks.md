# Native network and simulator observation fixtures

WP37/38/39, IDC-15/16. Optional actual SDK execution; no synthetic fallback.

- SystemC/TLM: one initiator-to-target blocking read transaction, annotated
  10 ns delay and expected value. Requires a C++17-compatible SystemC SDK
  exported through pkg-config.
- ns-3: one native packet and scheduled event, with packet size and simulated
  timestamp oracle. Requires compatible core/network pkg-config SDK modules
  and C++20. This is not a vehicle network stack or latency correlation.
- OMNeT++: local fixed NED/C++/INI event fixture; requires configured native
  SDK, build environment, and Cmdenv.
- CARLA: explicit local loopback simulator snapshot, observed actor identity,
  position, velocity, time and availability. Does not advance or mutate the
  simulator, drive a vehicle or spawn actors. No implicit network connection
  in unit tests; requires a separately provisioned simulator and Python API.

Reports record actual tool output or observations, with acceptance and physical
correlation NOT RUN. Provision trusted tools under their applicable licenses.
Temporary folders are not an execution sandbox. Native SDK tests skip when
unavailable; no native success is inferred from source alone.

Run `PYTHONPATH=src:. python -m unittest tests.simulation.test_native_networks -v`.
Remaining: synchronized native peer orchestration, full scenario execution,
standard interoperability, independent evidence and real telemetry-to-3D
integration. No frozen baseline change.
