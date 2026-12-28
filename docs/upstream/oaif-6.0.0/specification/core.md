# Core semantic contract — OAIF 5.0.0

## 1. Scope and language

The terms MUST, MUST NOT, SHOULD and MAY express OAIF obligations in the RFC 2119 / RFC 8174 sense. The
published structural schema is `schemas/interface.schema.json`; this document supplies the normative
semantic rules for the contract language. The reference checker is an implementation aid, not a
replacement for these rules, and a contradiction blocks validation.

| Field | Meaning |
| --- | --- |
| format | Exactly `oaif/3.0.0` for an interface declaration. Related record types have their own schema constants as described in `grammar/identity-token-model.md`. |
| id | Globally scoped reverse-domain-style identifier, lower-case segments separated by dots; choose namespace you control; underscores allowed after segment start |
| version | Contract version, independent of format version; three nonnegative decimal components, no leading zeros |
| description | Human-readable purpose |
| types | Optional dictionary of bounded named data types |
| members | Nonempty dictionary of observable interactions |
| profiles | Optional unique list of specialized rule sets; core is implicit |
| facets | Optional dictionary of explicit profile-specific constraints |
| extensions | Optional namespaced data; informational unless the same key is declared in required_extensions |
| required_extensions | Optional map of mandatory extension IDs, immutable specification artifact pins and scope; unknown or unadmitted IDs block validation |

Exactly one document per source; no duplicate keys or unknown structural fields. A member omitting availability is required; other defaults are only those explicitly defined in the specification. Empty optional maps are equivalent only when explicitly normalized by the model; a conservative digest comparison does not assume this. IDs are stable; a name or version is not proof of identity without a trusted registry/manifest. Description text is not executable or a permission grant. Contract authoring status and approval are separate evidence, not self-declared by the author.

## 2. File formats and limits

Author in a restricted YAML 1.2-style JSON-compatible subset or RFC 8259 JSON. YAML allows block and flow maps/sequences and quoted/plain strings; keys must be strings. Only lowercase true/false/null and canonical integer tokens are implicitly interpreted; ambiguous plain numeric/date-like values should be quoted. The parser rejects aliases, anchors, explicit tags, directives, duplicate keys and multiple documents. JSON rejects duplicate names and nonstandard constants. UTF-8 only; invalid Unicode surrogate code points refused. Non-integer JSON number tokens and YAML numeric decimal/exponent tokens are refused; exact quantities use strings. Floats are semantic payload types, not structural JSON numbers. Structural integer tokens are restricted to +/- (2^53-1). The reference parser limits encoded source to 1 MiB, nesting to 48 levels and parsed nodes to 50,000; these are authoring tool limits, not vehicle runtime limits.

Normalized JSON output is UTF-8 with object keys sorted by Unicode code point, the separators `:` and `,` with no surrounding whitespace, and an escape set closed exhaustively as follows: QUOTATION MARK is emitted as `\"`, REVERSE SOLIDUS as `\\`, and each code point from U+0000 through U+001F as the two-character form `\b`, `\f`, `\n`, `\r` or `\t` where one is defined, otherwise as the six-character form `\u00XX` using lower-case hexadecimal digits. No other code point is escaped: U+007F, U+2028, U+2029, `<`, `>` and `&` are emitted as raw UTF-8. An implementation MUST NOT apply HTML-safe escaping of `<`, `>` or `&`, MUST NOT escape U+007F, and MUST NOT escape the two line separators; each of those is a common default elsewhere and each yields different bytes, so different digest, for one contract. Key ordering MUST be by Unicode code point over the decoded scalar value, not over UTF-16 code units: U+1F600 sorts after U+FFFF by code point and before it by UTF-16 unit, and the code-point rule is normative here. OAIF performs no case folding, no compatibility folding and no Unicode normalization, so the NFC and NFD encodings of one visually identical name are two distinct keys with two distinct digests. An author SHOULD encode identifiers in NFC before authoring; a consumer MUST NOT normalize on receipt, because normalizing a key changes the digest it exists to check. Those bytes carry no trailing newline. The reference tool terminates normalized output of an authoring document with one final LF as a file delimiter, and the canonical digest SHA-256 covers the compact UTF-8 JSON without that LF. The portable review payload of [portable review sample value validation](review-values.md) is the named exception: its encoded envelope is written without a trailing newline, so the stored envelope bytes equal the digest input exactly. Array order is preserved; no automatic renaming, unit conversion or whitespace trimming in strings. This is a declared OAIF representation profile, not a claim of RFC 8785 compatibility. Consumers MUST use the declared representation and reject unsupported formats; digests detect content changes but do not authenticate signers.

## 3. Type system

References are a primitive name or a local name in the types dictionary. Type names and member names use ASCII identifier syntax; primitive names are reserved. Type definitions form an acyclic directed graph; dangling or recursive references refuse. The reference tool limits the longest named-type graph path to 64 nodes. Requiredness and nullable values are distinct; absence implies neither default nor null. No conversion by coercion. Payload runtime encoding is binding-specific.

| Primitive | Value space |
| --- | --- |
| bool | true or false only |
| int8/int16/int32/int64 | two's complement mathematical signed integer bounds for the bit width |
| uint8/uint16/uint32/uint64 | 0 to 2^width-1 |
| float16/float32/float64/bfloat16 | specified binary floating-point representation, finite values only by default; exact bit/wire behavior belongs to binding |
| decimal | finite exact decimal mathematical value |
| rational | exact reduced rational |
| unit | single empty value (no data) |

