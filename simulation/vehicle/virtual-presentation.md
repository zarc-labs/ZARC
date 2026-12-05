# Virtual vehicle presentation and virtual-only scope

Owner direction: implement and exercise everything feasible with virtual equipment; no physical setup, procurement, flashing or real-vehicle testing. Frozen development inputs: commit `7437e029927f78c6b556d156e9797f845dc2f580`. Owner decision: https://github.com/zarc-labs/ZARC/issues/318#issuecomment-7447266728.

## Reproduce the evidence

Use the existing integrated virtual vehicle demonstrator workflow. It runs two independent native captures per variant, validates the four ECU UART records and CAN FD fixture, and verifies the portable envelope. Download the vehicle-engineering-exchange artifact from the exact successful workflow revision. Obtain the expected manifest digest from a trusted source; the CI-generated digest alone is not independent recipient approval.

With the repository checked out, Python available and PYTHONPATH set to src and the repository root, render an offline presentation:

```sh
PYTHONPATH=src:. python -m engineering.simulation.vehicle_presentation \
  --bundle build/vehicle-exchange \
  --expected-digest "$(cat build/vehicle-exchange.sha256)" \
  --output build/vehicle-presentation.html
```

Open the HTML locally. It shows each actual supplied capture's logical sequence, four ECU observations, lamp command, gateway rejection, both runs, variant PWM comparison, image hash comparison and provenance. The source verifier must pass first; missing, altered or wrong-digest inputs fail closed. No network service, external dependencies or reverse commands are involved. Replay timing is illustrative and not device synchronization; virtual duty is not an energy or cost measurement. The artifact is derivative and does not replace the original envelope.

## Virtual execution roadmap

| Work | Virtual evidence source or next work | Limits |
| --- | --- | --- |
| ECU core and lifecycle | Existing native Zephyr/Renode and core tests | No physical timing or interference qualification |
| Peripherals | Existing GPIO, PWM, ADC, SPI, I2C, flash, CAN, CAN FD, Ethernet and watchdog tests | Model coverage, not electrical fidelity |
| Four-node virtual vehicle | Existing native baseline/revised runs and local multi-ECU SSE | Fixture only, no full vehicle dynamics |
| Reusable virtual lab | Coordinate with PR #403; avoid duplicate lab runners | Scope follows available Renode models |
| Provider synchronization | Existing QEMU and isolated SIL Kit/Renode clock checks; extend actual synchronized data exchange | Clock grants alone are not end-to-end equivalence |
| Engineering evidence | Existing H0 and verified SIL envelope; this offline presentation | Synthetic H0 and SIL remain distinct |
| Additional scenarios | Extend scenario contracts, firmware, native tests and traceability incrementally | No unsupported peripheral or production claim |
| Benchmarking | Instrument equivalent virtual workflows with measured effort, resources and tool costs | No assumed commercial savings or physical equivalence |

Every development result must identify source revision and configuration. Missing or unsupported virtual behavior stays open. Physical correlation, qualified safety/security evidence, independent approvals, lawful supplier handoff and product acceptance are not replaced by simulation. Do not remove or weaken the frozen requirements. Product acceptance remains NOT RUN and conformance C0.
