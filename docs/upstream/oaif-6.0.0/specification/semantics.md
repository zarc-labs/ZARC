# Semantic core

The key words MUST, MUST NOT and MAY in this document are to be read as described in
`specification/core.md`. This document states the semantics the candidate description
language attaches to the obligations of the core obligation register, and it states, obligation by
obligation, which of them are decidable from a declaration, which are declarative maps
over vocabulary that exists elsewhere in the specification, and which are out of reach of
any description language and MUST be reported as out of reach rather than approximated.
The reference tool that applies these rules is `oaif/semantics.py`; it reads declared
text and performs exact rational arithmetic. It imports no runtime, executes no target
code, opens no socket and loads no vendor package, and a pass here is a decidable
declaration, never a correct implementation.

## 1. Scope and method

Every semantic obligation is assigned exactly one of three homes, and the assignment is
enumerated by `oaif.semantics.SEMANTIC_ITEMS` by semantic topic:

* a core rule: a check the tool performs on declarations it already admits,
* a declarative rule: a closed map from a semantic state to the declaration syntax that
  carries it, so no obligation needs an invented field to be stated honestly, and
* declared out of reach: a named reason in `oaif.semantics.OUT_OF_REACH`. A specification
  MUST NOT record an out-of-reach obligation as satisfied by the existence of a schema
  field, a description string or a plan artifact.

Specialized semantics MUST live in the independently composable facets and profile
extensions that `specification/profiles.md` admits, never as new common-core fields.
Where an obligation concerns behavior of a running system, this document states what a
declaration may promise and MUST NOT let the checker infer the behavior from the promise.

## 2. Identity and naming

A namespace-qualified identifier MUST match the reverse-domain grammar of
`specification/core.md` section 2: at least three dot-separated segments, each starting
with a lowercase ASCII letter and holding only lowercase letters, digits and underscores,
bounded by 240 characters. The same grammar pins contract ids, pin ids and dependency
nodes; there is no second spelling of "identifier" in the core.

An interface identity is the pair (id, version); it names a declaration, not a process,
host or deployment. A declaration digest is the canonical SHA-256 of the declaration
bytes under `oaif.contract.canonical`. Equal versions with unequal digests are two
different declarations of one name, and a tool MUST NOT silently prefer either. A member
is addressable only as `<contract-id>:<member-token>` with the member token from the
`$defs/name` grammar of `schemas/interface.schema.json`; no per-field runtime handle
exists in this specification.

A component, binding or provenance source is named by a pin: exactly the fields `id`,
`version` and `sha256`, the first two per the grammars above, the third a lowercase
64-hex-digit digest. Partial pins MUST be refused and never repaired by defaulting.
`oaif/value.py` validates review-value binding references through this single pin
authority, so a pin cannot be valid in one artifact and malformed in another.

Service instance identity, vehicle, ECU and zone identity, and hardware/software
applicability evidence are out of reach: an instance is not a document, identity
assignment is an operator or OEM authority, and applicability is measured against a
device. A declaration MAY carry an applicability label with its exact pin, and any
"runs on X" claim in an artifact MUST cite a pinned source outside this repository or be
absent. The checker refuses a description that presents such a claim as verified here.

## 3. Evolution of interfaces and type systems

For two pinned declarations sharing one id, the tool computes a change list from a closed
vocabulary: `version_changed`; `member_added`, `member_removed`, `member_changed`; the
same triplet over named types, facets and profiles; and `other_changed` for any remaining
declared difference. Two different ids are not evolution; they are different interfaces.

A change list is classified as `IDENTICAL`, `VERSION_ONLY`, `ADDITIVE`, `SUBTRACTIVE` or
`MUTATIVE`, with subtraction taking precedence over addition so a release that removes a
member cannot be described as additive because it added another. A tool MUST NOT emit a
compatibility verdict from this class: compatibility is a question about a consumer's
runtime, and the closest statement a declaration supports is the change class itself.
Type-system evolution uses the same diff over the types section; a type that any member
or other type references changes the declarations that reference it, and the diff names
each one.

## 4. Numbers: units, fixed-point, scaling, rounding, exceptional values

