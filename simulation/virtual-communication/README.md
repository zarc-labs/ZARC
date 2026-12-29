# Virtual communication demonstration

This Linux-first development fixture starts separate gateway and receiver
processes and compiles the actual ZARC portable core. A local sender uses
ZARC encoding; both receiving processes use ZARC decoding and admission.
The gateway forwards the exact frame over TCP loopback and returns the
receiver's acknowledgement. A fixed synthetic principal and logical clock
are used. The fixture does not establish a production security boundary.

From a clean ZARC checkout with Python 3, Git and a C compiler:

~~~sh
python3 simulation/virtual-communication/virtual_communication.py \
  --source "$PWD" --output /tmp/zarc-virtual-demo-new
~~~

The output directory must be new and outside the checkout. The report retains
the source revision, core and bridge hashes, request/reply bytes, host
round-trip observations, and explicit limitations. The compiled bridge and
compiler log are retained alongside it. Failed runs do not write a pass report.
The offline/restart case exercises transport recovery with the same request.
Timing includes host scheduling and is not an ECU deadline measurement.

Run the integration test from the repository root.

~~~sh
python3 -B -m unittest discover -s simulation/virtual-communication -p 'test_*.py'
~~~

## Optional container

Build the image from this directory using Podman or Docker. Pin the base
image digest and review package licenses before distributing an image.

~~~sh
podman build -t zarc-virtual-demo simulation/virtual-communication
podman run --rm --network none \
  -v "$PWD:/zarc:ro" -v "$EVIDENCE:/evidence:rw" \
  -e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory \
  -e GIT_CONFIG_VALUE_0=/zarc zarc-virtual-demo \
  --source /zarc --output /evidence/run-new
~~~

Use a writable existing evidence directory and a full Git checkout mounted
read-only. The container runs the same processes on private loopback. The
image is a development toolchain, not an ECU image.

## Scope

This is actual host-process TCP communication using the ZARC core. It does
not execute Zephyr firmware, a Linux guest, CAN, SOME/IP, a hypervisor or
physical hardware. Use the existing native project execution and P01
campaigns for those separately provisioned targets. Their evidence must be
reviewed independently. No production acceptance or standards conformance
is claimed.

## Selected E/E topology communication

Export the selected Studio portable topology with the exact ZARC commit.
The host campaign admits 2–16 nodes, requires 1–8 services per enabled
ECU and a connected network graph, then compiles a separate ZARC runtime
composition for each enabled ECU. It sends a bounded synthetic ZARC frame
between every ordered pair over the declared shortest network path.
Each hop decodes and admits the frame in a separate process. The report
retains the selected topology, per-ECU host library identities and exact
request/response bytes. Power links do not carry messages.

~~~sh
python3 simulation/virtual-communication/topology_communication.py \
  --source "$ZARC" --topology "$TOPOLOGY" --topology-sha256 "$TOPOLOGY_SHA256" \
  --output "$NEW_OUTPUT"
~~~

For target-image inspection, first run the existing
`engineering.simulation.distributed_topology_build` against the exact
same topology and commit with a provisioned Zephyr workspace and
`--renode`. Pass the retained build directory using `--target-build`.
The check requires matching source and topology identities, a ready
emulated result for every enabled ECU, matching artifact hashes and
defined ZARC lifecycle symbols in each ELF. It requires `readelf`.
Existing generated targets with unbound remote dependencies are refused.

The host campaign does not send frames between the emulated firmware
images. A target-image linkage match and separate host communication
cannot establish target-to-target communication. That remains NOT RUN
until a target transport binding and synchronized execution are implemented
and tested. The payload is a synthetic ZARC request value, not a validated
DBC or VSS signal.

## Zephyr target communication campaign

The host relay campaign above remains available. The target campaign separately
builds one ZARC-linked Zephyr ELF per selected ECU and runs the images together
in Renode. The virtual Ethernet switch carries UDP frames. The generated routing
tables enforce the selected logical paths in firmware. UART records show sends,
intermediate forwards and receives for every directed ECU pair. The runner
checks the records and hashes the ELF and UART files before publishing a scoped
report. Failed or incomplete runs do not produce a PASS report.

On Linux, provision the pinned Zephyr workspace, SDK and Renode using the
native verification workflow. Use a clean ZARC checkout and a topology pinned
to its full commit SHA. Paths must be simple absolute Linux paths. Supply a
new output directory outside the checkout.

```sh
export PYTHONPATH="$PWD/src:$PWD"
python3 -B simulation/virtual-communication/target_communication.py \
  --source "$PWD" --topology /absolute/path/topology.json \
  --topology-sha256 "$(sha256sum /absolute/path/topology.json | cut -d' ' -f1)" \
  --zephyr-workspace /absolute/path/zephyr-workspace \
  --output /absolute/path/new-target-evidence
```

This campaign uses synthetic bounded ZARC values and a shared virtual Ethernet
fabric. It demonstrates application-level forwarding and ZARC admission across
separate Zephyr firmware images. It does not establish physical bus behavior,
production authentication, AUTOSAR or QNX integration, automotive signal
semantics, real-time guarantees or hardware acceptance. Linux host and existing
P01 campaigns remain separate evidence scopes.

## Four-transport virtual ECU campaign

On Linux with the pinned Zephyr SDK, workspace and Renode provisioned as in
the native workflow, run

```sh
export PYTHONPATH="$PWD/src:$PWD"
python3 -B simulation/virtual-communication/bus_campaign.py \
  --source "$PWD" --workspace /absolute/path/zephyr-workspace \
  --output /absolute/path/new-bus-evidence
```

The two firmware images exchange ZARC frames over the Renode UART hub,
CAN FD hub and UDP on the virtual Ethernet switch. The selected SOME/IP
request/response profile runs over UDP on a separate port. Console UART
also carries evidence markers. The runner requires complete send/receive
evidence in both directions and correlated SOME/IP replies, hashes the images
and UART logs, and writes report.json only after the checks pass.

<!-- zarc-evidence-binding: verify-native-core-52522792804 -->
**Where that evidence is retained:** RETAINED EXTERNALLY - NOT REPRODUCIBLE IN-TREE. The
campaign this sentence describes was executed by the gate named in `simulation/evidence-claims.json`
as the binding above, whose `report.json` and per-ECU logs are hosted workflow artifacts rather than
files committed to this tree, so a reader cannot recompute their digests from a checkout. The register
entry is what ties the sentence to that run and its revision; the prose here asserts nothing about any
later run.

Open report.json in Studio using ECU communication in the shared header.
The view shows retained observations across workspaces. It does not connect
to physical buses. SOME/IP discovery, production authentication, timing
qualification and hardware acceptance remain outside this campaign.

## Interactive behavioural vehicle lab

The deterministic four-ECU fixture in `vehicle-lifecycle.mjs` is mirrored in
ZARC Studio as `lab/vehicle-lifecycle.mjs`. It models ignition, boot, driving,
parking, suspension, service wake, shutdown, interface-checked supplier swaps,
UART/CAN/Ethernet/SOME/IP routes and fault injection. Electrical voltage,
current, power and temperature are synthetic estimates. Each tick records
ordered frame, received-signal, lifecycle and electrical events in a bounded
buffer. The Studio controls and widgets consume this same model.

Run the scenarios with `node --test simulation/virtual-communication/vehicle-lifecycle.test.mjs`.
The behavioural lab does not execute ZARC firmware or emulate physical waveforms,
network arbitration, standards conformance or ECU vendor binaries. The separate
Zephyr/Renode campaign above exercises real compiled ZARC code on two virtual
ECUs and produces retained evidence. Its evidence is imported separately in Studio.
