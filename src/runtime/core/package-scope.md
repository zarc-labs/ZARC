# Installed native package scope

<!-- SPDX-License-Identifier: Apache-2.0 -->

ZarcNative provides a selected portable C11 API and the C++ execution layer the
host runtime is built on. Its CMake package exports the static library as
`Zarc::native` and the execution binding as `Zarc::execution` (C++17, carrying
`Threads::Threads`). The package resolves `Threads::Threads` through
`find_dependency` only when the consuming project has not already provided the
target (MD-D1-F3). Compatibility is declared `ExactVersion`: this API is mostly
static-inline C and header-only C++17, so installed-header/compiled-library
agreement cannot be evidenced across a minor bump, and every header-surface
change must therefore raise `PROJECT_VERSION` (currently 3.0.0). The library source lists, the `native_headers` list and the
`native_execution_headers` list in [CMakeLists.txt](CMakeLists.txt) define the
installed inventory. With `ZARC_NATIVE_OPENSSL_TRUST=ON`, the package also
installs `native_trust.h` and exports the OpenSSL-backed `Zarc::trust` target.
The scope statement is installed alongside the licence texts (`LICENSE`, the preserved
`LICENSE-MIT` grant and `NOTICE`) under the package data directory.

The package delivers `execution.hpp`, `execution_wire.hpp`, `link_session.hpp`
and `request_link.hpp` as header-only C++17. These four names are the entire
delivered C++ surface and are pinned by `CXX_SURFACE` in
[sdk/verify_install_surface.py](sdk/verify_install_surface.py). "Host-native
candidate" in the `execution.hpp` header comment scopes what the layer
*guarantees* - a non-sandboxed, in-process, std::mutex-guarded API for host
executables, not an MCU or safety-qualified provider - and not whether it ships:
it is delivered public API by design (MD-D1-F12). `execution_c.h` is the stable C
binding compiled into `Zarc::execution`, and the portable static-inline
`native_profile.h`, `rt_campaign.h` and `rt_memory_map.h`. Every one of these is
compiled by the host test project, so omitting them left a tested layer absent
from the delivered SDK.

The package still excludes Zephyr headers, `diagnostic_file.h` and the static
record-buffer fixture. `diagnostic_file.h` needs the BSD/glibc `flock()`
extension from `sys/file.h` (under `_GNU_SOURCE`/`_DEFAULT_SOURCE`, together
with `fcntl.h` and `unistd.h`) for the P01-HPC host fixture and cannot compile
under strict POSIX.1-2008 or in the portable scope; `native_diagnostic_gate.h`,
`diagnostic_journal.h` and `diagnostic_session.h` are the delivered diagnostic
surface. The installed `native_records.h` exposes the runtime record register;
`record_buffer.h` is used by the source-tree host tests.

[sdk/verify_install_surface.py](sdk/verify_install_surface.py) recomputes which
headers the compiled host translation units reach against these install rules,
holds each exclusion to a recorded reason, gives every header under
`include/zarc` exactly one explicit disposition (delivered, excluded, or
target-only Zephyr) so a new header cannot join the tree without a decision,
pins the delivered C++ surface, and also re-checks the relocated prefix.
[sdk/consumer](sdk/consumer) then compiles every installed header and links the
execution layer against the prefix, never the source tree.

With `BUILD_TESTING=ON`, the package build registers diagnostic read-only and
redundant replica observation fixtures. It also registers redundant loopback
on Linux and the trust-provider fixture when OpenSSL support is selected.
The native application and C++ consumer fixtures run from
[tests/CMakeLists.txt](tests/CMakeLists.txt), separately from package CTest.
The native-review and verify-native-core workflows test out-of-tree C and C++
consumers against the installed package.

Lifecycle reports describe the submitted policy and observed callback timing
for one checked operation. Composition allocation values are caller-declared
estimates. Host fixtures give implementation evidence on their own host.
Physical timing, target placement and resource qualification, storage-media
persistence, and product acceptance require their own evidence.
