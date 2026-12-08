# P01 connected native prototype candidate (phases 2–4)

Scope: benign low-voltage reference, not product acceptance or physical authorization.
Four STM32H743 Nucleo-144 roles use the same physical-target application source
and runtime, with distinct build configuration. The existing single-node P01
application is retained. Front/body use CAN FD segment 1; rear/power use segment
2. Each edge switch sends bounded typed local events through the ZARC runtime
and native CAN driver. Each zone checks the peer contract and sequence, dispatches
through the native runtime, and drives its physical GPIO/PWM aliases. The two
zones exchange read-only observations over native Ethernet/UDP, processing peer
observations through a separate native runtime, and independently report telemetry to an ARM64 Linux
guest. The HPC runs the same native runtime library with two independently
composed observation services and acknowledges accepted telemetry; ACKs do not
provide actuator authority. This is a private P01 transport contract, not a
claim of protocol conformance or trusted security identity.

| Role | CAN segment | Ethernet |
| --- | --- | --- |
| body | frontbus | none |
| front | frontbus | 192.0.2.11 |
| power | rearbus | none |
| rear | rearbus | 192.0.2.12 |
| HPC | none | 192.0.2.10 |

From the pinned West workspace, run bash simulation/renode/build-p01-network.sh
using its absolute repository path. From the repository root run
renode-test --results-dir build/p01-network-results --include embedded simulation/renode/p01-network.robot.
This executes separate two-node and four-node tests, including independent
GPIO state checks and bidirectional zone telemetry over the virtual Ethernet switch. For the HPC, provision the pinned Buildroot checkout
(3815d578c5759fa824322ea3d95ad51b55ab888e), ARM64 cross compiler, QEMU,
and Linux TAP privileges on a disposable runner. Run
bash simulation/renode/build-p01-hpc.sh /path/to/buildroot and
bash simulation/renode/run-p01-hpc.sh. The latter creates a private bridge
with only two TAP endpoints, launches QEMU, and loads the already built ECU
ELFs into Renode; it checks both real guest UART and Renode results and
rechecks artifact hashes. No physical NIC is connected.

Status: implementation candidate, native execution NOT RUN at authoring.
No global synchronization or real-time guarantee, failover, credential
authentication, reset epoch negotiation, complete vehicle plant, physical
HPC board equivalence, or physical acceptance is claimed. The two-phase
CAN test and the four-node test do not establish the five-node result.
The full HPC test requires its own success and retained evidence. SRS
5.0.0 is unchanged; independent criterion-level trace review remains open.
