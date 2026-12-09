# Candidate native core — development increment

This is a portable, fixed-capacity C library with no Zephyr or vendor headers in
the generic module. The Zephyr reference fixture uses the exact candidate
H743ZI target. The same tests execute on the host and in Renode; neither is
physical acceptance. Single-owner execution is required; external locking,
real hardware admission, native transport adapter and authenticated principal
binding remain integration obligations.

## Installed interfaces

`PACKAGE-SCOPE.md` is the authoritative statement of what the `ZarcNative`
package installs and what it deliberately does not. The installed C runtime
covers: request codec and invocation (`core.h`, `native_request.h`,
`native_e2e.h`), composition and fault propagation (`native_app.h`,
`native_arbitration.h`, `native_selection.h`), observation codec
(`native_observation.h`, `native_signal_conversion.h`, `numeric.h`), redundancy
and replica observation (`redundant_observation.h`, `replica_observation.h`),
scheduling and periodic supervision (`scheduling.h`, `periodic_supervision.h`,
`event_count.h`), resource and DMA ownership (`resource_provider.h`,
`resource_feedback.h`, `dma_ownership.h`), work buffers (`work_buffer.h`),
trigger and power-loss response (`trigger_observation.h`,
`power_loss_response.h`), grouped signals (`grouped_signals.h`), campaign
capture and indicator sampling (`campaign_capture.h`,
`native_indicator_sampler.h`), diagnostics (`diagnostic_event.h`,
`diagnostic_history_codec.h`, `diagnostic_journal.h`, `diagnostic_readonly.h`,
`diagnostic_session.h`) and record encoding (`native_records.h`,
`record_buffer.h`). The C++
execution, link-session and request-link interfaces are maintained separately
and are not part of this package.

| Component | Candidate increment | Limits |
| --- | --- | --- |
| CMP-002 | Fixed 20-byte versioned request codec, exact size, range, role input, expiry, independent session, last retained identity | One method; single retained request per link; no actual physical completion or cryptographic identity |
| CMP-003 / CMP-006 | Bounded dependency graph, unique resource claims, logical readiness, rollback, quiescence and fault propagation | Logical state only; no actual hardware lifecycle callbacks or isolation |
| CMP-005 / CMP-012 | Fixed event queue, saturation count, high-water mark, elapsed/deadline counters | Fixture timestamps, not measured physical deadlines; no signing or complete provenance |
| CMP-015 / CMP-018 | Fault and dependent-service state, independent logical service stays ready | Not a safety mechanism qualification; no diagnostic wire protocol |

The codec is deliberately distinct from the lighting fixture's transport
payload. Do not silently substitute this candidate wire format for an approved
ICD. The caller must supply a verified identity and policy decision; the wire
principal cannot grant itself access. Nonwrapping session clock and one last
request retention are declared limitations. No AI or external client receives
raw device authority.

## Local host verification

These are the commands the tracked smoke workflow runs. They do not assume that
a build directory already exists.

    cmake -S src/runtime/core/tests -B build/smoke -DCMAKE_BUILD_TYPE=Release -DZARC_NATIVE_PROTOBUF_PEER=OFF
    cmake --build build/smoke --parallel 2
    ctest --test-dir build/smoke --output-on-failure --no-tests=error --timeout 120

This registers and runs `host_core_regression` (`tests/test_core.c`),
`host_assertion_fixture`, the C++ execution and link fixtures, the execution
benchmark, native observation/application and the request and CAN FD link tests.
Compiling `tests/test_core.c` alone with a raw `cc` command is not equivalent: it
omits the rest of the inventory.

The installable package is verified separately:

    cmake -S src/runtime/core -B build/package -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PWD/build/prefix"
    cmake --build build/package --parallel 2
    ctest --test-dir build/package --output-on-failure --no-tests=error --timeout 120
    cmake --install build/package
    cmake -S src/runtime/core/tests/package-consumer -B build/consumer -DCMAKE_PREFIX_PATH="$PWD/build/prefix"
    cmake --build build/consumer --parallel 2
    ./build/consumer/zarc_package_consumer

The smoke workflow requires each named native test to appear as a passing CTest
result, so a fixture that was never registered fails the run. Independent
Protobuf interoperability is optional and disabled by default. Host and target
execution are separate activities; this repository does not currently record
linker-section or native-stack observations in the smoke job. Product acceptance
NOT RUN; C0 unchanged.