A quantity declaration that carries a unit MUST pair it with an explicit inclusive range
bound of canonical integer, decimal or rational tokens; a unit without a bound advertises
a dimension whose limits the description never states. A unit code remains the lexical
UCUM-shaped token of `oaif.contract.check_unit`; nothing here claims dimensional
equivalence between distinct codes, which needs an admitted unit registry.

A member may inherit both unit and range from a named scalar without repeating them. A locally stated unit requires a local range and must match any inherited unit. A local range may narrow or equal the inherited bounds and must never widen them. These constraints apply equally to properties, events and streams.

Fixed-point representation is declared as a word width from 8, 16, 32 or 64 bits, an
explicit signedness, a positive exact rational scale, an exact rational offset and the
grid `physical = offset + scale * raw` over the two's-complement raw interval. Scale and
offset MUST be given as exact tokens; a decimal point or a fraction bar, never a binary
float, so the grid endpoints do not depend on host rounding. Quantising a physical value
MUST apply exactly one of the declared rounding modes `nearest_even`, `toward_zero`,
`toward_negative`, `toward_positive`, and out-of-grid results MUST apply exactly one of
the overflow policies `saturate`, `wrap` (modulo the word span) or `refuse`. A declaration
that omits a mode leaves the encoding undefined, and a binding MUST NOT fill the gap by
coercion. Every application of rounding, saturation or wrapping is a disclosed loss: the
returned flags name it, and a round-trip that hides one is a mapping defect.

The exceptional-value policy of the review representation is: nonfinite IEEE-style
patterns are refused, negative zero is refused (one zero per domain, so order
comparisons stay antisymmetric), and subnormals are admitted and decoded to their exact
rational value. Infinity and NaN have no review encoding, and a range bound already
names the exact extremum a domain reaches. `oaif/value.py` applies this single policy.

Scaling in the restricted model projections is the identity affine (scale 1, offset 0):
the physical interval written beside a raw interval MUST be its image under that affine
pair when projecting a DBC signal declaration. Any
other scaling pair needs an admitted mapping and is refused by the projections here.

## 5. Time: stamps and uncertainty

A timestamp written by this profile MUST be a UTC RFC 3339 instant with the `Z`
designator, at most nine fractional digits, bounded to 80 characters, and with calendar
fields validated including leap years. Local-offset stamps MUST be normalised by their
author before validation; the checker refuses them instead of normalising, because
normalisation needs a timezone database, which is an external authority this repository
does not pin. Leap-second stamps are outside the profile.

A clock reading MAY be paired with a positive integer nanosecond uncertainty radius, and
the pair denotes the closed interval [reading - bound, reading + bound] in exact
integers. A bound of zero is a claim of a perfect clock and MUST be refused: the timing
facet declares a clock domain and kind, never an accuracy. Which clock a runtime reads,
and whether it drifts, are binding questions outside this document.

## 6. Space, quality and provenance

A coordinate declaration names a non-empty, duplicate-free set of frame tokens from the
member-name grammar and a reference frame that is one of them. The interpretation of a
frame is the convention string the robotics facet carries; the core deliberately defines
no rotation convention, only that the reference frame exists among the declared ones.

Spatial transforms are admitted only as exact rationals. A rotation quaternion MUST have
squared norm exactly equal to one under rational arithmetic; a rotation matrix MUST
satisfy R times its transpose equal to the identity and determinant exactly +1. Tolerance
bands are refused at this layer, because choosing a tolerance is a binding or profile
decision, and a reflection is a different declaration than a rotation.

Quality is a closed ordinal: `DECLARED` (present and structurally validated), `CHECKED`
(passes the reference checks of this repository) and `CORROBORATED_BY_IN_REPO_TESTS`
(matched near-miss refusals exist in the committed suite). The ladder stops inside the
repository; a higher rung names independent assessment, and no artifact in this
repository may claim it. Provenance is a pin: a statement of where a declared artifact
came from is exactly an (id, version, sha256) triple of that artifact, never a bare name.

## 7. Validity, nullability, invalid and unavailable states

