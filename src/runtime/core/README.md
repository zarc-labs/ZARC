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

Configure and run the host fixture suite with the same CMake entry point
used by smoke CI. The `--config` and `-C` flags name the build configuration on
a multi-config generator (Visual Studio, Xcode), where `-DCMAKE_BUILD_TYPE` is
ignored; a single-config generator such as Unix Makefiles or Ninja — the one
`smoke-test.yml` gets on its Linux runner — accepts both flags and takes the
configuration from `-DCMAKE_BUILD_TYPE`:

    cmake -S src/runtime/core/tests -B build/native-host -DCMAKE_BUILD_TYPE=Release
    cmake --build build/native-host --config Release --parallel 2
    ctest --test-dir build/native-host -C Release --output-on-failure --no-tests=error --timeout 120

Without `-C Release` the third line reports `Test not available without
configuration`, runs none of the host tests and exits non-zero on a multi-config
generator, even after a successful build.

Product acceptance NOT RUN; C0 unchanged.
