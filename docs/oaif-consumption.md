# OAIF release consumption

## Normative interface baseline (measured 2027-01-01)

OAIF **7.0.0** is the normative interface authority for this estate. The owner's directive of
2027-01-01 is carried verbatim in
[release-identity-2026-12-25.json](governance/release-identity-2026-12-25.json) under
`declared_version_re_measured_2027-01-01.authority`: "7.0.0 is the first official production baseline
for the estate, with OAIF 7.0.0 as the sole normative interface authority." The directive states the
requirement; every value below was then read from this tree or printed by a command on this checkout.
The sections that follow this one describe the Edition 2.0.0 and Edition 6.0.0 surfaces and are
retained as the dated record of those readings, not as the current baseline.

### What the baseline is pinned to

| Field | Measured value | Evidence |
| --- | --- | --- |
| pinned release | `7.0.0` (`ReleasePin`, whose `tag` property renders `v7.0.0`) | `src/engineering/integration/oaif_native.py:30-34` |
| pinned commit | `1afe750752a7501aa4808703b4e66c90703f5c52` | `src/engineering/integration/oaif_native.py:33` |
| pinned tree | `07983564aec0d049e909a1e5623234d87ad20be1` | `src/engineering/integration/oaif_native.py:34` |
| tag, remote | `v7.0.0` resolves to that commit as a commit object, not an annotated tag | `gh api repos/zarc-labs/OAIF/git/ref/tags/v7.0.0` |
| tag, local clone | same commit and same tree; `VERSION` at that tag reads `7.0.0` | `git rev-parse v7.0.0`, `git rev-parse 'v7.0.0^{tree}'`, `git show v7.0.0:VERSION` in the sibling OAIF checkout |
| release control | `release.json` declares publication `authorized` with 65 artifact entries and `evidence.traceability` at 94 rules and 459 cases | `git show v7.0.0:release.json` in the sibling OAIF checkout |
| admitted grammar | exactly ten format constants `oaif.<name>/1`: `semantic-library`, `timing-domains`, `typed-composition`, `interaction-contract`, `representation-mappings`, `value-document`, `measurement-document`, `domain-catalog`, `module-set`, `engineering-package` | the `format` const of each blob in `src/engineering/integration/oaif_schema_bundle.py:3`, matched at `src/engineering/integration/oaif_admission.py:52-53` |
| schema authority | ten SHA-256 digests, verified before any schema byte is admitted | `src/engineering/integration/oaif_admission.py:19-30` and `:33-41` |
| corpus authority | 27 digest-verified portable case and example files, re-hashed on every read | `src/engineering/integration/oaif_corpus_bundle.py:8` and `:38`; refusal at `src/engineering/integration/oaif_corpus.py:153-154` |
| command surface | `oaif authority`, `oaif contract`, `oaif native-admit` | `src/engineering/tooling/catalog.py:30-33` |

### Commands, and what they printed here

```sh
python -m engineering oaif authority          # frozen schema authority at the pinned release
python -m engineering oaif contract           # the released portable cases, native consumer
python -m engineering oaif native-admit DOC   # one document's admission verdict; executes nothing
```

Verbatim output on this checkout at this revision, with the release-candidate interpreter — a reading
of this tree, not a standing claim:

```text
PASS: OAIF 7.0.0 at 1afe750752a7501aa4808703b4e66c90703f5c52, 10 verified schemas
PASS: 459/459 portable cases; portable contract cases only; no runtime qualification or product acceptance
{"commit": "1afe750752a7501aa4808703b4e66c90703f5c52", "outcome": "ADMIT", "release": "7.0.0", "scope": "document admission only; no product acceptance", "sourceSha256": "5dc908c4bf60cfc967883dd392d46f84f40d5962de9401d6dd438e2e40fb5f4c"}
```

The third line is `oaif native-admit` on one released example document, taken from the vendored corpus
bundle rather than the checkout, and it reports an admission verdict for those bytes only.

