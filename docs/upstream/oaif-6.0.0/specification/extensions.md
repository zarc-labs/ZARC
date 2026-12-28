# Extension admission

This document is the normative criteria `oaif/extensions.py` verifies a record against, and it is the
document `extensions/register.json` pins as its `criteria`. It is a specification of a decision
procedure, not a list of approvals: nothing in this file, in the register or in any record admits an
implementation, approves a publisher, qualifies a product, authorizes a use or stands in for a review
from outside this repository.

The question this framework decides is a single one: whether the semantics a named, versioned extension
declares are verifiable from repository content by a deterministic procedure a third party can repeat
without this checker. `specification/core.md` section 6 states the need for it, section 5 states that an
unknown required extension blocks admission while an informational extension never becomes a source of
policy truth, and mission section 12 states that an imported document must never automatically execute
arbitrary code or grant permissions.

## 1. What admission is, and the one scope it has

Admission in this framework is **mechanical admission of semantics only**. The single admitted scope is
`SEMANTICS_ONLY`; any other value a record declares is refused with `STATE_DISAGREES`. A verdict says
that the bytes behind one extension identity describe a decidable semantics, that the pinned artifacts
carrying that description are present and unaltered, and that the extension's own rules are exercised in
both directions by pinned vectors. It says nothing else, and section 11 lists what it never means.

Three documents carry a verdict and each has its own format identity, derived from the package version
rather than restated here: the **register** (`extensions/register.json`), one **record** per extension
identity under extensions/records/, and the emitted **decision**, **assessment** and **vector set**
views. A vector set is pinned content, not a verdict: it is the extension's own admitted cases.

## 2. The register

`extensions/register.json` carries exactly these twelve fields, and no others: `approval`,
`authorization`, `criteria`, `declines`, `description`, `extensions`, `format`, `independent_review`,
`namespaces`, `qualification`, `title`, `unsupported`. A field set that differs is refused with
`REGISTER_SHAPE`.

The three fixed non-claims are values the register must state verbatim, and the same three every record
states: `approval` is `NOT_ASSESSED`, `qualification` is `NOT_QUALIFIED`, `authorization` is
`NOT_IMPLIED`. The register additionally states `independent_review` as `NOT_RECORDED`. A register that
writes anything else in one of these four places is refused with `GRANT_CLAIM`, because a document whose
verdict a reader imports would then be carrying its own grant inside itself.

Each `extensions` row is an entry carrying exactly `canonical_sha256`, `id`, `path`, `refusals`,
`sha256`, `state`, `uri` and `version`. `sha256` is the digest of the record file's exact bytes,
`canonical_sha256` is the digest of its OAIF canonical JSON form, `uri` is the artifact identifier of
that path and `path` is a repository-relative POSIX path inside extensions/. The checker re-reads the
record, re-hashes it and re-canonicalises it on every run, so a row cannot outlive the bytes it names.

Each `namespaces` row carries `prefix`, `owner`, `policy` and `basis`. Two prefixes that sit inside one
another are refused with `REGISTER_SHAPE`, because one key would then have two owners and two admission
policies and the answer would depend on read order. Each `declines` row carries `id`, `kind`, `reason`
and at least one `codes` entry, and every code it names has to be a code this module declares; the
declines census is where a reader sees which classes of extension are refused by design rather than by
oversight.

`unsupported` is the handling policy for a document that names something unadmitted. `mandatory` is
`BLOCKED`, `code` is `UNSUPPORTED_REQUIRED_EXTENSION`, `informational` is `PRESERVED`, and
`never_read_as` names all five forbidden readings. Any other value in any of the four places is refused
with `REGISTER_SHAPE`: the policy is the honest outcome of an unknown obligation, and a register that
softened it would be a register that resolved unknown to success.

`criteria` is a pin on this document. It is the one pinned artifact that lives outside extensions/,
because the rules a verdict is measured against are the specification and not a private copy of them: a
register that pointed its criteria at a file under its own tree would be checking itself against a
document no reader of the specification ever opens. The path is fixed, the `uri`, `sha256` and optional
`size` are re-measured from those bytes, and the pinned version has to equal the version this build
declares, so a specification that moved without the register being re-derived cannot pass.