Non-finite floating values, signed-zero distinctions and NaN payload preservation are not assumed and need a future explicit extension/mapping. Raw text and bytes are bounded named types, not implicit unbounded primitives.

| Named kind | Definition and meaning |
| --- | --- |
| scalar | aliases a numeric primitive, optional unit and exact range |
| text | UTF-8 scalar values with max_bytes bound, no normalization assumed |
| bytes | opaque bounded octets |
| record | fields map; each field declares type and required boolean, optional description; unknown fields forbidden |
| enum | symbol-to-unique integer code mapping, undeclared code invalid |
| union | exactly one named variant, with its referenced value; tag representation is binding-specific |
| sequence | ordered list with max_items; empty permitted |
| array | ordered fixed-length list |
| map | bounded number of unique UTF-8 string keys, max_key_bytes, typed values; iteration order not semantic |
| nullable | null or the referenced value, never equivalent to omitted field |
| external | opaque external semantic type: exact artifact URI, version and SHA-256, type selector, media type and maximum encoded bytes; its meaning is not validated by OAIF core |
| tensor | bounded rank, element numeric or bool primitive, fixed dimension integer or variable dimension {max: N}; layout declared row_major, column_major or opaque; opaque requires binding-defined layout, so a declaration naming no binding is not an admitted opaque layout and a review value document that selects one must pin the binding it relies on |

An external type is not an alias for bytes or an assertion of semantic equivalence. Its `artifact.sha256` hashes the exact referenced artifact bytes, not an OAIF canonical JSON document; `artifact.uri` is an identifier, not permission to retrieve it. `selector` identifies the intended definition within that artifact (explicit root selector for a single-definition artifact). `media_type` names the carried representation without parameters; `max_bytes` bounds one serialized value. A signed manifest can be the artifact when definitions span files: it must pin dependencies and the selected definition. Nonstandard encodings, recursive graphs, foreign schema systems and future representations may be declared this way, but the core review-value checker refuses their content; an independently admitted binding-specific checker must establish correctness, resource/security constraints and exact representation. The reference tool does not resolve or execute any external artifact.

All size constraints are finite; tensor dimensions are positive for fixed axes and 0..max for variable axes; values and work buffers are separately bounded by an execution provider. Rank is at least one; scalars use primitive types. Tensor shape alone does not determine data ownership, alignment or device access. An enumeration code, variant name or named member is never reused with a new meaning in the same version.

A scalar type or numeric property/event/stream MAY declare `unit` and `range` (two quoted exact endpoints in that unit, inclusive). `unit` is an opaque lexical code: this specification compares it by exact, case-sensitive string equality and assigns it no dimension, no alias and no conversion. No unit registry is admitted by the OAIF 5.0.0 candidate; UCUM is named as a candidate authority for a future admitted registry, and its edition and code set are not pinned here, so the phrase "where representable" states no obligation — representability is not decidable from the core. Two distinct `unit` strings never denote the same dimension: a contract declaring `Cel` and one declaring `C` are different, and reconciling them is a mapping decision outside this specification. Unit identity is explicit; conversions require a mapping and proof of rounding/overflow behavior. The reference validator checks lexical unit presence and exact ranges, not UCUM dimensional equivalence. A deployment needing dimensional reasoning MUST declare it through a `required_extensions` entry under §6 rather than assume a registry resolves it. Endpoint lexical forms: canonical decimal integer/decimal string (no plus, leading zeros, negative zero or redundant trailing fractional zeros) or reduced rational string numerator/positive denominator greater than one. Range endpoints are exact mathematical limits, and for a float domain the core resolves the boundary rather than deferring it: each inclusive endpoint is replaced, for value admission only, by the nearest value representable at that width lying at or beyond it outward — the lower endpoint by the greatest representable value not exceeding it, the upper by the least representable value not below it. An endpoint already representable at that width does not move, and where no domain value lies further outward the endpoint is kept exactly as declared. This admits at most the one representable value straddling each declared limit and is not a tolerance: no epsilon, ulp count or digit allowance is introduced, and integer, decimal and rational domains take no rounding path at all. The declared endpoints remain the written contract value; only the admitted set widens, and a binding MAY still narrow it. Member-versus-alias containment compares the declared endpoints exactly, so a member bound lying within one representable step inside an alias bound is reported as widening — a conservative direction, never a false admission. For integer primitives range endpoints must be integral and within the primitive domain. Numeric alias cycles are forbidden. Exact decimal and rational values are not silently converted to floating point.

## 4. Interaction types and outcomes

Common member fields: kind, optional description, optional availability (required by default; only the explicit value optional permits omission). Optionality concerns support for an entire member, not whether a value may be absent or null. An omitted optional member MUST be advertised unavailable and MUST NOT be offered as a partially conforming implementation; required state transitions, safety constraints, permissions and dependencies cannot be waived by optionality. Any optional member that is implemented MUST fulfill all of its applicable semantics. Member identifiers are scoped to the interface and stable in its lifetime. Member definitions are closed and variant-specific.

| Kind | Required fields | Observable behavior |
| --- | --- | --- |
| property | type, access | Read returns a value or error; access is `const "read"` as of 2026-12-23 under owner fork F-7. It formerly admitted `read`/`write`/`readwrite` with an effect mandatory when writable, and that wording is kept here as the superseded position: a runtime that executes a contract may offer writes, which is the runtime's claim, and an effect declared on a property must be `read_only` |
| operation | input, output, execution, effect, errors | One typed request and terminal typed output or declared error; sync caller awaits terminal outcome, async returns acceptance/handle semantics and later terminal outcome |
| action | input, output, feedback, effect, errors | Long-duration goal, typed progress, terminal success/failure/cancellation; distinct acceptance/rejection and completion |
| event | type | Notification of a fact, no implied request/result, correlation if applicable |
| stream | type | A series of typed samples; delivery facet establishes reliable/best effort, ordering, queue policy and freshness if applicable |

