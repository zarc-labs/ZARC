# CommonAPI dependency qualification


Commit pin: 55821f99247c9e9e3dbb686fc04902bf07b98c51
Status: NOT RUN; optional provider remains unqualified. Trace ZARC-HOST-006. Use the existing simulation/vehicle/native-commonapi.md candidate and its five pinned upstream source commits.

Before execution, obtain the approved generator binaries and their independent SHA-256 values, source checkout identities, compiler/Boost/JVM and runtime library versions, licences and dependency closure. Keep all execution in an isolated Linux test environment with no physical vehicle access.

Use the documented ZARC_REQUIRE_COMMONAPI=1 and ZARC_COMMONAPI_ISOLATED=1 settings and the exact SDK root, generator paths and digest inputs specified in the existing fixture instructions. Run the existing tests/simulation/test_native_commonapi.py suite; missing prerequisites and skipped required cases are failures for this campaign.

Retain source and binary identities, generated-code digests, build/link records, registration, availability, finite request/reply, boundary values and unregister evidence, plus exit status and exact ZARC commit. Verify independent review before declaring the selected combination qualified. This local IPC fixture does not establish wire interoperability or production safety. No binaries downloaded or supplied by this change.