## 3. Records and pins

A record carries exactly twenty fields: `admission`, `approval`, `authorization`, `claims_no`,
`compatibility`, `dependencies`, `description`, `evidence`, `format`, `id`, `limitations`, `namespace`,
`qualification`, `rights`, `schema`, `semantics`, `specification`, `title`, `validation` and `version`.
Every one is required, so an omission is a refusal rather than a default: a record that says nothing
about rights, limitations or what it does not claim is not making a weaker claim, it is making an
incomplete one.

Four artifact-pin shapes appear in a record and in the register's `criteria`: `path`, `sha256`, `uri` and
`version`, with optional `size` and `media_type`. A pin is verified by re-hashing the bytes it names and
comparing the digest, the size and the identifier; the identifier of pinned content is the artifact
identifier of its repository path and nothing else, so a pin that names a different identifier for the
same bytes is refused rather than treated as an alias.

Pinned content lives inside the admitted tree. A path that is absolute, carries a Windows separator,
carries an empty or escaping segment, or whose first segment is not `extensions` is refused with
`ARTIFACT_ESCAPE`, and a pin whose file is absent is refused with `ARTIFACT_ABSENT`. The criteria pin of
section 2 is the single declared exception, and its replacement rule is stated there.

## 4. Closed vocabularies

Every state string this framework emits is a member of one of these sets. A record schema deliberately
does not enum-close them: the checker raises the named refusal for the one that disagrees, so a reader
sees which rule fired instead of a generic topology error, and so the normative list here, the census in
`oaif/extensions.py` and the probes in `tests/test_extensions.py` stay the three places one rule lives.

| Vocabulary | Values | Meaning |
| --- | --- | --- |
| record state | `ADMITTED` | every criterion this module checks holds for the bytes on disk |
| record state | `PROVISIONAL` | the criteria hold as far as this tree can measure them and a named external need is outstanding |
| record state | `REJECTED` | a declared refusal fires against the record |
| admission basis | `CRITERIA_SATISFIED` | the only basis paired with `ADMITTED` |
| admission basis | `EXTERNAL_NEED_OUTSTANDING` | the only basis paired with `PROVISIONAL` |
| admission basis | `CRITERIA_REFUSED` | the only basis paired with `REJECTED` |
| admission scope | `SEMANTICS_ONLY` | the only scope that exists here |
| namespace policy | `CANDIDATE_REFERENCE` | permits `ADMITTED` or `PROVISIONAL` |
| namespace policy | `ILLUSTRATIVE_REFUSAL` | permits `REJECTED` and nothing else |
| semantic kind | `UNIT_REGISTRY` | a closed table of dimensions and unit factors |
| semantic kind | `IDENTITY_REGISTRY` | a closed allocation of identifiers to owners |
| semantic kind | `CODING_TABLE` | a closed allocation of codes to meanings |
| semantic kind | `DERIVED_RULE` | a rule composing declared values into derived ones |
| decidable by | `ARITHMETIC` | decided over bounded integers, so no reader's rounding decides it |
| decidable by | `STRUCTURAL` | decided over declared shapes and set membership |
| validation mode | `JSON_SCHEMA_2020_12` | the only declarative validation interface admitted |
| compatibility rule | `EXACT_VERSION` | a named version must equal the admitted one |
| compatibility rule | `MAJOR_SERIES` | the same major is admissible |
| compatibility rule | `ADDITIVE_MINOR` | the same major and a minor at or above the admitted one |
| core precedence | `PRESERVED` | the only permitted value: the core and the profile keep binding |
| evidence kind | `ARTIFACT` | a pinned file this checker re-hashes |
| evidence kind | `TEST` | a `tests/<module>.py::<name>` pointer whose function exists in this checkout |
| evidence kind | `CLAUSE` | a committed `<path>:<line>` pointer whose quoted text is in that file |
| redistribution | `IN_TREE_TRANSCRIPTION` | the bytes in this tree are the content, authored here |
| redistribution | `EXTERNAL_SOURCE_PINNED` | external content with its edition pinned, and its provenance has to name that edition |
| redistribution | `EXTERNAL_SOURCE_UNVERIFIED` | external content whose rights, edition or provenance cannot be read from this tree |
| vector expectation | `ADMIT_PAYLOAD` | the pinned schema accepts this payload |
| vector expectation | `REFUSE_PAYLOAD` | the pinned schema refuses this payload |
| outstanding need | `RIGHTS_EDITION_PROVENANCE` | no readable rights or edition statement for the source |
| outstanding need | `INDEPENDENT_REVIEW` | no review from outside this repository is recorded |
| outstanding need | `EXTERNAL_EDITION_UNPINNABLE` | the edition cannot be pinned from content in this tree |
| outstanding need | `NAMESPACE_OWNERSHIP` | the namespace owner is not established |
| outstanding need | `VECTOR_COVERAGE` | the rule coverage the record claims is not complete |
| claims never | `APPROVAL`, `AUTHORIZATION`, `INDEPENDENT_REVIEW`, `QUALIFICATION` | the four every record must disclaim |
| claims never | `IMPLEMENTATION_CONFORMANCE`, `PRODUCTION_READINESS`, `RIGHTS_CLEARANCE` | the three further claims a record may disclaim |
| forbidden reading | `ADMITTED`, `APPROVED`, `IMPLEMENTED`, `QUALIFIED`, `SUPPORTED` | the five readings of an unadmitted mandatory extension this framework refuses |