All three fail closed: `oaif contract` returns non-zero unless its report says PASS
(`src/engineering/tooling/verification/check_oaif_contract.py:146`), `oaif authority` exits 1 on any
refusal to load the pinned bytes
(`src/engineering/tooling/verification/check_oaif_authority.py:28`), and `oaif native-admit` returns 1 on
any outcome other than `ADMIT` and exits 2 when admission is unavailable
(`src/engineering/tooling/verification/oaif_native_admit.py:23`, `:27`). Neither of the first two reaches
the network or a sibling checkout — the bytes come from the vendored bundle — and `native-admit` reads
only the document path it is handed, plus whatever `--library` and `--timing` contexts the caller names.

`python -m engineering oaif contract --oaif DIR --studio DIR` is the second-implementation leg: it
re-runs the same released cases through the Studio JavaScript core and refuses a checkout whose HEAD
does not equal the pin (`src/engineering/tooling/verification/check_oaif_contract.py:88-89`). That leg
is **NOT RUN** here. Measured on this machine the OAIF sibling sits at `e206808de3033e13785df4a10436d09083c9b1a8`,
one commit past the pinned `1afe7507…`, and the leg refused with `OAIF checkout differs from the native
release authority`. The `459/459` figure above is ZARC's own consumer scoring the released case list; it
is not an independent-implementation result and no cross-implementation agreement is claimed.

### What the baseline does not claim

Upstream's own release record carries the limits, and this file repeats them rather than softening them:
`independentImplementation` is `NOT RUN; owner waived independent evidence for this contract-only
publication`, `consumerAcceptance` is `NOT CLAIMED; NOT RUN`, and `releaseScope` marks
`consumerInteroperability`, `physicalQualification` and `runtimeRealization` as `not-claimed`. Nothing
in this section is a conformance, certification, production-readiness, functional-safety, hardware or
product-acceptance claim; requirements evidence in this estate remains `DRAFT` / `NOT RUN`, product
acceptance remains `NOT RUN`, and conformance remains **C0** — no level above C0 is asserted anywhere in
this file. The consumer-review guard that would carry an acceptance verdict
(`src/engineering/tooling/verification/check_oaif_consumer_review.py:274`, `:285`: a numeric result whose
`acceptance` is not `NOT RUN`, or whose `normative_admission` is not false, is refused) needs provisioned
OAIF and Studio roots and exits 2 without them, so it was **NOT RUN** for this correction. The two PASS
lines above are the checks they name and nothing wider.

Three namespaces share digits and must not be unified. `7.0.0` in this section is the **OAIF release**
identity pinned at `src/engineering/integration/oaif_native.py:32`; ZARC's own product version and the
requirements revision `3.0.0` are separate axes with their own records. `oaif/3.0.0`, `oaif/6.0.0`,
`oaif-canonical-json/1` and the ten `oaif.<name>/1` constants are interface and profile format
identifiers on a fourth axis. None of them names a release of this product.

### What is superseded and what is still wired in

The Edition 6.0.0 and Edition 2.0.0 surfaces below are retained at this revision, not retired:
`src/engineering/integration/oaif/` — whose `contract/VERSION` reads `6.0.0` and whose
`src/engineering/integration/oaif/authority.py:63` still defines the bundle format `oaif/6.0.0` — the
`edition6_*` modules beside it, and the vendored corpora `docs/upstream/oaif-2.0.0/` and
`docs/upstream/oaif-6.0.0/`. They are historical candidate and evidence paths. They are not alternate
execution paths of the normative interface, and nothing in the sections below authorizes them as such.
Counted with `grep -rl "engineering[.]integration[.]oaif[.]" tests/ | wc -l`, 48 test files import that
package at this revision, and registers across `docs/governance/` cite its record; removing the surfaces
would remove evidence and break those wires, so the disposition — retire, freeze as evidence, or
re-admit against 7.0.0 — is an **open owner decision**, recorded here as open rather than assumed
settled. No decision, approval or reviewer is claimed by this section.

## Current authority boundaries

**2027-01-01.** The four paragraphs under this heading, and the `## Historical consumer pin` /
`## Historical consumer commands` sections further down, were written 2026-12-27 and corrected
2026-12-28 against a tree that had no 7.0.0 pin. Read them as the dated record of that state: their
"two distinct consumers" and "exactly one OAIF edition" framings, and the command names in the
Historical section, no longer describe the baseline above. The measurements inside them are not
restated as current, and nothing is deleted here because they are evidence of what was measured then.