The `effect` field is read_only, logical_write, or physical; it describes contract side effects, not automatic permission. A writable property cannot declare read_only. A physical effect always requires explicit trust, safety and non-best-effort timing facets. All effectful members require explicit trust and integrity. Allowed access does not imply authorization. Error dictionaries map names to payload types; empty dictionary means no domain-specific error, not immunity to infrastructure failures. Common outcome categories: accepted, succeeded, rejected, failed, cancelled, timeout, unavailable, invalid, unauthorized, stale, unsupported, conflict. Their wire code, retries, correlation, cancellation races, deadline handling and result retrieval must be specified by the relevant binding; a successful transport response never implies domain success.

Stream and event ordering is declared by delivery facet; without one no transport QoS promise is made. Synchronous execution does not promise a response time. Async operations and actions require delivery semantics; cancellation is best-effort unless the binding and provider explicitly guarantee stronger behavior, never a guarantee of undo. Backpressure must bound or reject work, not hide loss. For a stateful contract, transitions identify trigger names from members or declared system events; state-machine implementation and guards remain provider obligations. Stateless means no caller-visible session state, not absence of persistent data elsewhere.

Facets are contract-scoped. Every group in `facets` applies to the whole contract and to each of its members: there is one timing class, one `deadline_ns`, one delivery reliability policy and one payload bound per contract, and a facet MUST NOT be narrowed or widened for an individual member. This is a deliberate limit rather than an omission. A set of members needing different timing, delivery or resource guarantees is expressed by declaring more contracts, each carrying the single guarantee set its members share, not by per-member overrides. An implementation MUST NOT infer, from a member's kind or name, a guarantee the contract-scoped facet does not state; the absence of a member-level override is not permission to manufacture one.

## 5. Conformance separation

Structural validation checks the document; semantic validation checks reference resolution, bounded exact ranges, profile-required facets, state transition names, and specified cross-facet conflicts. [Portable review sample value validation](review-values.md) checks declared types and ranges independently of any wire format. Runtime payload validation, behavioral traces, timing, security and binding-specific checks require distinct evidence. A valid contract has no automatic right to access a system. An unsupported profile, unknown required extension, unresolved reference or unpreservable required mapping blocks admission. Informational extensions cannot weaken obligations or become a source of policy truth.

Where two rules speak to the same declaration, this order decides which obligation applies, and a lower number never relaxes a higher one: (1) the structural schema; (2) this specification; (3) the rules of a profile the contract declares; (4) the contract's own `facets`; (5) the accumulation derived from the pinned contracts of a composition graph; (6) a profile a composition voluntarily declares for itself. Levels (3) through (6) only add obligations, so an apparent conflict between a profile rule and a declared facet value is a contradiction and is refused, never resolved by choosing a reading. A composition declaring a profile it did not accumulate from its pins is refused, and a pin declaring a profile the composition omits is not thereby excused.

The refusal is the normative result; the diagnostic is not. The reference checker stops at the first rule it reaches, so a document violating two rules yields one reason here, and which reason that is depends on evaluation order. Two implementations may therefore name different rules for one invalid document and both be conformant, because both refused it. An implementation MUST NOT report success on a document that another conformant implementation refuses, and MUST NOT answer a refusal by reporting the rule it reached first as though it were the only violated one. A claim that a tool enumerates every violated rule class requires separate evidence that this specification does not provide.

The conformance artifacts in `conformance/` state what the portable vectors cover. They do not certify
an implementation or authorize a deployment.

## 6. Future semantic extensions

Every extension key is a stable namespace controlled by its publisher. It MUST NOT override core fields, type/member meanings or profile rules. An informational extension is preserved as canonical data, has no execution or policy effect, and can be ignored without changing the contract's observable guarantees.

When a requirement depends on extension semantics, list that key in `required_extensions` and place its payload at the corresponding `extensions` key. The entry specifies a versioned immutable specification artifact (URI, version, SHA-256 of exact artifact bytes) and a human-readable scope. A registered extension needs a public semantic specification, machine-readable schema, validation rules, deterministic interpretation, compatibility policy, rights and provenance, negative and boundary tests, and an independent approval path. A name alone is not registration or compatibility proof. Any tool that does not recognize and admit the exact pinned specification MUST refuse validation or admission for that contract. The candidate checker admits no external mandatory extension; `inspect` can report the declaration and its digest, but returns an unsupported status and nonzero exit. Source content cannot register or download executable validators. This permits future semantic innovation without accepting an unrecognized obligation as fulfilled.

New interactions that cannot be modeled by the five core kinds require a separately admitted semantic extension or a future format revision; forcing an inaccurate projection into an existing kind is forbidden. Old readers MUST refuse unsupported format dialects. See [interop review](future-interoperability.md).

## 7. Normative obligation register

The applicability column in `governance/requirements-traceability.json` governs scope. External clauses apply only to a realization claiming the named exercise or assessment. Stable OAIF2 identifiers denote obligations across editions. Group cases demonstrate representative behavior and do not certify every individual obligation.

