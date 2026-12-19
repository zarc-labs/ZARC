# Stakeholder engineering guide

## Begin with a question, not a protocol

Customer: What observable behavior is needed? What is unacceptable?
Architect: Which interface already exists? What constraints, dependencies, operating modes and evidence are required?
Supplier: Which exact revision and target mapping? What test evidence must be delivered?
Developer: What type and interaction is implemented? Which runtime is permitted?
Tester: Which positive, negative, boundary, lifecycle, timing and failure cases establish observable conformance?
Safety/security reviewer: Which assumptions, authority, failure and trust requirements need independent evidence?
AI tool: Which typed capabilities may be discovered, and which actions are actually authorized?

Work in an interface card or form in any tool, then export a single contract. Choose a reverse-domain identity you control, add a clear description, choose a property/operation/action/event/stream, describe types, select only relevant profiles, add the facets they require, validate, discuss the card, and freeze an exact digest/version through the governance process. Use a binding only when a specific implementation technology is selected. Reuse an existing rights-cleared definition rather than duplicating it.

## Reference commands

Run from the repository root with installed requirements:
- `python -m oaif validate FILE`: returns exit 0 only for a valid candidate contract; result contains canonical digest and profiles, plus external semantics status. Exit 2 on invalid source or schema/semantic error.
- `python -m oaif inspect FILE`: returns base-model review, external type names and unadmitted mandatory extension IDs; exit 2 for unknown mandatory semantics, and no external content validation.
- `python -m oaif composition GRAPH CONTRACT...`: checks exact contract pins, declared roles and required edges offline; exit 2 for incomplete required connections or invalid graph. No deployment authority.
- `python -m oaif normalize FILE`: deterministic JSON file representation.
- `python -m oaif card FILE`: Markdown view of contract identity, members, types, profiles and facets; not normative.
- `python -m oaif compare OLD NEW`: conservative declaration comparison; output status IDENTICAL, SAME_DECLARATION, DIFFERENT_ID or NOT_PROVEN, not a runtime qualification verdict.
- `python -m oaif value CONTRACT VALUE_FILE`: checks a portable review value against declared type/member, not actual runtime encoding.
- `python -m oaif binding CONTRACT BINDING`: checks candidate binding record structure and source coverage/digest, not actual target behavior; read the mapping disposition even on exit 0.
- `python -m oaif binding-catalog`: global target register summary; use --remaining for individual unimplemented targets and --require-complete to check the deliberately blocked qualification gate.
- `python -m oaif wire-plan CONTRACT MEMBER PROFILE`, wire-encode, wire-decode, wire-openapi: exact-pinned single-member executable review profiles. See [binding program](../bindings/README.md); no remote connection capability.
- `python -m oaif model-plan CONTRACT MEMBER PROFILE`, model-export, model-assess: exact restricted native-syntax model projections, not general native parser/toolchain validation.
- `python -m oaif payload-pack CONTRACT VALUE` / `payload-unpack CONTRACT ENVELOPE`: optional canonical UTF-8 review-value exchange; no mandatory wire encoding.
- `python -m oaif qualification-template TARGET` / `qualification-assess REPORT --artifact ID=PATH`: offline evidence collection for any catalog entry, never release approval.
- `python -m oaif native-plan CONTRACT MEMBER PROFILE`: exact native review-slice plan; exercise adapters through the test campaign.
- `python -m unittest discover -s tests -v`: mandatory cross-language, model and native API campaigns; provision native prerequisites listed in [the program](../bindings/README.md).

The CLI reports errors without tracebacks for expected invalid input; exit 0 for a successfully executed comparison includes NOT_PROVEN so check its status, not merely exit code. This is a minimal local authoring tool, not a generated SDK or deployment service.

## Packaging and tooling

Use UTF-8, consistent namespaces, QA-reviewed templates, a single canonical semantic model and reference digest. A spreadsheet view must preserve required/optional/null distinction and exact numbers as text; unrepresentable fields must reject or be explicitly displayed using a structured field, never dropped. A visual editor can show progressive panels (basic, engineering, integration, assurance) with profile-dependent requiredness. User-friendly errors should identify the exact field and why it matters. For localization, preserve stable machine identifiers; English descriptions are recommended for cross-company exchange and may be translated non-normatively. No proprietary tool or cloud is mandatory.

The included examples are synthetic authoring test inputs. Not genuine OEM interfaces, not industry-qualified mappings, no control access or deployment capability. Validating them establishes only the stated checker scope.

## Implementation and adoption roadmap

1. Independent review of the type model, reference checker and exact normalization; compare alternative existing technologies (IFEX, OMG IDL, Smithy, TypeSpec) through bounded prototypes.
2. Expand sample contracts and independently generated language validators; validate schema with external tools; produce compile-time native binding for a minimal property.
3. Build real mappings for VSS/IFEX, ARXML, Protobuf/OMG IDL, secure HTTP/event formats, ROS 2 and WIT with explicit loss reports; rights review every included artifact.
4. Implement qualified reference bindings and independent consumer/provider tests, including bounded binary/ABI, high-rate streams and stateful behavior.
5. Provide ZARC-Studio visual forms, catalog, comparison, scenario authoring, generated acceptance package and evidence import. Keep ZARC runtime independent of authoring tools.
6. Demonstrate smallest embedded, high-performance computer, disconnected IoT, robot simulation and AI tensor scenarios; measure against target-specific budgets.
7. Only then authorize exact normative release and approved downstream cutover; retain product rollback path. No migration shims for earlier OAIF contracts are required by the clean-sheet baseline.

## Usability acceptance targets (to be measured; not claims)

A new engineer understands core vocabulary in 15 minutes; creates a basic interface in under 5 minutes; reads a card in under 1 minute; finds a catalog entry in under 30 seconds; receives precise field-level validation feedback. Evaluate representative customers, suppliers, architects and test engineers, including accessibility, localization and offline usage. Zero mandatory commercial tooling and zero silently accepted loss of required semantics are design goals. Report measured results, sample sizes, conditions and improvement actions; use human-centered design guidance (ISO 9241-210) and applicable quality evaluation standards.