Data states map onto declaration syntax through one closed table
(`oaif.semantics.validity_forms`): presence is a value satisfying every declared bound;
absence is the nullable type kind carrying explicit null, which is distinct from omission
of an optional member; unknown is null with availability optional; invalid values are
refused by the checker (fail closed) and are representable in data only through a union
variant a profile names; unavailable is the outcome category of `oaif/outcome.py`, which
a declaration offers but never asserts as a current state; staleness requires the timing
facet's freshness bound and is not declarable without it. A description MUST NOT overload
null to mean more than one of absent, unknown or invalid.

## 8. Errors, outcomes, acceptance and completion

The outcome vocabulary is the twelve closed categories of `oaif/outcome.py`, with the
acceptance/completion phase split that module owns: an asynchronous operation or action
declares both phases, and the remaining categories are unphased. An error catalog is
member-scoped: each member's `errors` map names symbols from the member-token grammar,
and a symbol MUST NOT shadow an outcome category, because the two channels report
different things and an ambiguous name collapses them. Cancellation is a completion
phase category; whether a runtime honours a cancel within any bound is unwitnessed by a
description and MUST NOT be promised by the core. A handle for asynchronous work has no
identity in this language: the async declaration is the obligation, its observation is a
binding question.

## 9. Streams, subscriptions, backpressure, ownership and persistence

Stream continuity is ruled over the delivery facet only. Given the declared reliability,
ordering and deduplication enumerations, the strongest statement a declaration supports
is which losses would be visible if the facet were implemented (`continuity_ruling`); a
subscription is a transport relationship with no lifecycle state in the core, so
subscription lifecycle semantics are declared out of reach and a binding that models one
does so in its own mapping document.

Backpressure is ruled from the declared overflow policy: `reject` commits a bounded
consumer to refusing new samples, `drop_oldest` and `drop_newest` are disclosed drops,
and `block_bounded` is bounded blocking that MUST declare its positive queue depth; a
`block_bounded` overflow without a depth is refused rather than guessed. Resource
ownership and memory lifecycle (allocation, transfer, destruction) are out of reach: the
resource and compute facets bound budgets with positive integers, which is decidable, and
owning a live buffer is not.

State persistence and recovery are ruled from the state facet: a stateless declaration
persists nothing; `volatile` persistence MUST NOT promise `restore` or `reconcile`
recovery; `durable` persistence MUST name one of `reset`, `restore` or `reconcile`, and
the ruling reports exactly that combination. Whether a durable store survives a power
cycle is a runtime fact no description witnesses.

## 10. Dependencies, configuration and variants

Dependency edges between reverse-domain identifiers are decidable here: a graph with a
cycle or a self-edge cannot be instantiated in any order, and the topological ruling
names the leftover set as the contradiction. Configuration variants are identified by
the canonical key `<contract-id>@<version>` plus the sorted, duplicate-free profile name
list; declaration order of profiles is authorial and MUST NOT affect the key. A variant
whose id, version or profile tokens fall outside the shared grammars is refused.

## 11. Enforcement scope

The external verifier tests boolean admission, exact fixed-point grids, timestamps, rotation, quality, validity, dependency cycles and variant identity in tests/test_semantic_primitives.py. A standalone primitive check does not imply enforcement across every facet. Review error-symbol collisions, timestamp use and robotics frame membership separately when applying those rules to a complete declaration. The capability matrix lists the admitted contract topics.

## 12. Enforcement and interpretation

The primary review method for each obligation is in governance/enforcement.json. STRUCTURAL uses schema admission. SEMANTIC requires evaluation of declared relationships or repository evidence. MANUAL requires an explicit reviewer decision. EXTERNAL is conditional on a realization claim. OUT_OF_SCOPE excludes an obligation from this edition. A method identifies who or what can check the rule and carries no pass verdict.

For complete declarations, error-symbol collisions, timestamp placement in timing facets and robotics frame membership require manual review in addition to the primitive checks. Record their outcomes under the independent specification review. For OAIF2-084, use the direct declaration difference and evolution classifier on conformance/evolution-cases.json. The separate comparison status in the R7 cases does not substitute for this classification.