Each row of [contract requirements and traceability](requirements.md) identifies an OAIF-owned
obligation and its repository check. Passing a check establishes only the checked property of the
committed contract artifacts; it is not implementation qualification or production authorization.

### OAIF2-001

An implementation MUST express an interface as one contract model independent of any carrying technology, and MUST NOT let a contract's meaning depend on the binding that transports it.

### OAIF2-002

A consumer MUST accept both the controlled YAML subset and RFC 8259 JSON for one contract, and MUST treat the two as denoting the same contract only when their decoded structures are equal.

### OAIF2-003

An implementation MUST derive contract identity from the SHA-256 digest of the section 2 normalized bytes, and MUST refuse a document whose declared digest does not match its own recomputation.

### OAIF2-004

An implementation MUST refuse a source carrying duplicate keys, unknown structural fields, unbounded sizes or nesting beyond the declared limits, and MUST NOT silently repair one.

### OAIF2-005

A contract MUST declare identity, contract version and format dialect as three separate values, and an implementation MUST NOT read a name or a version as proof of identity without a trusted registry.

### OAIF2-006

An implementation MUST refuse an unresolved, cyclic or self-referential type name and a name outside the closed set, and MUST resolve an `external` type only against its exact pinned artifact.

### OAIF2-007

A contract MUST bound every structure it declares, and an implementation MUST keep required, nullable and optional distinguishable instead of collapsing one into another.

### OAIF2-008

An implementation MUST carry declared numeric limits exactly, MUST NOT route a decimal or rational through a binary float, and MUST refuse a value outside a declared range.

### OAIF2-009

A contract MUST classify every member as property, operation, action, event or stream with the fields section 4 requires for that kind, and an implementation MUST NOT reinterpret a member as another kind.

### OAIF2-010

An operation or action declaring asynchronous execution MUST declare both its acceptance phase and its terminal outcome, and an implementation MUST NOT present cancellation as guaranteed reversal.

### OAIF2-011

An implementation MUST reject a contract whose declared profiles contradict one another or whose profile-required facets are absent, and MUST NOT resolve a contradiction by preferring a profile.

### OAIF2-012

A contract declaring the embedded profile MUST state finite resource bounds, and an implementation MUST treat a bound as a requirement it satisfies rather than a measurement it reports.

### OAIF2-013

A contract declaring hard real-time behavior MUST state its timing class and clock domain separately, and MUST NOT feed a dynamically discovered endpoint into a hard seam without a declared local fallback.

### OAIF2-014

A stateful contract MUST declare its caller-visible states, their transitions and its recovery path, and an implementation MUST NOT expose a state no member reaches or leaves.

### OAIF2-015

A member with a side effect MUST declare its trust, permission and audit requirements, and an implementation MUST NOT treat allowed access as authorization.

### OAIF2-016

A member declaring a physical effect MUST declare safety, timing and non-best-effort delivery constraints, and an implementation MUST refuse one omitting any of them.

### OAIF2-017

A contract declaring the distributed profile MUST state its discovery mode and its partition and store-forward behavior, and an implementation MUST NOT read an unobserved partition as availability.

### OAIF2-018

An implementation MAY adapt a pinned contract only through a mapping the consumer declared compatible, and MUST refuse an unmapped required member instead of degrading it.

### OAIF2-019

A contract declaring the ai profile MUST state model identity, an uncertainty representation, resource limits and a defined fallback, and MUST NOT present an unbounded model reference as reviewable.

### OAIF2-020

A contract declaring the agent profile MUST restrict which capabilities are discoverable and which actions are authorized, and an implementation MUST NOT infer permission from a declared capability.

### OAIF2-021

A contract declaring tensor or buffer members MUST state ownership, layout and the synchronization point, and an implementation MUST refuse an opaque layout naming no binding.

### OAIF2-022

A contract declaring the robotics profile MUST state its frame set, reference frame, convention and time semantics, and MUST NOT present a frame value whose reference is undeclared.

### OAIF2-023

A contract declaring the simulation profile MUST declare its time mode, seeding and replay identity, and an implementation MUST NOT report a replay as reproducible with any of them unrecorded.

### OAIF2-024

A contract declaring the diagnostics profile MUST correlate diagnostic access to an identified session and MUST state which data is privacy-relevant; it MUST NOT use a diagnostic member to bypass a trust requirement.

### OAIF2-025

A binding record MUST cite the exact source artifact and version it maps from and MUST declare every semantic loss the mapping causes; an implementation MUST NOT present an unrepresentable member as preserved.

### OAIF2-026

An implementation comparing two contracts MUST classify the comparison conservatively and MUST report `NOT_PROVEN` rather than infer undemonstrated compatibility.

### OAIF2-027

An authoring tool MUST be usable offline and MUST render generated views as derived readings; it MUST NOT present a view, a card or a page as an approval.

### OAIF2-028

A conformant implementation MUST NOT require a specific runtime, cloud service, vendor product or AI service to express or check a contract.

### OAIF2-029

An implementation citing an external standard MUST pin the exact artifact and record its provenance, MUST state rights and clearance as separately assessed, and MUST NOT let a citation imply compatibility with technology it did not evaluate.

### OAIF2-030

No tool output, schema pass or self-recorded field MAY be presented as release admission, certification or cutover authority; each of those states requires a decision record outside the checker.

### OAIF2-031

A review value MUST be checkable against its declared contract without any mandatory wire encoding, and an implementation MUST NOT require a runtime transport in order to review a value.

### OAIF2-032

