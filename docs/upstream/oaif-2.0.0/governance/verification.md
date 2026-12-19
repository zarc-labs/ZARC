# Verification boundary

The candidate reference checker was exercised locally on Python 3.12 with the versions specified in requirements.txt, including JSON Schema checks, every authored example, matching YAML/JSON digests, exact bounds, invalid sources, unresolved and cyclic types, profile conflicts, trust/effect rules, state and adaptation, buffer and frame constraints, binding record validation, comparison and CLI, exact semantic review-value representations and bounds across primitive, structured and tensor types. The previous expansion executed 34 test methods successfully, including external type identity and refusal of unassessed review values, unsupported required extensions, explicit member availability, mandatory state transition preservation and exact pinned composition graphs. The corresponding tests are kept in tests/test_contract.py, tests/test_value.py and tests/test_future_interoperability.py. This campaign is a self-review of a reference authoring checker, not independent review or validation of a runtime or external standard binding.

The GitHub workflow has the consolidated verification job and a read-only token; repository protection, DCO, external license clearance, independent approval and exact release approval remain separate. Dependency versions and action commits are fixed for the candidate, but package hashes and independent supply-chain qualification are not provided. CI must report actual runs and failures. Hardware, external mappings, provider behavior, safety certification, production readiness and consumer adoption are not assessed by the checker.

## Binding reference exercise campaign (expanded)

