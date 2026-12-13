# Engineering-tool interchange profile selection — H1 preparation

Decision ID: ZARC-INTERCHANGE-LOCAL-JSON/1. Selected development profile,
2026-12-13. Source basis: `dc431afbf999cb3b11eb1034a23ce0f33026d31e`.
This is a binding selection under issue #842, not a normative SRS amendment,
an independent reviewer decision, or permission to exchange actual supplier
data. H1 remains NOT RUN and conformance C0.

## Selection criteria and alternatives

The first representative exchange must support one supplier-to-recipient
local-file handoff, stable scoped identities, a recipient-specific comparison
with known units, unknown and failed observations, source and digest identity,
controlled change, and a separate recipient decision. It must not require
cloud hosting, vendor seats, paid licences or disclosure of native proprietary
models. A second party must be able to verify the selected artifact without
producer internals. Select the least expansive binding that exercises those
semantics; do not claim that syntax or schema validation proves engineering
equivalence.

| Candidate and public reference | Semantics and lifecycle | Tool and licensing constraints | Decision for this binding |
| --- | --- | --- | --- |
| [RFC 8259](https://www.rfc-editor.org/info/rfc8259/) (STD 90, Dec 2017) + [JSON Schema 2020-12](https://json-schema.org/draft/2020-12/) | UTF-8 data syntax and explicit structural dialect; application semantic contract, revision identity and review decisions remain separate. A versioned local schema can be retained without network resolution. | Existing standard-library Python verifier under MIT in the inspected tree; Python has [PSF terms and bundled notices](https://docs.python.org/3.12/license.html). Optional independent structural tool [python-jsonschema](https://github.com/python-jsonschema/jsonschema) advertises 2020-12 support and MIT; exact executable and dependencies must be admitted and pinned by the recipient. Public specification access does not permit arbitrary republication of standard text or supplier payloads. | **SELECT** the existing restricted JSON binding v1. No new dependency. |
| [OMG ReqIF 1.2](https://www.omg.org/spec/ReqIF/1.2/) (July 2016) | XML exchange of requirement objects, attributes, specifications and relationships. Native requirement revision and tool mappings need explicit agreement; a requirements exchange alone does not establish scope-bound observation validity or recipient evidence authority. | [Eclipse RMF](https://projects.eclipse.org/projects/modeling.rmf) provides a ReqIF model and ProR; its project metadata lists EPL-1.0, with exact component terms and notices to be checked before use. Native tool import/export may lose vendor types, formatting or relations; no proprietary license or supplier file is assumed. The OMG specification and schema terms are separate from implementation licenses. | **NOT SELECTED** for the evidence handoff. Preserve ReqIF as a distinct requirements-tool exchange candidate; no conversion equivalence inferred. |
| [OSLC Core 3.0](https://open-services.net/specifications/) (OASIS Standard) | Linked resources and service integration; requires separately selected domain vocabularies, resource identity, service availability, lifecycle and authorization. Links may be stale or unavailable independently of archived evidence. | [Eclipse Lyo](https://github.com/eclipse-lyo/lyo) supplies an SDK; [project metadata](https://github.com/eclipse-lyo/lyo/blob/master/pom.xml) lists EPL-2.0. The exact version and all components' terms require admission. Service deployment, data access, hosting and identity are not justified for the first offline handoff. | **NOT SELECTED**; potential later connected integration, not required for local exchange. |
| [INCOSE TIMLM](https://www.incose.org/group/tool-integration-model-lifecycle-management-working-group/) and [DEIX](https://www.incose.org/group/digital-engineering-information-exchange/) | TIMLM examines tool interoperability and lifecycle exchange; DEIX addresses information content and relationships. Working-group alignment is not itself a versioned exchange protocol or proof of conformance. | Publicly available overview and appropriately licensed artifacts only. No membership, standards-document redistribution, endorsement or tool access inferred. | **REFERENCE** for standards selection; DEIX viewpoint mapping remains separately tracked in #841. |
| [RFC 8785](https://www.rfc-editor.org/info/rfc8785/) (June 2020) | Standardized JSON canonicalization with different numeric and ordering rules from the existing Python encoding. | Existing implementation cannot be assumed byte-equivalent. No implementation or specification reproduction admitted. | **NOT SELECTED** as the digest encoding for v1; evaluate as a separate versioned migration, with compatibility and rollback evidence. |

The cited public pages were reviewed on 2026-12-13. Selection uses their
documented scope and available tools, not claims of complete format coverage.
The project does not redistribute those specifications in this decision.
For any subsequently selected tool or payload, resolve the exact rights,
dependencies, notices, permitted export and recipient access in #812 and
PILOT-02 before distribution. The inspected repository LICENSE is MIT
(blob `905f789240d9c4741a47422edcfdca6fbb53e2e6`); this observation does not
resolve the separate project licensing disposition.

## Exact selected profile and example

Reuse [the existing version-1 candidate exchange contract](candidate-exchange-contract.md).
This is a project-specific semantic schema using the selected JSON syntax and
schema dialect, not a new international engineering information standard.

| Item | Selection |
| --- | --- |
| Direction / transport | Supplier to recipient, manually transferred local JSON files, UTF-8; no network endpoint or new transport |
| Delivery identity | `synthetic.one-to-many-delivery/1` |
| Structural dialect | JSON Schema 2020-12, [delivery schema](../../../interfaces/schemas/engineering-exchange/delivery.json), blob `d7fc54c0f0013a63def86912b30d84865991aadb` |
| Mandatory ordered capabilities | declared-limit-check, sha256-pin, scoped-synthetic-observation |
| Parsing limits | At most 2 MiB per file, UTF-8, duplicate names and nonfinite constants refused; no undeclared fields or versions |
| Numeric and digest domain | Existing Python 3 JSON encoding reference: sort keys, compact separators, literal non-ASCII, SHA-256; no RFC 8785 or arbitrary cross-language canonicalization claim |
| Compatibility | Version 1 with version 1 only. Unknown required capabilities and any new fields rejected. New meaning or encoding needs explicit new contract and compatibility decision, not an automatic upgrade. |
| Semantic checks | Exactly the two ordered synthetic checks (charge current, A, maximum; efficiency, ratio, minimum). PASS/FAIL/UNRESOLVED preserve the declared value and condition; missing value never becomes PASS. |
| Source and decision | Expected delivery and source digest supplied separately; identity is not authentication. Producer decision NOT_RECORDED, acceptance NOT RUN, conformance C0; any recipient decision remains separate. |

The example is the already implemented [one-to-many demonstrator](one-to-many-showcase.md),
not a new model: select synthetic OEM-B / CFG-DEMO-SUV from
`tests/fixtures/local-engineering/one-to-many-profiles.json` (blob
`5741bf04bc4fb0754b8990c84c9e541e2be491c1`). Its declared current upper limit
is 260 A and efficiency lower limit 0.96. In the existing synthetic change
fixture, charge-current declaration changes from 250 A to 275 A: expect
baseline PASS and revised FAIL; the efficiency result may be retained only
under the existing verified unchanged dependency rule. This is a declared
comparison, not a physical battery or vehicle result.

The standalone verifier at
`src/engineering/tooling/studio/exchange_recipient_verifier.py` (blob
`ee3fbe4e0f2061a09e90114317a53c457193743d`) uses the standard library,
checks exact fields, nested digests, independent input pins, two observations,
declared comparison and separate decision boundaries. The source-backed
verifier is separately needed to establish reference equivalence. A separate
implementation authored by ZARC is not an independent organization.

Existing developer test anchors (not newly executed in this selection):
`tests/local_exchange/test_one_to_many.py` (blob
`b9261900ee30f85c3ce5725ba997518f027580de`) and
`tests/local_exchange/test_one_to_many_campaign.py` (blob
`dfd6b259b7d259c77894edf341bdafd9906f252f`). Follow the standalone verifier
reproduction command in the candidate contract and the repeat-campaign
procedure in the demonstrator. Full schema validation and tool-independent
semantic conformance have not been established by the selection.

## H1 follow-through, not a second pilot

Use the existing [H1 readiness record](h1-pilot-readiness.json) and
[matched benchmark plan](matched-benchmark-plan.md), historic plan #319 and
active issues #828 and #862. Preserve that record's empty external-evidence
fields; this selection is a candidate input to PILOT-04, not a passed gate.

| H1 gate | Follow-through for the selected binding |
| --- | --- |
| PILOT-01/02/03 | Named independent supplier/recipient, permitted data and export, approved exact scope; no external transfer now. |
| PILOT-04/05 | Pin selected schema and actual example, exact recipient adapter/tool and dependency licenses, independent trust process. Compare schema and semantic verification for positive, mismatch, missing, invalidated, unsupported version/capability and disclosure refusal cases. An independent organization runs the recipient path and records accepted/rejected/deferred outcomes separately. |
| PILOT-06 | Preserve the old delivery/profile/digests. Run controlled revision change and changed/unchanged/unknown evidence cases. For migration propose a new version with explicit field/meaning loss and compatibility matrix; refuse unsupported versions, retain original export and demonstrate rollback to the old version without overwriting its evidence. |
| PILOT-07/08 | Use the same task and approved outputs/limits for incumbent comparison. Substitute a genuinely separate recipient adapter under the unchanged v1 contract; verify prior export readability, scoped result equivalence, exit and residual dependencies. |
| PILOT-09 | Record actual participant verdict and limitations. No release, commercial benefit or acceptance before the named authority's decision. |

ODX diagnostic descriptions (#897), selected MDF/measurement export (#894),
ARXML/DBC/LDF migration (#896), and broader format-specific profiles retain
their own scope and qualification. Do not select or admit them implicitly
through this local JSON decision. No physical or H1 tests, procurement, new
service, membership, external contact or contract were authorized or executed.

Issue #842's comparison and one-binding selection are complete in this record;
execution and qualification remain in the existing linked H1 and format-specific
trackers. The controlled requirements, architecture, schemas and existing
historical evidence are unchanged.