An implementation MUST preserve an external artifact's identity, media type and declared bounds, MUST refuse to validate content for which it holds no admitted checker, and MUST report unassessed content as unassessed.

### OAIF2-033

A contract naming a mandatory extension the implementation has not admitted MUST fail closed, and an implementation MUST preserve informational extension data unchanged while giving it no effect.

### OAIF2-034

A provider MUST state which members it actually offers and its operating bounds, and MUST NOT advertise an optional member it does not implement as available.

### OAIF2-035

A composition MUST pin each contract by exact digest, MUST resolve every required role and required connection, and MUST report an incomplete graph as blocked rather than partially valid.

### OAIF2-036

A binding register MUST distinguish an implemented reference slice from an untested target for every entry, and MUST NOT count a planned entry as capability.

### OAIF2-037

A wire plan MUST pin exactly one member and one admitted profile, and an implementation MUST refuse a profile, type or semantic outside that declaration.

### OAIF2-038

A producer and a consumer of one wire plan MUST derive identical octets for one value and MUST refuse a malformed or non-canonical encoding; that agreement inside one implementation is not evidence about a separately written peer.

### OAIF2-039

Where one member is projected through two bindings, an implementation MUST demonstrate that the value survives the projection pair and MUST report the loss instead of asserting a projection it does not have.

### OAIF2-040

An implementation MUST withhold binding admission wherever independent conformance, rights or evidence are absent, and MUST record the block rather than infer readiness.

### OAIF2-041

An implementation claiming a framing, datagram, text-message or request-response exercise MUST have run that exchange in the environment it reports, and MUST NOT generalize the result to a production stack.

### OAIF2-042

A restricted model projection MUST emit only what its pinned plan declares, MUST bind the artifact to the plan's immutable identity, and MUST refuse an unrepresentable semantic rather than drop it.

### OAIF2-043

A native exercise MUST report only what the linked local library actually did, MUST keep a refusal report outside the guard that provoked it, and MUST NOT present an absence check as a device result.

### OAIF2-044

A register MUST distinguish wire, model and native evidence for every entry and MUST state one concrete next action for each unqualified entry.

### OAIF2-045

An automotive native exercise MUST report the headers or SDK it actually used and MUST name the link, toolchain or unit it did not have.

### OAIF2-046

A review payload envelope MUST pin the contract identity, version and digest it was produced against, MUST preserve structured, tensor and precision-sensitive values exactly, and MUST refuse a non-canonical or mismatched envelope.

### OAIF2-047

A qualification report MUST identify each artifact by exact digest, MUST state campaign completeness and retention, and MUST NOT let a filled template read as an approval.

### OAIF2-048

A native API reference exercise MUST keep its register entry aligned with the test that produced it and MUST describe itself as bounded and synthetic.

### OAIF2-049

A model projection into an IDL family MUST refuse a reserved identifier, and a JSON-native family MUST refuse a non-JSON input class by naming it.

### OAIF2-050

An implementation reproducing canonical payload bytes MUST obtain the same octets from the structural schemas alone, and MUST key-order Unicode by code point rather than by encoding unit.

### OAIF2-051

A qualification report MUST carry the contract identity and hash exactly as pinned, and an implementation MUST refuse a pin whose syntax or hash form it does not re-derive.

### OAIF2-052

A frozen inventory record MUST be reproducible from the tracked bytes it names and MUST be written only by its declared generator; a reader MUST refuse a record whose digest or size disagrees with the tree.

### OAIF2-053

A timing, industrial-ethernet or discovery message-model exercise MUST report pinned-library encoding only, and MUST NOT claim timestamping accuracy, device behavior or interoperability.

### OAIF2-054

A wireless attribute or security-manager exercise MUST report pinned-parser encoding only, and MUST NOT claim pairing, over-the-air interoperability or real peripheral behavior.

### OAIF2-055

A diagnostic data-object exercise MUST report a repository-authored document only, and MUST NOT claim vendor database access or conformance to any ASAM specification.

### OAIF2-056

A measurement or calibration transport exercise MUST report framed request and response dissection only, and MUST NOT claim an electronic control unit, a calibration write or acquisition streaming.

### OAIF2-057

A vehicle-description import exercise MUST report pinned-model block readings only, and MUST NOT claim description-file access, calibration authority or interoperability.

### OAIF2-058

A regional telemetry exercise MUST report sentence framing, table and checksum behavior only, and MUST NOT claim device identity, server ingestion or a live vehicle.

### OAIF2-059

A time-sensitive networking frame exercise MUST report tag and TLV encoding of a pinned frame model only, and MUST NOT claim a switch, a schedule, a wire or time synchronization behavior.

### OAIF2-060

A cluster data-model exercise MUST report pinned-model TLV and table behavior only, and MUST NOT claim a fabric, a commissioner, attestation, certificate handling or an over-the-air exchange.

### OAIF2-061

An accelerator binding-layer exercise MUST report host-side wrapper behavior only, MUST NOT report success once the library whose absence it asserts becomes discoverable, and MUST NOT claim a device, a kernel launch or accelerator interoperability.

### OAIF2-062

A heterogeneous compute binding-layer exercise MUST report host-side wrapper behavior only, MUST NOT report success once the runtime whose absence it asserts becomes discoverable, and MUST NOT claim a device, a kernel launch or accelerator interoperability.

### OAIF2-063

A robotics interface encoding exercise MUST report pinned-codec readings only, and MUST NOT claim a daemon, discovery, transport, quality-of-service policy or robot behavior.

### OAIF2-064