The candidate global catalog contains 103 representative technology targets:
48 executable reference slices (15 wire, 8 restricted model, 25 native API/ABI)
and 55 planned/not-tested targets. It is not complete worldwide qualification.
The latest recorded expanded campaign ran **83 test methods with all passing**
(in the Linux container reproducing the `ubuntu-24.04` runner image: Python 3.12.3
and Node.js 22.23.5, pinned additional SDK inputs as described below; 212.821 seconds
of measured test time, 217.047 seconds wall).
GitHub Actions [run 50423821539](https://github.com/zarc-labs/OAIF/actions/runs/50423821539) on exact input revision `8fa0ffbf70929516c92861266d5f5f60a8729dfd` independently recorded a successful hosted CI run of **83 tests in 60.053 seconds**. The later dependency-update input revision `0ba23e3cd3ebc0c19d977a0f68136360b3fefd78` passed [run 50424937942](https://github.com/zarc-labs/OAIF/actions/runs/50424937942), **83 tests in 52.292 seconds**. These runs precede the freeze changes; CI must rerun on the freeze revision.

The previous 81-method campaign predates the two diagnostic-stack native slices and is
superseded by this record, as the 77-method and 70-method campaigns (the latter on
Python 3.12.16 and Node.js 24.24.0 in 58.250 seconds) were by earlier ones.

- 750 bidirectional Python/Node data exchanges, 845 ordered same-member
  cross-binding value projections, known byte vectors, malformed inputs,
  pin/range/context refusal.
- Seven actual synthetic loopback exchanges: HTTP GET, CloudEvents HTTP POST,
  Modbus TCP fixed read, TCP fragmented frame, UDP datagram, WebSocket native
  peer, fixed CoAP GET.
- Eight exact restricted model projections with original target documents and
  checked-in exact plans: VSS, IFEX, DBC, WoT, AsyncAPI, OMG IDL, YANG and WIT.
  No native model compiler qualification.
- Six actual native API reference exercises: compiled C fixture; HDF5 native
  write/reopen/read; NumPy DLPack CPU borrowed view; Open MPI 5.0.7 local
  two-rank typed exchange; MCP 1.29.0 SDK memory transport resource reads;
  ONNX Runtime 1.21 CPU C API running a fixed uint32 Identity graph.
  The public v1.21.0 header was retrieved from the authoritative repository and
  SHA-256 verified before compilation. It is not shipped with OAIF.
- Six additional native API/ABI profiles: Linux CAN FD, CAN XL and Ethernet offline native structures; FlatBuffers 25.2.10 official Python SDK with independent table layout check; Arrow 18.1.0 C Data Interface compiled fixture and Python consumer with ownership release; FMI 3.0.2 compiled header ABI Co-Simulation lifecycle and invalid-state/reference refusal. These are four new test methods, each exercising boundary values; the FMI example is not a complete FMU or XSD-validated document and no external simulator was run. Arrow/FMI headers and FlatBuffers SDK source were retrieved from their authoritative pinned upstream versions and verified by Git blob identity; the C headers are also SHA-256 verified. Local FlatBuffers SDK was sourced in an isolated test path rather than installed from a wheel. External artifact sources are not added to the repository.
- Seven further native profiles now run through each technology's own pinned SDK rather than an OAIF-authored codec: Apache Parquet (pyarrow 26.0.1) one-row uint32 column written, reopened and read with logical-type, row-count and null refusal; ASAM MDF 4.10 (asammdf 8.8.35 with NumPy) one-sample uint32 channel appended, saved, reopened and read; GraphQL (graphql-core 3.3.2) execution of a document against a schema carrying an OAIF canonical-decimal uint32 scalar, refusing an out-of-domain variable — the core `Int` scalar is signed 32-bit and cannot carry the OAIF domain, which is why the profile needs a custom scalar; gRPC (grpcio and grpcio-tools 1.86.1) unary request/response through a service compiled at exercise time over an insecure loopback channel; Eclipse Zenoh (1.10.2) a single published key-expression sample taken by a declared subscriber with multicast scouting disabled; OMG DDS (CycloneDDS 11.1.1) one typed writer/reader sample on domain 0; OPC UA (asyncua 2.2.0) an in-process server and client over `opc.tcp` loopback writing and reading one namespaced variable in both directions. These are seven new test methods in tests/test_native_stack_bindings.py with no skips: the four loopback middleware slices exchange the boundary values 0 and 4294967295, the three file/scalar slices additionally exchange 1 and 305419896 and refuse out-of-domain input. None of them exercises a broker cluster, router, discovery across hosts, TLS or a security policy, QoS variation, subscriptions, schema registries, evolution, real vehicle buses or supplier implementations, and every endpoint is bound to `127.0.0.1` on an ephemeral port.
- Four further native profiles now run through a second batch of pinned SDKs rather than an OAIF-authored codec: Cap'n Proto (pycapnp 2.3.0) compiling the review schema with the library's own bundled compiler and writing one uint32 field in both canonical and packed framing, read back through each path, with the library's own refusal of a value beyond uint32; QUIC (aioquic 1.9.3) one DATAGRAM frame each way over a real IPv4 loopback connection with ALPN `oaif-review`, the client validating the peer against a single-use self-signed review certificate issued for `127.0.0.1` at exercise time, plus the stack's own refusal of an over-capacity datagram; OCPP 2.0.1-J (ocpp 2.2.0) a `DataTransfer` call and result over a local WebSocket validated by the OCPP 2.0.1 JSON schemas shipped by that library, which refuses a call missing `vendorId`; CANopen (canopen 2.4.1 over a python-can 4.6.1 virtual bus) one unsigned32 object uploaded and downloaded between a master and a slave holding independent object dictionaries. These are four new test methods in tests/test_native_stack_bindings.py with no skips: the Cap'n Proto slice exchanges all four boundary values and refuses out-of-domain input, the three exchange slices use 0 and 4294967295. None of them exercises Cap'n Proto capabilities, services or schema evolution; QUIC streams, HTTP/3, connection migration or public certificate-chain trust; the OCPP charge-point state machine, transactions or transport security profiles; or CANopen PDO, EMCY, NMT heartbeats, electronic data store or physical bus timing. The review certificate and private key are generated for the exercise and discarded with it.
- Two further native profiles now run through the pinned automotive-diagnostic stacks rather than an OAIF-authored codec: ISO 14229 UDS (udsoncan 1.26.1) reads and writes one data identifier as a four-byte big-endian record over the pinned can-isotp 2.0.7 transport layer on a python-can 4.6.1 virtual bus, and the same UDS services then travel inside ISO 13400 DoIP (doipclient 1.3.0) messages over loopback TCP after routing activation and the diagnostic-message positive acknowledgement. The pinned library builds and parses the request and response framing on both sides of every exchange, refuses an unimplemented service with negative response code 0x11 and refuses a data identifier beyond 16 bits. These are two new test methods in tests/test_native_stack_bindings.py with no skips, each exchanging the boundary values 0 and 4294967295. The vehicle-side responder is authored for this review and implements only those two services on one identifier, so no session transition, security access, routine control, data transfer, timing-parameter access, vehicle announcement, TLS secure onboarding, multi-ECU addressing, real ECU or authorized diagnostic test bench is exercised.
- Three evidence-intake tests generate and assess blocked templates for all 103 targets, verify actual local synthetic files by hash and size, refuse stale catalog and tampered files, and preserve the independent approval gate even for a fully populated report.
- Two portable review-payload tests verify structured values, small tensors and precision-sensitive numeric values via Python/Node JSON parsing, exact contract pin, canonical bytes and malformed input refusal. These do not imply native transport, device or application-level conformance.
- The previous local supplemental MessagePack 1.2.4 library check passed 50
  bidirectional sample exchanges using the same uint32 scope; this optional
  oracle is not a mandatory CI dependency and was not counted in any campaign.
- All entries' status, evidence category and executable registry match. The
  remaining target-specific actions are available with binding-catalog --remaining.

The separate-language peers are maintained in this same project. Native API
exercises use actual available libraries within narrow scopes; neither is an
independent organizational review or complete native protocol/vendor/hardware
qualification. Real vehicle buses and accelerators were not tested. No catalog
entry is fully qualified. The strict completion command exits 2 and reports
BLOCKED, without claiming release readiness. Hosted CI on the input revision successfully provisioned the configured native prerequisites and executed the suite. This does not satisfy target qualification. Full native protocol, device, timing, behavior, safety/security,
rights and independent approvals remain NOT RUN.

### Observed local blockers for the remaining campaign

- No CAN interface was returned by the local CAN link query; no actual vehicle,
  DBC vendor tool, automotive bus or OEM SDK was available.
- Tool discovery did not find rustc, cargo, protoc, flatc, capnp, mosquitto,
  vulkaninfo, nvcc, hipcc or clinfo. Python discovery did not find cantools,
  python-can, paho-mqtt, Cyclone DDS, ROS 2 rclpy, asyncua, a CoAP SDK, PyArrow,
  Avro, or asammdf before provisioning the official FlatBuffers SDK for the expanded campaign. The earlier discovery did not find FlatBuffers either. This is only an environment inventory, not a
  conclusion that those technologies are unavailable worldwide.
- The installed OpenCL loader returned CL_PLATFORM_NOT_FOUND_KHR (-1001) and
  zero platforms; no actual accelerator qualification can be inferred.
- Open MPI emitted a local hwloc topology warning; the tested two-rank messages
  nevertheless completed. MCP emitted a Pydantic settings annotation warning;
  resource list/read and tool-list tests completed. These do not establish
  performance, safety, security or distributed-cluster guarantees.
- Rights-cleared target artifacts, authorized native test endpoints and
  physical hardware, where applicable, must be supplied or obtained before
  completing those campaigns. Proprietary and regional OEM requirements
  cannot be fabricated from the catalog.

The [binding program](../bindings/README.md) states the specific scope,
tooling and acceptance requirements for future admission.
