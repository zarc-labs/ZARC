# Candidate native core — development increment

This is a portable, fixed-capacity C library with no Zephyr or vendor headers in
the generic module. The Zephyr reference fixture uses the exact candidate
H743ZI target. The same tests execute on the host and in Renode; neither is
physical acceptance. Single-owner execution is required; external locking,
real hardware admission, native transport adapter and authenticated principal
binding remain integration obligations.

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

The installed [ZarcNative package scope](package-scope.md) identifies the
portable C interfaces and separates package verification from host fixtures.

Configure and run the host fixture suite through the same CMake entry point smoke CI
configures (`src/runtime/core/tests`), without a build-type flag:

    cmake -S src/runtime/core/tests -B build/native-host
    cmake --build build/native-host --parallel 2
    ctest --test-dir build/native-host --output-on-failure --no-tests=error --timeout 120

A multi-config generator (Visual Studio, Xcode) still needs the configuration named on the two
commands that consume it, or `ctest` answers `Test not available without configuration`, runs none
of the host tests and exits non-zero even after a successful build:

    cmake --build build/native-host --config Release --parallel 2
    ctest --test-dir build/native-host -C Release --output-on-failure --no-tests=error --timeout 120

That is a generator requirement, not a build type: because the project reads neither
`CMAKE_BUILD_TYPE` nor `CMAKE_CONFIGURATION_TYPES` (measured below), `Release` above selects the
directory the generator writes its default-configuration output into, not an optimisation level the
suite was compiled with -- which is why the assertion posture stays the same in every configuration,
as the `-UNDEBUG` note below records. A single-config generator such as Unix Makefiles or Ninja -- the
one `smoke-test.yml` gets on its Linux runner -- needs neither flag.

No `-DCMAKE_BUILD_TYPE` is passed because the fixture project reads none. Neither
`CMAKE_BUILD_TYPE` nor `CMAKE_CONFIGURATION_TYPES` appears in any file under
`src/runtime/core/tests`, and configuring with the flag set makes CMake answer
`Manually-specified variables were not used by the project: CMAKE_BUILD_TYPE` — measured on
this host with CMake 4.4.4 on the default Visual Studio multi-config generator (MSVC
19.51.36260.0), the generator class on which an explicit build type is ignored outright.
The configuration the admitted evidence runs in is therefore the invoking generator's own
default, and CI does not pick one: `native-review.yml:42,66,76,84` configures this suite
with `-DCMAKE_BUILD_TYPE=Debug` while `smoke-test.yml:73` uses
`-DCMAKE_BUILD_TYPE=Release`.

What the evidence does prove is the assertion posture, and it is the same in every
configuration: each test target adds `-UNDEBUG` on the GNU/Clang branch CI actually executes
(`tests/CMakeLists.txt:14`; the never-executed MSVC branch mirrors it at `:23`), which cancels
the `-DNDEBUG` a Release configuration would otherwise contribute, so the
`host_benchmark_execution` report line reads `assertions=enabled`. Do not read this suite as
having verified release-optimised, assertion-disabled behaviour; that claim would need a
project that honours a build type, plus a job that selects one.

Product acceptance NOT RUN; C0 unchanged.