A service-interface description exercise MUST report pinned-parser readings only, and MUST NOT claim a runtime, a generated binding, a transport or a conformance result.

### OAIF2-065

A ground-truth reference exercise MUST report only what a repository-authored schema compiled through the pinned runtime did, and MUST NOT claim a simulator, a peer or published-schema interoperability.

### OAIF2-066

A scenario description exercise MUST report documents validated through the pinned authoring model only, and MUST NOT claim a simulator, vehicle dynamics, scenario execution or conformance to any ASAM specification.

### OAIF2-067

The specification MUST state every obligation identifier of the trace table as one clause here, using only the verbs section 1 declares, MUST support each identifier with evidence written for that identifier rather than only with a shared sweep, and an implementation MUST NOT claim conformance to an identifier this register does not state.

### OAIF2-068

The candidate MUST publish the declared canonical representation as a machine-readable derivation corpus readable without importing this implementation, every accepted vector MUST carry the canonical bytes and their digest and MUST regenerate to them, and every refused vector MUST keep refusing for the reason it records. An implementation that reproduces the corpus MAY state that it reproduces this canonicalisation, and MUST NOT state that the corpus qualifies, certifies or approves it.

### OAIF2-069

A register of external technology-evaluation targets MUST record each requirement link as either resolved by a binding that carries it or as explicitly unmapped, and MUST NOT report a figure as a current-tree count when it was pre-declared by hand. Recording a target as unmapped MUST NOT be presented as closing it.

### OAIF2-070

The candidate MUST maintain one authoritative machine-readable completion register covering every requirement, research obligation, interface capability, technology target, binding, language SDK, review finding, verification activity and qualification obligation, and each record MUST state its implementation, integration, verification and qualification state, its evidence, its known limitations, its remaining dependencies, its acceptance criteria and its next action. A record MUST derive its identity, title, source and evidence from the authority that states them, and an authored disposition MUST NOT restate or redefine one. A record that names an external blocker MUST NOT be counted as a successful implementation, and the register MUST NOT grant an independent verification, a hardware qualification or an approval to itself. The committed register MUST match the tree it describes; a register that has drifted MUST be refused rather than corrected by editing its numbers.

### OAIF2-071

The completion dashboard MUST derive every reported figure from the authoritative register, and MUST NOT carry a number that the register does not produce. Each domain the dashboard names MUST have at least one record mapped to it, and an unmapped or empty domain MUST be refused rather than displayed as having nothing outstanding. Evidence levels MUST be reported independently of implementation states so that no rung of the evidence ladder follows automatically from the existence of a schema, a catalog entry, an import, a fixture, a passing build or a skipped test.

### OAIF2-072

The candidate MUST evaluate every record of its completion register against eleven completion criteria: requirement documented, semantics specified, implementation exists, integration established, normal behaviour verified, refusal behaviour verified, limitations explicit, evidence reproducible, dependencies and rights documented, catalog scope accurate, and documentation matching the implementation. Each criterion MUST be derived from the tree: semantics from the clause this register states for that identifier, integration from the shipped modules the cited test modules import, and dependencies and rights from a recorded rights, access and feasibility determination beside the catalog entry. A criterion MUST NOT be reported satisfied because nothing contradicts it, a record MUST NOT be reported ready while any applicable criterion is unsatisfied or unassessed, and a record that states no implementation MUST NOT be reported ready at all, and the plan of remaining external qualification MUST name every record whose criterion is open without stating a figure the register does not derive.

### OAIF2-073

One census MUST enumerate every semantic obligation mission section 7 names, keyed by that directive's own bullet text, assigning each item exactly one home and citing only rule objects the module publishes. A public rule the census does not reach MUST be treated as a defect rather than left unreachable.

### OAIF2-074

A semantic obligation that no declaration decides MUST be recorded as out of reach with its named external authority, and MUST carry no rule. An out-of-reach obligation MUST NOT be reported satisfied by the existence of a schema field, a description string or a plan artifact.

### OAIF2-075

The semantic core MUST decide from declared text and exact arithmetic alone, and MUST NOT import a transport, execute target code, open a socket, load a vendor package or read a filesystem path. A rule whose decision needs a runtime observation MUST be stated out of reach rather than approximated here.

### OAIF2-076

One namespace grammar, one member-address form, one pin triple and one identity URN MUST govern every identifier the core admits or emits. A partial, padded, mis-cased, over-long or out-of-grammar token MUST be refused and MUST NOT be repaired by defaulting. An identity MUST name a declaration only, and MUST NOT be presented as naming a process, host or deployment.

### OAIF2-077

A boolean MUST admit exactly the literals true and false and MUST refuse every coerced token, the unit type MUST admit only null, a nonfinite pattern and a negative zero MUST be refused while a subnormal MUST decode to its exact rational, an integer bound pair MUST be canonical, ordered and inside its declared word, and a declared unit MUST be paired with an explicit range bound.

### OAIF2-078

A fixed-point declaration MUST state a width from the admitted set, an explicit signedness, a positive exact rational scale and an exact offset. Every quantisation MUST apply exactly one declared rounding mode and exactly one declared overflow policy, MUST compute in exact rationals, and MUST disclose an applied rounding, saturation or wrap in its result flags; a value outside the word MUST be refused where the declaration names refusal.

### OAIF2-079

A timestamp admitted by this profile MUST be a UTC instant of the declared form with validated calendar fields, and a local-offset or leap-second stamp MUST be refused rather than normalised. A clock uncertainty MUST be a positive integer nanosecond radius denoting a closed interval, and a declared frame set MUST be non-empty, duplicate-free and inclusive of its reference frame.

