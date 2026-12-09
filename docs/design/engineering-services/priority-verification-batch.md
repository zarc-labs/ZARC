# Priority verification batch — candidate scope

This batch complements the canonical full verification; it is not an alternate
requirements or acceptance authority. The frozen SRS, architecture, canonical
assessment register and existing candidate links are unchanged.

| Workstream | Selected evidence | Residual limitation |
| --- | --- | --- |
| Typed observations | Native C peer JSON/CBOR/Protobuf, gap/restart regression | Production schema, clocks, target execution |
| Communication contracts | Host transport declarations and link lifecycle | Selected production binding and resource budgets |
| UART | Private PTY and native C++ request peer | Physical UART |
| CAN | Linux vcan classic/FD, observation parsing and C/C++ CAN FD binding | Physical bus and timing |
| Ethernet | Link recovery model and synthetic Linux interface attributes | Actual automotive PHY and external peer |
| Diagnostics | Read-only UDS, private loopback DoIP and kernel ISO-TP, workflow tests | Approved catalog, independent tester, physical conformance |
| Native requests | CMake native app/request-link tests and host UART peer | Selected target/runtime policy |
| Service interfaces | Independent local IPC process and native identity admission | DDS/Zenoh/QUIC/ROS deployment and independent integration |
| Incident reproduction | Authorized synthetic scalar replay and digest-pinned regression link tests | Authoritative recorder, lawful disclosure, exact controlled model and independent replay |

Candidate trace: ZARC-CON-003/008/009/012/014/015/018/023, ZARC-PL-011,
ZARC-ADOPT-017, ZARC-SVC-015, ZARC-ENG-015/016 and independently scoped
ZARC-ENG-016.1. No requirement or clause is promoted by this document.

The new replay callable rebuilds the digest-pinned disclosure package, rejects
missing stimuli and out-of-scope scalar types, sends only approved bounded
integer/invalid samples through the existing typed observation receiver and
returns a digest of logical-time outcomes. It does not authenticate the
recorder or model or claim a supplied verdict. No external devices are accessed.

The dedicated workflow checks out the exact PR head, provisions the existing
pinned Protobuf dependency and private vcan interface, runs the selected
groups and native CTest suite, and retains per-test outcomes, logs, commit,
manifest blob and tool versions. A missing or skipped selected test prevents
a successful host batch verdict. Physical and independent verification,
the full canonical CI and integration remain separate gates.

Historical local host command (retired from the active tree; see [historical script](https://github.com/zarc-labs/ZARC/blob/69bcacce7b4f9faa0a9d655793781e1e10d76ee9/tools/run_priority_verification.py); requires the selected prerequisites, including private
vcan/ISO-TP for kernel cases):

    PYTHONPATH=src:. python -m tools.run_priority_verification --output build/priority-evidence/host-results.json

The workflow report and CTest XML are actual execution artifacts only if the
workflow executes; this document does not assert that execution has occurred.
