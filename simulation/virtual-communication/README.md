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