### OAIF2-080

A rotation quaternion MUST have squared norm exactly one, and a rotation matrix MUST be exactly orthonormal with determinant +1 over the declared rationals. A tolerance band MUST NOT be applied at this layer, and a reflection MUST NOT be admitted as a rotation.

### OAIF2-081

Declared quality MUST stay within the closed ordinals that end inside this repository, and an artifact of this candidate MUST NOT claim a higher rung. Provenance MUST be the exact pin of the artifact it names and MUST NOT be a bare name.

### OAIF2-082

Each validity state MUST carry its own wording and MUST NOT collapse onto another, a description MUST NOT overload null to mean more than one of absent, unknown or invalid, and a member error symbol MUST NOT shadow a category of the closed outcome vocabulary. The phase of an outcome category MUST come from the single map that assigns it.

### OAIF2-083

Backpressure, continuity, persistence and dependency order MUST be ruled over the facet documents the schema admits, and no core field MUST be invented to hold them. A bounded block MUST declare a positive queue depth, a volatile store MUST NOT promise restore or reconcile recovery, a durable store MUST name its recovery class, and a cyclic or self-referential dependency graph MUST be refused.

### OAIF2-084

The difference between two declarations sharing one id MUST be classified from a closed change vocabulary in which subtraction outranks addition, and MUST NOT be reported as a compatibility verdict. A configuration variant MUST hold one canonical key over its sorted duplicate-free profile list, and two declarations with different ids MUST be refused as different interfaces rather than read as evolution.

### OAIF2-085

Each of the 29 software-defined-vehicle architecture classes MUST be describable as a placement carrying its substrates, its timing ceiling, its ownership boundary and the assumption a reader draws from it. A class MUST NOT be admitted without that assumption stated, and the placement relation MUST be a strict order, so no nesting chain loops back on itself.

### OAIF2-086

A deployment MUST state the substrate each component runs on and the component it sits inside, and a placement MUST be refused where the class declares no admission for it or where the host substrate is not able to hold the guest substrate. Component names MUST be unique, self-nesting MUST be refused, and an empty deployment MUST be refused as describing nothing.

### OAIF2-087

A placement's timing and state obligations MUST be read from the pinned contract it names and not from the deployment's own description, using the class order and mode set the interface schema declares. An obligation stricter than the ceiling of the class a component sits in MUST carry a stated reservation, and a contract pin this review was not given MUST be refused rather than reported as unchecked.

### OAIF2-088

A dependency reaching outside the operator's ownership MUST be reported with the components it reaches through, and a deployment that declares a disconnected vehicle MUST NOT also place an externally owned component. An architecture coverage claim MUST stay at the state its cited evidence supports and MUST state the limit of its own claim; a described architecture MUST NOT be reported as a supported or exercised platform.

### OAIF2-089

Evidence bytes MUST be read from the object the caller named and MUST NOT be read through a name that resolves to a different object. The size and modification time recorded for an artifact MUST come from the opened object before and after the read, and an artifact whose bytes do not match its own description MUST be refused. A platform without no-follow open flags MUST refuse a reparse point, a directory and a non-disk object by testing the opened handle, and MUST NOT fall back to an ordinary read.

### OAIF2-090

A derived record published as one document MUST state each claim its rows share once, and every reference to that statement MUST expand to a value the same record publishes. A reference that names no value, names a field other than the one holding it, or is cited by no row MUST be refused, and a derived record that does not fit within the publication bound MUST be refused at generation rather than published truncated. Tables a record renders MUST be ordered by the authority that defines their rows, not by the order the stored document happens to list them.

### OAIF2-091

The extension admission register MUST carry exactly the twelve fields the framework declares, MUST state the three fixed non-claims verbatim, MUST name the namespace and the admission policy that own every listed identity, and MUST be re-derived from the pinned record bytes on each read. A register row that outlives the bytes it names, a criteria pin that disagrees with the specification it names, or an unadmitted mandatory extension read as any forbidden reading MUST be refused.

### OAIF2-092

Every extension admission record MUST pin its semantic specification, machine-readable schema and conformance vectors as digest-identified repository artifacts, MUST exercise each declared rule through both an admitted payload and a matched refusal, and MUST record the outstanding external need that keeps a provisional row out of admission. A pin whose bytes disagree with its recorded digest, or an unverified external source recorded without its outstanding need, MUST be refused.

### OAIF2-093

The extension checker MUST refuse any record that names an executable, a retrieval target or a grant it asserts, MUST keep its refusal census closed in both directions between the module and the specification, and MUST NOT execute, load, resolve or retrieve anything an imported document names. An extension whose decision procedure names a program MUST be rejected rather than sandboxed.

### OAIF2-094

A technology compatibility kit register MUST be re-derived from the tree it claims on every verification: each case digest, path, identifier, record field set and evidence pointer MUST be checked against the committed bytes, and a register that no longer describes its tree MUST be refused before any case executes. A case file committed with no register row, a fixture tree no registered case names and a fixture whose bytes differ from the digest pinned for it MUST each be refused by naming what drifted. Every kit record MUST be stored as canonical JSON plus one line feed, and the kit's activity list, evidence ladder and format tokens MUST be read from the authorities that define them rather than restated. A kit runner MUST NOT import, read or resolve any path under this repository's internal test directory, and the records it emits MUST be byte-identical across hash seeds and checkout locations.

