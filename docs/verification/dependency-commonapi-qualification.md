# CommonAPI dependency qualification

Status: NOT RUN; optional provider remains unqualified. Trace ZARC-HOST-006. Use the existing simulation/vehicle/native-commonapi.md candidate and its five pinned upstream source commits.

Before execution, obtain the approved generator binaries and their independent SHA-256 values, source checkout identities, compiler/Boost/JVM and runtime library versions, licences and dependency closure. Keep all execution in an isolated Linux test environment with no physical vehicle access.

Use the documented ZARC_REQUIRE_COMMONAPI=1 and ZARC_COMMONAPI_ISOLATED=1 settings and the exact SDK root, generator paths and digest inputs specified in the existing fixture instructions. Run the existing tests/simulation/test_native_commonapi.py suite; missing prerequisites and skipped required cases are failures for this campaign.

Retain source and binary identities, generated-code digests, build/link records, registration, availability, finite request/reply, boundary values and unregister evidence, plus exit status and exact ZARC commit. Verify independent review before declaring the selected combination qualified. This local IPC fixture does not establish wire interoperability or production safety. No binaries downloaded or supplied by this change.

## Executable qualification entry point

Provision the five clean source checkouts beneath `ZARC_COMMONAPI_SOURCE_ROOT` using their exact upstream repository names. In the approved isolated Linux environment, supply the existing SDK root, generator paths and independently approved hashes, then run:

```sh
PYTHONPATH=src:. python -m tools.run_commonapi_qualification --out build/commonapi-qualification
````

The runner verifies source commits and SDK files, rejects missing prerequisites and skipped tests, and preserves generator/build logs, output digests and qualification results. An observed fixture pass remains subject to independent review; this PR does not provide external SDK binaries or authorization.
