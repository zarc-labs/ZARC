# Installed native package scope

<!-- SPDX-License-Identifier: MIT -->

This file states what `ZarcNative` installs and what it deliberately does not
install. It exists because the package is a *selected portable C API*, not a
complete distribution of `src/runtime/core`.

## Installed

- Static library `zarc_native` (`Zarc::native`) built from `src/core.c`,
  `src/cbor_schema.c`, `src/native_app.c`, `src/native_e2e.c`,
  `src/native_observation.c`, `src/native_queue.c`, `src/native_request.c`,
  `src/redundant_observation.c` and `src/replica_observation.c`.
- The C headers listed in `native_headers` in `CMakeLists.txt`, plus
  `native_trust.h` only when `ZARC_NATIVE_OPENSSL_TRUST=ON`.
- The CMake package configuration, the version file and this scope statement.

## Not installed, by decision

| Interface | Why it is outside this package |
| --- | --- |
| `include/zarc/execution.hpp` | C++ execution implementation; separate language and distribution. |
| `include/zarc/link_session.hpp`, `include/zarc/request_link.hpp`, `include/zarc/execution_wire.hpp` | C++ link-session and request-link interfaces; built by the host test configuration only. |
| `include/zarc/execution_c.h` | C binding of the C++ execution implementation; follows that distribution. |
| `include/zarc/zephyr_*.h` | Zephyr target interfaces; outside the portable C package. |

A package CTest run therefore says nothing about the C++ execution, link
session or request link sources. Their evidence comes from the host test
configuration in `tests/CMakeLists.txt`.

## Registered package tests

`ctest` in a build of this directory registers:

- `core_regression` (`tests/test_core.c`)
- `assertion_fixture` (`tests/test_check.c`)
- `redundant_replica_observation` (`tests/test_redundant_replica.c`)
- `redundant_loopback_paths` (Linux only)
- `native_trust_selected_provider` (only with `ZARC_NATIVE_OPENSSL_TRUST=ON`)

Every test has an explicit timeout. A green package CTest run establishes
exactly that set, nothing more.

## Record interfaces

`native_records.h` and `record_buffer.h` both describe record classes. They share
the wire-visible class codes and the capacity bounds of `native_records.h`, so
both headers may be included in one translation unit. Their policies and lanes
are deliberately different interfaces and are named apart:
`zarc_record_policy`/`zarc_record_lane` belong to the runtime record register,
`zarc_record_buffer_policy`/`zarc_record_buffer_lane` to the static buffer. Both
are installed; the host regression that includes them together is the platform
record-buffer fixture in `tests/platform/test_record_buffer.py`.

## Evidence boundary

Building and running these tests establishes candidate implementation behaviour
on the host. It does not establish physical timing, hardware synchronization,
storage-media persistence, power-loss retention, target-provider correlation or
product acceptance. Those remain separate, recorded verification activities.