### OAIF2-095

A compatibility kit MUST execute both declared directions of every registered case: the pass fixture MUST be admitted and the matched near miss MUST be refused by the rule the case names, and a near miss refused for any other reason MUST be reported as a forged pass rather than as a result. A report MUST state the evidence rungs it reached as a prefix of the declared ladder, MUST state the external stage it defers together with the thing that stage requires, and MUST carry no approval. A report MUST NOT claim a rung belonging outside this repository, MUST NOT close an activity whose case defers external evidence, and MUST NOT be published as a result until it has been verified against the case it reports on. Every measurement a report publishes MUST be recomputable from the fixture it cites, and a case whose demonstration needs a second implementation, a native target, physical hardware or an approver outside this repository MUST report that dependency as unmet instead of claiming the rung.

### OAIF2-096

A composition review MUST bind a declared state discipline to the subsystem the graph assembles rather than to the whole review: pins that no component joins MUST be free to state opposing disciplines, a component that joins them MUST be refused rather than reconciled by precedence, a profile the composition claims for itself MUST hold in every subsystem the review draws, and attribution MUST find its evidence inside the subsystem or path the claim binds. A member-level flow across two state disciplines MUST name an isolating component boundary and cite the transformation that carries the state, and every such refusal MUST name its own subsystem, seam or dependency.

### OAIF2-097

A composition compatibility review MUST report each declared assessment dimension separately in one of four kept-apart states, MUST roll up by the weakest subsystem, and MUST NOT read a dimension as passed because nothing contradicted it. A member-level flow model MUST be a separate explicit document supplied beside the composition, its absence MUST be reported rather than assumed, every endpoint, carrier, boundary and transformation MUST resolve against the pinned contracts and the drawn graph, an uncited transformation and an unexercised boundary MUST each be refused, and the command surface MUST forward the model on the same route its tests drive.

### OAIF2-098

One code path MUST generate one tree per mission language from the pinned contract and its review value, and the generated tree MUST be a function of those bytes alone: no clock, host fact or environment MAY enter an emitted file. Every manifest MUST pin each artifact's octets and digest, MUST record that no toolchain ran, and MUST deny a host-measurement claim. The register MUST cite the committed manifest of each language whose tree exists and MUST NOT claim compilation, publication or reproduction that no run recorded.

### OAIF2-099

A round-trip program the host is able to run MUST print bytes equal to the canonical spelling of the review value and equal to the digest its manifest pins. A target this host does not compile MUST be proven by its committed scanner literals and a restatement of its scanner algorithm replayed over the canonical document, and the restatement MUST NOT be reported as a compilation. A type-erased run MUST NOT be recorded as a typecheck.

### OAIF2-100

A review value, declared construct, field carrier or manifest the generator is unable to carry faithfully MUST be refused with the construct named; MUST NOT be dropped in silence, approximated, or escaped by an invented spelling. A manifest that disagrees with the bytes beside it, however the disagreement arises, MUST be refused rather than reported as a verified tree.

### OAIF2-101

An OEM interface evaluation register MUST declare its family format, its assessment date and the mission sections it answers, and its record census and totals MUST be derived from its own entries. A committed register that does not equal what the builder's measured table derives MUST be refused, and a record count that its entries do not carry MUST NOT be published.

### OAIF2-102

Every field of every evaluation record MUST take its value from the closed vocabulary the register declares, and every record MUST carry all eleven fields the mission names. A record that drifts outside a declared vocabulary, names an edition no readable source yielded, records a source as unread beside an assessment that says it was read, claims a read beside a measurement that refuses it, or reports a bound slice its coverage field does not name MUST be refused at build, and no vocabulary value MUST state a rights clearance, a license or an approval.

### OAIF2-103

The record that replaces a catalog placeholder MUST preserve the placeholder it replaces: its regions, its state, its evidence basis and its measured scope text MUST survive the split unchanged. The register MUST NOT assert a rights clearance, a license, a worldwide absence of either, or publisher authorisation, and any position the assessment does not hold MUST be stated with the declared limit vocabulary.

### OAIF2-104

Every binding-catalog row that replaces the placeholder MUST state its qualification as an outstanding action and MUST keep the planned, unqualified and no-slice state, and every region the placeholder claimed MUST appear in at least one replacement row. A row that claims access to a proprietary interface, an exercised device or a granted permission MUST be refused, and the replacement MUST NOT drop a region, a named organization or the measured scope of the row it replaces.

### OAIF2-105

The architecture inventory, layer contract, evidence-classification, identifier-stability and CLI-surface checks MUST remain gated against the committed tree: every module inventory row MUST match the package's own module list, every layer boundary MUST hold at module scope, every evidence class MUST be counted separately, every published identifier MUST still resolve at HEAD, and every CI probe MUST stay bounded. A drift in any of these MUST be refused, and none of these checks MUST be treated as qualifying an implementation, approving an architecture or measuring a runtime.

### OAIF2-106

Every tracked artifact MUST carry exactly one status in the normative classification register, every row of that register MUST be derivable from inputs this repository itself tracks, and a classification that lags the tracked set MUST be refused by a check. No row of that register MAY be presented as a review, an approval or an admission, and a pending owner decision recorded in a row's basis MUST survive a regeneration.


A conformance claim is a claim against this register. An implementation making one MUST name the identifiers it meets, the evidence for each, and the identifiers it does not; naming no exclusion is itself a claim that needs evidence. This register does not make any implementation conformant, and no tool in this repository evaluates a claim made against it.
