# Additional source-level candidate contributions

The controlled SRS 5.0.0 is unchanged. The following code implements
selected remaining behaviors, with test definitions; no test execution,
independent approval, physical validation or full-criterion closure is inferred.

| Requirement | Source | Test | Remaining boundaries |
| --- | --- | --- | --- |
| ZARC-HOST-008 | src/engineering/platform/guest_shutdown.py | tests/platform/test_guest_shutdown.py | Approved guest/clock policy, integration with actual hypervisor and fallback authority |
| ZARC-STD-031 | src/engineering/local_exchange/derivative_lifecycle.py | tests/engineering_services/test_derivative_lifecycle.py | Trusted publication head and authenticated external decisions, real protected-package integration |
| ZARC-STD-038 | src/engineering/services/conformance_appeals.py | tests/engineering_services/test_conformance_appeals.py | Actual qualified assessors, authenticated governance records and independent review |

The guest observer has no actuation authority. Its caller owns authentication
and a common monotonic clock; a restarted required guest invalidates the
request. The lifecycle and appeal projections consume externally admitted
records with exact head pins; hash linkage alone does not establish authority.
Historical assessment records are not overwritten or marked current.