`claims_no` must disclaim at least the four required claims; a record that disclaims less is refused with
`CLAIMS_INCOMPLETE`. A `REJECTED` record must carry the codes that fire against it, a `PROVISIONAL`
record must name the external need that keeps it out of admission, and an `ADMITTED` record must carry
neither, because an admitted record with an outstanding need is a record whose need was recorded and
whose state was then written anyway.

A version token in a pin, in a record or in a compatibility declaration has to be a concrete dotted
version. A token that names a set or a mood -- `latest`, `main`, `trunk`, `any`, `x`, `tbd`, `current`,
`snapshot`, `dev`, `head`, `master`, `unknown`, `unstable`, `auto`, an empty string -- is refused with
`VERSION_IMPRECISE`, because an immutable reference has to outlive the sentence that wrote it.

## 5. The check sequence

`admit()` runs the sequence below in this order and stops at the first rule that fires. The order is not
cosmetic: a record that names a loader is refused for naming a loader, before any of the arithmetic a
malformed document could make a fiction of. `diagnose()` runs the same sequence, collects every code it
can reach and stops at a blocking one.

0. Hazard scan of the record, then of its shape against `extensions/schemas/record.schema.json`.
1. **Format and field census**: the record's format identity and its twenty fields.
2. **Identity**: the key against the grammar `schemas/interface.schema.json` publishes, exactly one
   declaring namespace, that namespace's owner and policy, a concrete version, and a self-consistent
   state, basis, scope, outstanding list and refusals list.
3. **Claims**: the three fixed non-claims, the disclaimed set, and `independent_review` as `NOT_RECORDED`.
4. **Artifacts**: the specification and the schema pins re-hashed, the specification inside
   extensions/specifications/, the schema inside extensions/schemas/, the schema a valid Draft 2020-12
   document published under the identifier the pin names, and the record's own `validation.probe`
   accepted by that schema.
5. **Semantics**: a declared kind, a law stated as a concrete sentence, one to sixteen rules each decided
   by `ARITHMETIC` or `STRUCTURAL` with a unique id, the one declarative validation mode, and at least one
   stated limitation up to sixteen.
6. **Rights**: an SPDX-shaped licence expression that is not `NOASSERTION` or `NONE`, a declared
   redistribution class, a concrete provenance statement, an `EXTERNAL_SOURCE_PINNED` source naming the
   edition it is pinned from, and an `EXTERNAL_SOURCE_UNVERIFIED` source carrying the outstanding need.
7. **Compatibility**: one declared rule from the closed set, `core_precedence` preserved, a sorted
   duplicate-free set of member names the extension adds, an upgrade note and any breaking versions with
   their effects.
