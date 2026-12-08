# Live host-fixture Reference Studio

This fixed, loopback-only read-only Studio observes completed graph frames from
actual compiled host C role processes. The execution worker starts once when
the program launches. The browser only reads a snapshot and cannot start,
stop or modify the simulation. Intermediate frames remain provisional until the
complete host run is matched to the Python reference and its evidence digest
is verified. Failures retain provisional frames with no final evidence claim.
The dashboard includes a frame selector, observer signal visualization, all 21
ECU input/output views, network allocation and 39 declared routes.

From the repository root with a provisioned C compiler:

```sh
PYTHONPATH=src:. python -m engineering.simulation.reference_studio
```

Open the printed loopback address in a browser. Stop the local process with
Ctrl+C. No external dependencies or network service are required. The view is
not a native target digital twin, actual bus analyzer, production HMI or safety
validation. Target and wire execution, physical correlation and acceptance
remain unverified. C0. Run the tests with:

```sh
PYTHONPATH=src:. python -m unittest tests.simulation.test_reference_studio -v
```