ZARC has two distinct consumers. The edition 6 candidate uses
`engineering.integration.oaif.edition6_candidate` and the exact specification and verifier
revisions recorded in that module. Its Genesis campaign requires the separately provisioned
pinned checkouts. The candidate is not an authorized product cutover or a published release.

The historical offline consumer below retains its own `authority.json` and vendored
corpus. Its release label, interface format and canonicalisation profile refer to that
historical consumer's version axes. They do not describe the edition 6 bundle format
`oaif/6.0.0`. Use the Genesis demonstration commands at the end for edition 6.

Provenance: DELEGATED_AGENT_IMPLEMENTATION_2026-12-27. No independent reviewer, approval, product
acceptance or qualification is recorded here.

ZARC consumes exactly one OAIF edition, offline. [`authority.json`](../src/engineering/integration/oaif/authority.json)
is the only statement of what that edition is and which bytes belong to it;
`engineering.integration.oaif` is the only package that reads those bytes. There is no second pin,
no fallback dialect and no compatibility shim: when the authority record and the tree disagree the
consumer refuses instead of choosing one of them.

### Correction (2026-12-28, Z-WP15)

The paragraph above was written before the Edition 6 candidate layer landed. Read at this revision,
its second clause is no longer true and its "no second pin" clause needs one qualification. Measured
by reading the tree, not by running a check:

| Reader outside `engineering.integration.oaif` | What it opens | Evidence |
| --- | --- | --- |
| `engineering.tooling.verification.oaif6_corpus_census` | the record and the executed corpus bytes, re-derived by reading the documents | `src/engineering/tooling/verification/oaif6_corpus_census.py:50`, `:72`, `:91`, `:457` |
| `engineering.tooling.verification.oaif6_vendor` | the committed payload and record, to re-derive them from the pinned upstream commit; `--check` compares instead of writing | `src/engineering/tooling/verification/oaif6_vendor.py:126` |
| `engineering.tooling.publication.check_terminology` | the record and the corpus directory, as terminology evidence | `src/engineering/tooling/publication/check_terminology.py:48`, `:49`, `:838` |
| `engineering.simulation.virtual_lab_surface` | one Edition 6 corpus document, `contract/edition6/genesis-zonal.json`, declared as a read surface | `src/engineering/simulation/virtual_lab_surface.py:63`, `:82`, `:429` |
| `engineering.platform.sdv_classes` | the *documented* mirror prose `docs/upstream/oaif-6.0.0/specification/core.md`, re-hashed against the record's digest before a number is taken from it | `src/engineering/platform/sdv_classes.py:273-284` |
| `engineering.integration.oaif.edition6_candidate` | the record itself, to compare its own typed pin copies against it | `src/engineering/integration/oaif/edition6_candidate.py:136` |

So the authority object and the offline consumer's verdict live in `engineering.integration.oaif`, and
`authority.json` remains the single statement of which bytes belong to the pinned release. What is not
true is exclusivity of access: four packages outside it read the record or the bytes it pins, and the
candidate module `edition6_candidate.py` carries a typed second copy of the
specification and verifier identities at `:32-35`. That copy is checkable rather than authoritative —
`authority_pin_findings` compares every line of the table against the record and returns a finding on
drift, and the module's own docstring states the rule: two copies of a pin are acceptable when one is
checked against the other, not when they are free to disagree
(`src/engineering/integration/oaif/edition6_candidate.py:146-149`). What the paragraph still holds is
the fail-closed half: there is no fallback dialect and no compatibility shim, and where the record and
the tree disagree the consumer refuses.

The Edition 6 candidate modules this revision added — the interop ledger, the responsibility map, the
data projection and the studio bridge on the local-exchange side — are described in the
[candidate surface guide](governance/oaif6-candidate-surface-guide-2026-12-28.md), which also records
that they are installed but not qualified. This file remains the statement of the pins and of the
historical corpus, and nothing in that guide changes them.

### Correction (2027-01-01, interface presentation)

The correction above is left standing and its table was re-checked against the tree on 2027-01-01: the
modules named still read the bytes named, and each cited line still carries content the citation-integrity
gate accepts. One pointer is now imprecise rather than wrong — `check_terminology.py:48` lands on the
closing brace of the `VENDOR_INDEXES` map, while the two values that row describes are the record and
corpus paths at `src/engineering/tooling/publication/check_terminology.py:52-53`. That is recorded here as
a pointer-accuracy finding and the 2026-12-28 row is left as written, because rewriting a dated table
would falsify the reading it records. What the correction cannot carry is the word "current". Measured by
reading the tree and by the two commands quoted under the baseline heading:

- A **third** pin now exists and it is the normative one: `src/engineering/integration/oaif_native.py:30-34`
  pins OAIF `7.0.0` at commit `1afe750752a7501aa4808703b4e66c90703f5c52`, and its ten schema digests at
  `src/engineering/integration/oaif_admission.py:19-30` and its 27 corpus digests at
  `src/engineering/integration/oaif_corpus_bundle.py:8` are what `oaif authority` and `oaif contract`
  verify. The 2026-12-28 note counted "four packages outside it" reading the Edition 6 record; the
  native packages read their own vendored bytes, not that record, so the count is unchanged and the
  premise moved.
- The typed pin copies are no longer two. `src/engineering/integration/oaif/edition6_candidate.py:32`
  still carries the Edition 6 specification and verifier identities, and
  `src/engineering/integration/oaif/authority.py:63` still defines `EDITION6_BUNDLE_FORMAT` as
  `oaif/6.0.0`, but those are copies of a *superseded* candidate identity, checked against a record that
  is no longer the estate's interface authority. The rule the module states — two copies are acceptable
  when one is checked against the other — is unchanged; what changed is which pin is normative.
- The closing sentence above, "This file remains the statement of the pins and of the historical corpus",
  held on 2026-12-28 and does not hold now: this file is the statement of the historical pins, and the
  normative pin is stated in the first section of this file. The [candidate surface guide](governance/oaif6-candidate-surface-guide-2026-12-28.md)
  it points at likewise describes installed-and-unqualified candidate surfaces, not the baseline.

No dated conclusion above this one is rewritten or removed, and none of the superseded surfaces was
deleted: they remain wired into 48 test files that import `engineering.integration.oaif.` at this
revision, and their disposition is an open owner decision under the 2027-01-01 directive.

## Historical consumer pin

The table below is the Edition 6 record, retained as history. It is **not** the normative pin; see the
baseline section at the head of this file. Its four edition identities stay distinct from the OAIF 7.0.0
release identity and from ZARC's own product version.