8. **Dependencies**: each declared dependency listed in the register, byte-identical to the register's
   pin, and `ADMITTED`; then the graph walked for a cycle or a chain longer than twelve.
9. **Vectors**: the pinned set re-run against the pinned schema, every declared rule exercised as both an
   admitted payload and a matched near-miss, and every declared expectation matching the deterministic
   result.
10. **Evidence**: at least one and at most sixty-four rows, each resolving against this tree by its kind.

## 6. Hazards, which are checked before anything else

A record is a description of semantics. A description that carries an action is not that description any
more, so four shapes are refused outright rather than sandboxed, deferred to a runtime, or "loaded
carefully":

* a key that names an operation -- anything in the closed action-key set, compared with case and
  separators removed so `entry_point`, `entryPoint` and `ENTRYPOINT` are one shape -- is
  `EXECUTABLE_REFERENCE`;
* a string carrying a retrieval scheme, an executable file name or a call shape is `EXECUTABLE_REFERENCE`
  or `REMOTE_RETRIEVAL`;
* a claim-shaped key whose value asserts a grant rather than stating its absence is `GRANT_CLAIM`;
* a validation mode outside the one declarative interface is `VALIDATOR_NOT_DECLARATIVE`.

The single permitted `.py` shape inside an admitted document is a pointer to a test function that already
exists in this checkout, written `tests/<module>.py::test_<name>`. It names a proof rather than something
to run, and the evidence rule of section 5 independently demands the tests/ root, the `test_` prefix and
a definition of that function in that committed file. A path outside tests/ is never read as that shape
and is refused by the scan; a pointer that resolves to nothing is refused as unverifiable evidence.

Nothing in this module imports, evaluates, compiles, runs, retrieves or registers anything a document
names, and `tests/test_extensions.py` gates that claim against the module's own syntax tree rather than
trusting this sentence.

## 7. Refusal census

Every code this module can raise is listed here. A code that nothing exercises and a refusal that nothing
documents are both defects, and `tests/test_extensions.py` gates the census in both directions.

