# Candidate native core â€” development increment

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

The installed [ZarcNative package scope](PACKAGE-SCOPE.md) identifies the
portable C interfaces and separates package verification from host fixtures.

Configure and run the host fixture suite with the same CMake entry point
used by smoke CI:

    cmake -S src/runtime/core/tests -B build/native-host -DCMAKE_BUILD_TYPE=Release
    cmake --build build/native-host --parallel 2
    ctest --test-dir build/native-host --output-on-failure --no-tests=error --timeout 120

Product acceptance NOT RUN; C0 unchanged.
