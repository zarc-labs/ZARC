# Installed native package scope

<!-- SPDX-License-Identifier: MIT -->

ZarcNative provides a selected portable C11 API. Its CMake package exports
the static library as `Zarc::native`. The library's source list and the
`native_headers` list in [CMakeLists.txt](CMakeLists.txt) define the installed
inventory. With `ZARC_NATIVE_OPENSSL_TRUST=ON`, the package also installs
`native_trust.h` and exports the OpenSSL-backed `Zarc::trust` target.
The scope statement is installed alongside the license under the package data directory.

The package excludes Zephyr headers, the C++ execution and request-link
interfaces and their C execution binding, and the static record-buffer fixture.
The installed `native_records.h` exposes the runtime record register;
`record_buffer.h` is used by the source-tree host tests.

With `BUILD_TESTING=ON`, the package build registers diagnostic read-only and
redundant replica observation fixtures. It also registers redundant loopback
on Linux and the trust-provider fixture when OpenSSL support is selected.
The native application and C++ consumer fixtures run from
[tests/CMakeLists.txt](tests/CMakeLists.txt), separately from package CTest.
The native-review workflow tests an out-of-tree C consumer against the
installed package.

Lifecycle reports describe the submitted policy and observed callback timing
for one checked operation. Composition allocation values are caller-declared
estimates. Host fixtures give implementation evidence on their own host.
Physical timing, target placement and resource qualification, storage-media
persistence, and product acceptance require their own evidence.