| Code | Fires when |
| --- | --- |
| `RECORD_SHAPE` | a record, pin or document is not the shape its schema and field census declare |
| `IDENTITY_NOT_NAMESPACED` | the key is outside the published grammar or its budget, or the published grammar itself moved |
| `NAMESPACE_UNDECLARED` | no register namespace claims the key, so its owner and policy are unknown |
| `NAMESPACE_POLICY_DISAGREES` | the record's state is one the claiming namespace's policy does not permit |
| `OWNER_DISAGREES` | the record restates a namespace prefix or an owner the register does not declare |
| `VERSION_IMPRECISE` | a version token names a set, a branch or a mood instead of a release |
| `IDENTITY_DUPLICATE` | one extension identity is listed twice, or two entries resolve to one record |
| `EXECUTABLE_REFERENCE` | a document names something this checker would be told to load, open or run |
| `REMOTE_RETRIEVAL` | a document carries a retrieval target, and this checker fetches nothing |
| `GRANT_CLAIM` | a field asserts an approval, qualification, certification or authorization |
| `VALIDATOR_NOT_DECLARATIVE` | the validation mode names code, a host tool or an adapter |
| `ARTIFACT_ESCAPE` | a pin names a path that leaves the admitted tree or is not a repository-relative POSIX path |
| `ARTIFACT_ABSENT` | a pinned file is not present, so the verdict rests on bytes nobody can read |
| `DIGEST_DISAGREES` | a pin's identifier, digest or size disagrees with the bytes, or a record no longer canonicalises to its row |
| `SCHEMA_UNCHECKABLE` | a schema is unreadable, is not a valid Draft 2020-12 document, claims an identity another file owns, or references something this checkout does not hold |
| `SPECIFICATION_ABSENT` | the specification pin points outside extensions/specifications/, so the public semantic specification is a name and not a document |
| `RULES_EMPTY` | no rule is declared, more than sixteen are, two share an id, or limitations exceed their bound |
| `SEMANTICS_NOT_DECIDABLE` | the semantic kind or a rule's decision procedure is outside the closed sets |
| `LIMITATIONS_EMPTY` | the record states no limitation, so it claims a completeness it has not shown |
| `CLAIMS_INCOMPLETE` | `claims_no` names an undeclared claim or omits a required disclaimant |
| `RIGHTS_UNNAMED` | the licence expression is malformed or names no licence, or a redistribution class is undeclared |
| `PROVENANCE_IMPRECISE` | an externally pinned source names no edition a reader can compare with the upstream document |
| `COMPATIBILITY_UNSTATED` | no compatibility rule is declared, or the added-member set is not a sorted census |
| `CORE_PRECEDENCE_OVERRIDE` | the record asserts that this extension changes what the core and the profile oblige |
| `DEPENDENCY_UNLISTED` | a dependency is not listed, or is listed but not `ADMITTED` |
| `DEPENDENCY_PIN_DISAGREES` | a dependency pin and the register's pin for the same identity name different bytes |
| `DEPENDENCY_CYCLE` | the dependency graph returns to an identity, so nothing is admitted at its base |
| `DEPENDENCY_DEPTH` | the graph is wider or deeper than the declared bound |
| `VECTOR_ABSENT` | the pinned vector set declares no case, or is not the shape its schema declares |
| `VECTOR_DISAGREES` | a case's declared expectation and the pinned schema's deterministic result are not one verdict |
| `RULE_UNDECLARED` | a vector case names a rule the record does not declare |
| `RULE_UNEXERCISED` | a declared rule lacks an admitted payload or a matched near-miss |
| `EVIDENCE_ABSENT` | the record cites no evidence, or more evidence rows than the bound |
| `EVIDENCE_UNVERIFIABLE` | an evidence pointer leaves the tree, names a test that is not defined, or quotes text that is not in the file it cites |
| `STATE_DISAGREES` | a state, basis, scope, outstanding need or refusal list contradicts the rules, or a register row and its record disagree |
| `REGISTER_SHAPE` | the register's fields, namespaces, declines or unsupported policy are not what this framework declares |
| `CRITERIA_DISAGREE` | the criteria pin points away from this document or pins a version this build does not declare |
| `RECORD_REFUSED` | the identity asked about is a record the register lists as refused |
| `UNLISTED_EXTENSION` | no register entry carries the identity, so nothing has been admitted for it |
| `IDENTITY_DISAGREES` | a document declares an artifact identifier other than the admitted record's |
| `PIN_DISAGREES` | a document pins bytes other than the ones the admitted record pins |
| `VERSION_INCOMPATIBLE` | the declared version is not admissible under the extension's own compatibility rule |
| `PAYLOAD_REFUSED` | the pinned schema refuses the payload a document carries for an admitted extension |
| `STATE_NOT_ADMITTED` | a `PROVISIONAL` or `REJECTED` row is being asked to carry a satisfied obligation |
| `DEPENDENCY_UNMET` | the closure of an admitted extension reaches a row that is not admitted |
| `INFORMATIONAL_UNADMITTED` | an informational payload under an unadmitted identity, preserved as data and satisfying nothing |

`UNSUPPORTED_REQUIRED_EXTENSION` is not in that census because it is not a defect in a record. It is the
contract-level refusal `oaif/contract.py` and `python -m oaif.extensions --assess` report when a document
names a mandatory extension the register does not admit, and it is the value the register's
`unsupported.code` declares.

## 8. Assessing a document

`assess()` reads one interface document's `required_extensions` and `extensions` maps and records what
each declaration amounts to. A mandatory identity that is unlisted, refused, provisional, pinned to other
bytes, pinned to a different identifier, incompatible under its own rule, dependent on something
unadmitted, or carrying a payload its admitted schema refuses is recorded as **blocked**, with the code
and the detail beside it, and the command exits non-zero. An informational payload under an unadmitted
identity is **preserved**: recorded as data, changing no obligation, weakening nothing, and never read as
a source of policy truth. `obligation_change` is `NONE` in every view this module emits, because no
declaration in a document changes what this specification obliges.