| Field | Value |
| --- | --- |
| release | `6.0.0` |
| interface format | `oaif/3.0.0` |
| canonicalisation profile | `oaif-canonical-json/1` at profile version `4.0.0` |
| upstream candidate version | `5.0.0` (upstream's own `governance/release-gates.json`, blob `8bf391b8e4` at all three of `f449a242`, `8db91c4f` and `154a7585`) |
| upstream source | `zarc-labs/OAIF` at `154a75858` (full SHA, tree and per-file digests in `authority.json`) |
| record status | `CANDIDATE_INTEGRATION` |
| vendored payload | `src/engineering/integration/oaif/contract/` — the release census in `authority.json` states 162 paths and 958,898 bytes; the record itself carries 145 file entries |
| normative-document mirror | `docs/upstream/oaif-6.0.0/`, integrity fixed by its `VENDOR-MANIFEST.json` |

The four edition identities are deliberately distinct and must not be unified. `6.0.0` is the
pinned release, `oaif/3.0.0` is the interface format the specification declares literally,
`4.0.0` is the canonicalisation profile version, and the `5.0.0` in upstream's own release-gates
record is that repository's *candidate* version, not this consumption's release. OAIF publishes a
Git tag `v6.0.0` at `b78f38651`, which is 23 commits behind the revision ZARC pins. Two pull
requests make up that distance, and both are measured rather than summarised: #508 tightened the
edition-6 JSON numeric bounds and operator guidance, and #509 resolved repository-review findings
in `SECURITY.md`, `specification/core.md`, `governance/README.md`, `governance/verification.md` and
four `.github` paths. Measured with `git diff --name-only 8db91c4f 154a7585`, 14 upstream paths
differ across those 23 commits, and exactly eight of them are paths this repository pins:
`edition6/bundle.schema.json`, `edition6/cases.json`, `edition6/result.schema.json`,
`edition6/INTEGRATION.md` and `edition6/LANGUAGE.md` from #508, plus `specification/core.md`,
`governance/README.md` and `governance/verification.md` from #509. The other six — `SECURITY.md`,
`.github/workflows/edition6.yml` and four `.github` configuration files — are not vendored, so they
move nothing here. `edition6/result-cases.json` was edited twice inside #508 but is byte-identical
between the two endpoints (blob `dcee4358`), and so are `edition6/release.json` (`3869a4c4`),
`edition6/provenance.json` (`f871db39`) and `edition6/example-leaves.json` (`d5a813ee`), so the
publication stays `blocked` with `independentReview`, `rights` and `owner` pending and the verifier
dependency stays `e3abfa19`.
So this consumption is of a pinned source revision that is later than the published tag,
not of the tag itself.

The upstream record's own state is carried through unchanged: normative admission `NOT_APPROVED`,
rights clearance `NOT_RECORDED`, release authorization `NOT_GRANTED`, independent review `NOT_RUN`,
consumer cutover `NOT_AUTHORIZED`, upstream status `CONTRACT_REVIEW_CANDIDATE`. Nothing in this
repository changes those values, and no command here prints a conformance claim — the crosscheck
report's `conformance_claim` is `NONE`.

## Historical consumer commands

**Correction (2027-01-01) — the command names.** The four command lines below were true at the
revision that wrote them and are not true at this one. `oaif contract` and `oaif authority` are still
registered names (`src/engineering/tooling/catalog.py:32-33`), but at this revision they dispatch to the
native OAIF 7.0.0 checkers, not to this Edition 6 record: `oaif contract` runs
`native_contract_report` (`src/engineering/integration/oaif_corpus.py:158`), and their output is the two
lines quoted under the baseline heading above. The Edition 6 crosscheck module is still present and
still green — `src/engineering/integration/oaif/crosscheck.py:100` — but no registered command invokes
it, so it is reached through the package directly. Nothing below is withdrawn: the figures were
re-measured on 2027-01-01 by the module route and reproduced, and they describe the historical consumer
only.

From the Edition 6 record, the report is reproduced by:

```sh
PYTHONPATH=src python -c "from engineering.integration.oaif.crosscheck import crosscheck, render; print(render(crosscheck()))"
PYTHONPATH=src python -c "from engineering.integration.oaif.conformance import run_corpus; r=run_corpus(); print(r['vectors'], r['accept'], r['refuse'], r['conformance_claim'])"
```

Both read only installed package data — neither reaches the network, a sibling checkout or another OAIF
revision — and the second prints `35 22 13` with `conformance_claim` `NONE`.

### The 2026-12-27 command block (retained)

From a source checkout, with `PYTHONPATH=src` (or the installed `zarc` entry point):

```sh
python -m engineering oaif contract              # cross-check the pinned release
python -m engineering oaif contract --json       # same report, machine-readable
python -m engineering oaif authority             # the authority record and its verification state
python -m engineering oaif authority --json
```

Both commands exit non-zero unless their report says `PASS`, and both read only installed package
data — neither reaches the network, a sibling checkout or another OAIF revision.

`oaif contract` runs three independent legs rather than trusting an upstream verdict: the corpus
bytes are re-hashed against the digests in the record, every vendored example is structurally
validated against the schema that ships beside it, and the interface semantics the vendored
`model.py` restates are re-derived. The vendored bytes themselves are re-derived from the upstream
commit by `python -m engineering.tooling.verification.oaif6_vendor --check`, which compares the
committed payload and record instead of writing them. Measured again 2027-01-01 as
`python -m engineering verification oaif6-vendor --check`, which prints `oaif-6.0.0 vendor is current`
and exits 0.

Measured on this checkout at *that* revision — the then-verbatim `oaif contract` rendering plus the
corpus scorer's own figures, a reading of the tree, not a standing claim:

```text
OAIF crosscheck: PASS
  artifacts       145/145 verified
  canonicalised   100 document(s), 0 refused, 15 non-documents, 1 schema carrier(s) read, 2 edition-6 payload route document(s)
  structural      19/19 valid
  semantic        19/19 clean
  conformance     35 vectors: 22 accepted, 13 refused, 0 failures
```

Re-measured 2027-01-01 through the module routes quoted above. Every figure reproduces — 145/145
artifacts verified, 100 canonicalised documents with 0 refusals, 15 non-documents, 1 schema carrier,
2 payload-route documents, 19/19 structural, 19/19 semantic, and 35 vectors splitting 22 accepted /
13 refused with no failures — and the report's own `conformance_claim` field is `NONE`. The rendering
differs in shape, not in numbers: `render` at this revision prints the record path, the upstream
commit, the release line `6.0.0 (interface oaif/3.0.0, profile oaif-canonical-json/1@4.0.0)`, the
upstream status and a `consumer cutover=NOT_AUTHORIZED admission=NOT_APPROVED rights=NOT_RECORDED`
line, and it does not print the `conformance` row — that tally comes from `run_corpus`, quoted
separately above. The block is kept in its 2026-12-27 form as the record of what that revision printed.

The 118 executed paths split four ways: 100 canonicalise to a digest, 15 are not OAIF documents at
all (3 extensionless licence/meta files, 6 `*.md`, 6 JSON arrays that are published case lists), 1
is `edition6/bundle.schema.json`, and 2 are the edition-6 example payload documents
(`edition6/typed.json`, `edition6/links.json`). The schema path is a JSON Schema carrier whose
numeric bounds upstream's #508 wrote as IEEE-754 numbers — a token form the instance-document rule
of `specification/core.md` section 2 forbids, and one no other carrier in the corpus uses. It is read
through the carrier route in `authority.schema_carrier`, its parsed tree still refuses to
canonicalise, and the report names the refusal it overrode, so the admission is a visible row rather
than a skipped file. The two example documents join at 6.0.0 because the vendored
`edition6/cases.json` names them in its `example` fields; `edition6/LANGUAGE.md` states finite
float64 as legitimate Edition 6 *payload* data (the `twin/0/{measured,simulated,tolerance}` fields
carry `42.25` and `1.5`), which the instance-document ban likewise refuses, so they are read on the
narrow payload route in `authority.edition6_payload_document` — reachable only for a path the case
list names, and they hold no canonical digest either. The route set is derived from the pinned
bytes, not typed in: `authority.edition6_case_examples` reads `edition6/cases.json`.

## Reading the vendored mirror

`docs/upstream/oaif-6.0.0/` mirrors upstream prose at the pinned commit and nothing else from that
release, so twenty inline links inside it name an edition-6 payload that this repository carries in the
executed corpus instead. Those bytes are present; they are in the other home. Twenty inline links, their
targets and the two dispositions are enumerated per line in the
[vendored link navigation record](governance/oaif6-vendored-link-navigation-2026-12-30.md), which
`tests/test_oaif6_vendor_navigation.py` re-derives from the tree on every run, so the table cannot drift
away from the mirror it describes.

## Input policy

These figures are the historical Edition 6 consumer's read dialect, taken from its own record; they are
not restated as the OAIF 7.0.0 baseline's limits, which are measured separately below.

The read dialect is bounded JSON: 1 MiB per source document (`source_bytes` 1,048,576), 48 nesting
levels (`json_depth`), 50,000 counted nodes (`json_nodes`), duplicate keys refused, structural
integer tokens rejected, non-ASCII UTF-8 preserved rather than escaped, and array order significant.
Canonicalisation sorts object keys by code point, emits compact separators, and digests bytes with no
trailing newline. Domain numbers are exact canonical strings: nothing is coerced to a float, no
default is inferred, and unsupported input is refused before it reaches a consumer. These are local
representation and resource limits; they state no OAIF protocol, transport or hardware claim.

Measured 2027-01-01 on the native path, for comparison rather than substitution: `decode_document`
refuses duplicate keys, non-finite tokens and unpaired surrogates, keeps fractional and exponent tokens
as `Decimal` instead of coercing them, and states at `src/engineering/integration/oaif_native.py:82-83`
that host number and nesting limits apply — no byte, depth or node ceiling of its own is declared in that
module, and none is claimed here. Admission then runs only against the ten digest-pinned schemas
(`src/engineering/integration/oaif_admission.py:33-41`), and an unrecognised `format` is refused rather
than routed to a fallback.

## Historical consumer authority boundary

"This package" below is `engineering.integration.oaif`, the Edition 6 historical consumer — not the
7.0.0 baseline. The same boundary is upstream's own at 7.0.0 as well: its release record marks
`runtimeRealization`, `consumerInteroperability` and `physicalQualification` `not-claimed`, so nothing on
either side of the pair implements a runtime or a transport.

This package validates declarations, canonicalises documents, scores the published vector corpus and
resolves declarative bindings. The scope sentence below is not this repository's own judgement: it is
the vendored edition-scope record `contract/governance/edition5-scope.json`, which carries
`edition: "5.0.0"` and lists `runtime engines, middleware, drivers and deployment infrastructure`,
`production SDKs and generated implementation packages` and `hardware, performance, safety and product
qualification` under `out_of_scope`; the pinned release's own
`docs/upstream/oaif-6.0.0/governance/contract-only-scope.md` repeats the same boundary under *External
realization responsibilities* and adds that OAIF "must not infer external interoperability, native
support or qualification from a local schema pass or reference validator run". Edition 5.0.0 is that
record's edition identity, not this consumption's release — see the pin table above. Nothing here
therefore implements a transport, negotiates a session, executes an interaction, or
overrides ZARC's own platform authority. Existing ZARC requirements, architecture, engineering
services and platform policies remain authoritative for their admitted uses; consuming a contract
offline is not a cutover, and the [controlled transition](https://github.com/zarc-labs/ZARC/issues/1231)
still requires rights clearance, verified consumer compatibility and rollback before any duplicate
authoring authority is retired.

## Genesis demonstration edition (2026-12-28)

The Genesis demonstration uses the exact OAIF 6.0.0 candidate from OAIF main, not an edition-five declaration or a relabelled document. Its separate upstream verifier is pinned to the corresponding OAIF-verification main revision. Both exact commit and tree identities and the Genesis declaration's Git blob are checked by `engineering.integration.oaif.edition6_candidate.CandidateEnvironment.admit_genesis`. The edition-five inventory above remains the existing historical consumer surface and does not authorize or participate in the Genesis demonstration. Formal estate-wide authority retirement remains a controlled change; the candidate manifest still has pending publication, rights and review decisions.

From the ZARC checkout, with the two exact main-derived checkouts provisioned separately and the verifier dependencies installed:

```sh
PYTHONPATH=src python simulation/oaif6_genesis_main.py --specification-dir /path/to/OAIF/edition6 --verifier-dir /path/to/OAIF-verification/edition6 --interpreter /absolute/python
```

This path admits the exact six-node reference, checks all eight declared mapping boundaries, runs local typed peer and diagnostic socket exchanges, and checks host health replay. It uses synthetic caller-supplied values, not virtual ECU data or actual VSS/KUKSA/uProtocol transport. An actual hosted result is required; native Zephyr/Renode/QEMU execution and independent implementation remain separate. OAIF bundle/contract identities use the `sha256:` prefix; raw file and capture digests are hex and are not interchangeable. No release or product acceptance is inferred.

**Correction (2027-01-01) — the Genesis campaign.** The paragraphs above describe a campaign on the
Edition 6 candidate surface and are kept as written. Under the owner's 2027-01-01 directive that surface
is superseded: `simulation/oaif6_genesis_main.py` is present and importable at this revision, the
candidate module still pins `oaif/6.0.0` at `src/engineering/integration/oaif/edition6_candidate.py:36`,
and the campaign's documents are not the admitted grammar — none of the ten `oaif.<name>/1` constants of
the 7.0.0 baseline names them. This campaign was **NOT RUN** for this correction: it requires the two
separately provisioned pinned checkouts and the verifier dependencies, and the Genesis result is therefore
not asserted here in either direction. Running it, or not running it, changes nothing about which pin is
normative, and no product cutover, qualification or acceptance is claimed by this section.

## Provenance of the 2027-01-01 corrections

Provenance: DELEGATED_AGENT_INTERFACE_PRESENTATION_2027-01-01. The baseline section and the corrections
dated 2027-01-01 were written from the measurements named in them: the sibling OAIF clone's
tag objects and `release.json`, `gh api` against `zarc-labs/OAIF`, the pinned constants in
`src/engineering/integration/oaif_native.py`, and the output of the commands quoted. Earlier dated
statements in this file were left as written. No independent reviewer, approval, conformance result,
product acceptance or qualification is recorded here, and the OAIF repository was read only: no branch,
tag, release, issue or comment there was created, changed or deleted by this work.
