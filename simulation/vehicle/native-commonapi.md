# Optional native COVESA CommonAPI fixture

Trace: ZARC-HOST-006. Candidate upstream selection, not approval of CR-003 or CR-004.

The host fixture defines the same selected service ID 0x1234, instance 1, method 1, major 1/minor 2 and a UInt32 echo in Franca IDL and SOME/IP deployment. It invokes the actual upstream generators and links their generated proxy/stub against the real COVESA runtime libraries. Separate provider and consumer processes exercise native registration, availability, finite request/reply, boundary values and unregister. The selected local routing configuration disables multicast discovery. Native local middleware IPC does not establish on-wire interoperability or physical-network timing.

Owner-provisioned dependency candidates (source commits verified from upstream refs):
- capicxx-core-runtime 3.2.4: 0e1d97ef0264622194a42f20be1d6b4489b310b5
- capicxx-someip-runtime 3.2.4: 86dfd69802e673d00aed0062f41eddea4670b571
- vsomeip 3.5.8: e89240c7d5d506505326987b6a2f848658230641
- capicxx-core-tools 3.2.15: 3ffd442877b2e3e248c3f90d396fd8691a2dcb82
- capicxx-someip-tools 3.2.15: c867e4bb56e8a858f3135c8254f0153061790c01

The dependency combination has NOT been built or validated in this session. Generator binary SHA-256 values must be independently approved and provided by the owner; no unverified binaries are downloaded or bundled. Run in a dedicated Linux container with private runtime directories, no vehicle access and no other vSomeIP applications. Set ZARC_REQUIRE_COMMONAPI=1, ZARC_COMMONAPI_ISOLATED=1, ZARC_COMMONAPI_SDK_ROOT, ZARC_COMMONAPI_CORE_GENERATOR, ZARC_COMMONAPI_SOMEIP_GENERATOR, ZARC_COMMONAPI_CORE_SHA256 and ZARC_COMMONAPI_SOMEIP_SHA256. Then run PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p test_native_commonapi.py -v. When explicitly enabled, missing SDK or failure fails the test; ordinary host CI skips it. No native evidence, licensing approval, general CommonAPI coverage or acceptance claim.

Upstream references: https://github.com/COVESA/capicxx-core-tools/tree/master/CommonAPI-Examples/E01HelloWorld and https://github.com/COVESA/capicxx-someip-tools/blob/master/README.
