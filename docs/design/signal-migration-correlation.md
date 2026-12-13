# Signal migration and correlation candidates

ZARC-SUP-006: the read-only migration adapter accepts a narrowly declared
little-endian integer DBC record subset, preserves source identity, frame and
signal metadata, exact decimal scaling, direction, unit and separately allocated
initial/invalid values. Unsupported or ambiguous input yields explicit findings
and no candidate configuration. Rights declarations and external pins are
required; the implementation does not authenticate licensing. Full DBC/LDF/
ARXML semantics, native build generation, actual supplier approval and independent
validation remain open. No transmission or control path is provided.

ZARC-VER-005 / ZARC-ENG-011: the observation comparator requires separately
pinned plan and capture records, matched logical scenario/stimulus/oracle,
declared provider identities and calibration references for a physical record.
Every declared sample is compared or reported unavailable. Integer-scaled values
use conservative uncertainty intervals; exact values preserve their type.
Synthetic vectors test the calculator, not a physical bench. Actual instrument
acquisition, physical evidence authenticity, preapproved tolerances, independent
provider execution and review remain open.

Run the two unit modules via the existing Python test discovery. No requirements
or approval records are changed. Product acceptance remains NOT RUN.

## Fixed staged reference migration (#896)

The scoped in-process campaign reuses `signal_migration.migrate_dbc`, the
LIN 2.2 LDF importer, the passive CAN observation decoder and the existing
`LinCluster` reference. Its original MIT-licensed synthetic descriptions,
fixed peer, baseline receiver and logical configuration are in
`src/engineering/simulation/staged_migration_fixture.py`. DBC, LDF, rights
declaration, DBC allocation, peer/legacy source and configuration have
independent fixed SHA-256 pins in `staged_migration.py`. The output records
those pins, all exercised module digests, Python version, expected and actual
observations, stage identities and individual negative-case outcomes.

The one admitted workload is a standard classical-CAN little-endian 8-bit
receive-only scalar (factor 0.5, offset -1, invalid raw 255), and a LIN
unconditional 4-bit unsigned scalar with an explicit unit of count and a
5 ms logical slot. The unchanged benign peer produces the two input samples
and then withholds both updates. Separate legacy and imported-metadata
receivers execute baseline, replacement and fallback; fallback uses the
exact legacy source identity. The same pinned configuration and predeclared
oracle apply to all three stages. Both payloads and actually observed IDs
are retained; absent inputs do not become initial or previously valid values.
The campaign refuses changed descriptions, an unsupported DBC mapping and
an unsupported LDF extension before execution. An alternate, otherwise valid
description is not silently admitted merely because its digest is supplied.

Reproduce from a clean checkout:

```sh
export PYTHONPATH=src:.
python -B -m unittest -v tests.simulation.test_staged_migration tests.simulation.test_ldf tests.platform.test_signal_migration
mkdir -p build/staged-migration
python -B -m engineering.simulation.staged_migration > build/staged-migration/first.json
python -B -m engineering.simulation.staged_migration > build/staged-migration/second.json
cmp build/staged-migration/first.json build/staged-migration/second.json
```

The engineering-services gate retains reports and exact revision/toolchain
identity. A successful scoped run is deterministic logical interoperability
of these in-process reference fixtures only. The CAN inputs are generated
ABI bytes, not captured kernel traffic; no sockets, external bus, device,
native ECU binary, physical wire timing or control is used. Native/independent
restbus execution, authorized ARXML, H1 substitution, physical fidelity and
independent integrator acceptance remain open. No general DBC/LDF standards
conformance, rights authentication, or controlled acceptance is claimed.

### Compiled host replacement stage

The same fixed peer, schedule, baseline/fallback receiver and predeclared
oracle can now exercise the existing generated C99 DBC decoder instead of
the Python CAN decoder during replacement. The LIN path continues to use
the existing LDF functional reference. A fresh temporary host build is
required; missing compiler, build failure or native execution failure
refuses the campaign without reverting to the reference decoder. No
external bus or real ECU is accessed.

```sh
export PYTHONPATH=src:.
python -B -m unittest -v tests.simulation.test_staged_migration tests.simulation.test_staged_migration_native
python -B -m engineering.simulation.staged_migration_native
```

The host report retains the compiler digest/version/flags, generated header,
harness, receiver binary and source identities, all three stages and six
additional cases (invalid sentinel, wrong ID, wrong length, missing update,
zero raw and upper valid raw). The original reference report remains
available unchanged in scope; an injected receiver is explicitly identified.
The CI job compares two fresh native report runs on the same host and
retains them alongside the reference reports. This is host-compiled
replacement execution with a reference LIN cluster, not a native target,
independently provisioned virtual bus, physical protocol or integrator
qualification. Acceptance remains NOT RUN.
