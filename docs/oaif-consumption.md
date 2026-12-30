# OAIF release consumption

## Current authority boundaries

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

## Historical consumer pin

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
committed payload and record instead of writing them.

Measured on this checkout at this revision — the verbatim `oaif contract` rendering plus the
corpus scorer's own figures, a reading of the tree, not a standing claim:

```text
OAIF crosscheck: PASS
  artifacts       145/145 verified
  canonicalised   100 document(s), 0 refused, 15 non-documents, 1 schema carrier(s) read, 2 edition-6 payload route document(s)
  structural      19/19 valid
  semantic        19/19 clean
  conformance     35 vectors: 22 accepted, 13 refused, 0 failures
```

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

The read dialect is bounded JSON: 1 MiB per source document (`source_bytes` 1,048,576), 48 nesting
levels (`json_depth`), 50,000 counted nodes (`json_nodes`), duplicate keys refused, structural
integer tokens rejected, non-ASCII UTF-8 preserved rather than escaped, and array order significant.
Canonicalisation sorts object keys by code point, emits compact separators, and digests bytes with no
trailing newline. Domain numbers are exact canonical strings: nothing is coerced to a float, no
default is inferred, and unsupported input is refused before it reaches a consumer. These are local
representation and resource limits; they state no OAIF protocol, transport or hardware claim.

## Historical consumer authority boundary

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