An outcome vocabulary that holds no value meaning implemented, supported, qualified or approved is the
point of the exercise. `unknown_mandatory_semantics` is `BLOCKED` or `NONE`, never a third thing, and the
five forbidden readings of section 2 are the five ways a reader is tempted to resolve an absence.

## 9. Dependency closure

`closure()` walks the declared dependencies of the extensions a composition names and refuses a request
that reaches two versions of one identity instead of silently keeping whichever one the walk met first.
A composition's own graph is `oaif/composition.py`'s; this is the extension half, and it is a walk over
declared pins rather than a resolution service. Nothing discovers an extension, and nothing registers one
over a network.

## 10. Commands

`python -m oaif.extensions` with no argument, or with `--check`, re-derives every verdict in the register
from the bytes in this tree and prints the decision set: every non-refused row is re-admitted through the
whole sequence above, every refused row is re-diagnosed and must still refuse with exactly the codes the
register lists, and the criteria document is re-hashed. `--summary` prints the census of what is listed,
what is declined and what none of it can ever mean. `--assess INTERFACE` decides one document's
declarations and exits non-zero when a mandatory semantics is blocked. `--admit KEY` or
`--admit KEY/VERSION` reports what admitting one identity would take: for a provisional row that is the
outstanding need named, not a verdict of admission. `--json` emits the canonical form. A refusal is the
result of this command, not a warning beside a result.

## 11. What admission does not mean

No value in any document this framework produces asserts any of the following, and a reader who takes one
of them from a verdict is reading something this file does not say:

* it is not an **approval** of an extension, a publisher or a specification; `approval` is
  `NOT_ASSESSED` everywhere;
* it is not an **authorization** to perform an operation or reach a vehicle; interface metadata never
  grants one, and `authorization` is `NOT_IMPLIED`;
* it is not a **qualification** of an implementation, a binding or a platform; `qualification` is
  `NOT_QUALIFIED`, `implementation_status` is `NOT_ASSESSED` and the conformance corpus and the binding
  catalog keep their own unqualified state;
* it is not an **independent review**; `independent_review` is `NOT_RECORDED` in the register and in every
  record, and the independent approval path `specification/core.md` section 6 lists as a registration
  need is recorded as an outstanding need rather than satisfied;
* it is not **deployment permission**, a release authorization, a rights clearance, a certification mark
  or a production-readiness statement;
* it is not a statement that an extension is **implemented**, **supported** or even **admitted** where the
  state says otherwise: an unadmitted mandatory extension stays
  `UNSUPPORTED_REQUIRED_EXTENSION`, which is a refusal, and the five forbidden readings of section 2 are
  the readings this framework refuses to permit.

The register lists mechanical decisions about extension semantics. It does not create an independent
review, legal clearance, implementation qualification or release authorization. Those decisions are
outside the OAIF contract repository.

## 12. What is outstanding here, and what would close it

No extension is `ADMITTED` by this contract candidate: `specification/core.md` section 3 states that no unit registry is admitted by OAIF
candidate and that the edition and code set of the external authority it names as a candidate are not
pinned here, and `specification/references.md` states that no full-text licensed standard is reproduced in
this repository. A `PROVISIONAL` row is therefore what a reader can verify today: the shape, the
arithmetic and the vectors are all in this tree and re-hashed on every run, while the rights statement and
the edition of the external source behind the symbols and the code space are not, and no review from
outside this repository is recorded for any of it.

Closing one row is a mechanical act with an external precondition. For the unit registry it is a readable
rights statement and a named edition for the source its symbols come from, recorded as
`EXTERNAL_SOURCE_PINNED` with a provenance sentence that names that edition, plus the independent approval
path the specification asks for. For the diagnostics coding table it is the same, and the edition has to be
one a reader can pin from a file. Only then may the outstanding list be emptied, the basis become
`CRITERIA_SATISFIED`, the state become `ADMITTED`, and a `DEPENDENCY_UNLISTED` refusal on an
unadmitted dependency become a declared pin that the checker accepts. Editing a state field without the
bytes that justify it does not admit anything: `--check` re-derives the verdict from the pinned artifacts
and refuses with `STATE_DISAGREES` when the two disagree.
