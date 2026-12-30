# Vendored OAIF 6.0.0 link navigation

Stated at revision: dc5b26d8e9a997bdf25c745f9137cf188c9bacdc

Provenance: DELEGATED_AGENT_IMPLEMENTATION_2026-12-30. No reviewer, approver or review date is
recorded here; none was supplied. Nothing in this file edits, reformatting-licenses or restates a
digest of a vendored byte, and no upstream status is advanced by it.

## What this file is for

`docs/upstream/oaif-6.0.0/` holds the normative prose of OAIF release 6.0.0 exactly as the pinned
upstream commit carries it. The mirror is byte-pinned: `src/engineering/integration/oaif/authority.json`
records the digest of every mirrored path and `src/engineering/tooling/verification/oaif6_vendor.py`
is the only writer of those bytes, deriving them with `git show` from one immutable commit. Editing a
mirrored document to repair a link would therefore make the record describe bytes that no longer exist
at the revision it names, which is the failure the whole mechanism exists to prevent.

That leaves a real gap for a reader. Twenty inline Markdown links inside the mirror point at paths that
do not exist *inside the mirror*. Each of them is upstream's own prose doing what upstream prose does:
naming a sibling file in the release. The files are not missing from the release; they are in one of two
other places, and this table says which, per link, so a reader never has to guess.

The predicate, stated so it can be re-measured:

```
python -m unittest tests.test_oaif6_vendor_navigation -v
```

`tests/test_oaif6_vendor_navigation.py` scans every `docs/upstream/oaif-6.0.0/**/*.md` for an inline
Markdown link whose target is neither an absolute URL nor a same-document anchor, tries to resolve it
against the linking file's directory and against the mirror root, and requires the unresolved remainder
to equal this table exactly in both directions. A vendored document that gains a new dangling link fails;
so does a row in this table whose link no longer exists.

## The twenty links

| Mirror site | Link as written | Upstream path | Disposition | Where the bytes are |
| --- | --- | --- | --- | --- |
| `edition6/INTEGRATION.md:31` | `genesis-zonal.json` | `edition6/genesis-zonal.json` | executed corpus | [`src/engineering/integration/oaif/contract/edition6/genesis-zonal.json`](../../src/engineering/integration/oaif/contract/edition6/genesis-zonal.json) |
| `edition6/INTEGRATION.md:35` | `migrated-temperature.json` | `edition6/migrated-temperature.json` | not vendored | [`OAIF/blob/154a75858…/edition6/migrated-temperature.json`](https://github.com/zarc-labs/OAIF/blob/154a7585881b06a0e45547a9b7536eec277e62d3/edition6/migrated-temperature.json) |
| `edition6/INTEGRATION.md:35` | `../examples/temperature.json` | `examples/temperature.json` | executed corpus | [`src/engineering/integration/oaif/contract/examples/temperature.json`](../../src/engineering/integration/oaif/contract/examples/temperature.json) |
| `edition6/INTEGRATION.md:35` | `meanings.json` | `edition6/meanings.json` | not vendored | [`OAIF/blob/154a75858…/edition6/meanings.json`](https://github.com/zarc-labs/OAIF/blob/154a7585881b06a0e45547a9b7536eec277e62d3/edition6/meanings.json) |
| `edition6/README.md:5` | `speed.json` | `edition6/speed.json` | executed corpus | [`src/engineering/integration/oaif/contract/edition6/speed.json`](../../src/engineering/integration/oaif/contract/edition6/speed.json) |
| `edition6/README.md:5` | `vehicle.json` | `edition6/vehicle.json` | executed corpus | [`src/engineering/integration/oaif/contract/edition6/vehicle.json`](../../src/engineering/integration/oaif/contract/edition6/vehicle.json) |
| `edition6/README.md:5` | `perception.json` | `edition6/perception.json` | executed corpus | [`src/engineering/integration/oaif/contract/edition6/perception.json`](../../src/engineering/integration/oaif/contract/edition6/perception.json) |
| `edition6/README.md:5` | `work.json` | `edition6/work.json` | not vendored | [`OAIF/blob/154a75858…/edition6/work.json`](https://github.com/zarc-labs/OAIF/blob/154a7585881b06a0e45547a9b7536eec277e62d3/edition6/work.json) |
| `edition6/README.md:9` | `work.json` | `edition6/work.json` | not vendored | [`OAIF/blob/154a75858…/edition6/work.json`](https://github.com/zarc-labs/OAIF/blob/154a7585881b06a0e45547a9b7536eec277e62d3/edition6/work.json) |
| `edition6/README.md:13` | `bundle.schema.json` | `edition6/bundle.schema.json` | executed corpus | [`src/engineering/integration/oaif/contract/edition6/bundle.schema.json`](../../src/engineering/integration/oaif/contract/edition6/bundle.schema.json) |
| `edition6/README.md:13` | `typed.json` | `edition6/typed.json` | executed corpus | [`src/engineering/integration/oaif/contract/edition6/typed.json`](../../src/engineering/integration/oaif/contract/edition6/typed.json) |
| `edition6/README.md:13` | `links.json` | `edition6/links.json` | executed corpus | [`src/engineering/integration/oaif/contract/edition6/links.json`](../../src/engineering/integration/oaif/contract/edition6/links.json) |
| `edition6/README.md:13` | `sessions.json` | `edition6/sessions.json` | executed corpus | [`src/engineering/integration/oaif/contract/edition6/sessions.json`](../../src/engineering/integration/oaif/contract/edition6/sessions.json) |
| `edition6/README.md:13` | `mappings.json` | `edition6/mappings.json` | executed corpus | [`src/engineering/integration/oaif/contract/edition6/mappings.json`](../../src/engineering/integration/oaif/contract/edition6/mappings.json) |
| `edition6/README.md:19` | `example-leaves.json` | `edition6/example-leaves.json` | executed corpus | [`src/engineering/integration/oaif/contract/edition6/example-leaves.json`](../../src/engineering/integration/oaif/contract/edition6/example-leaves.json) |
| `edition6/README.md:40` | `cases.json` | `edition6/cases.json` | executed corpus | [`src/engineering/integration/oaif/contract/edition6/cases.json`](../../src/engineering/integration/oaif/contract/edition6/cases.json) |
| `edition6/README.md:50` | `result.schema.json` | `edition6/result.schema.json` | executed corpus | [`src/engineering/integration/oaif/contract/edition6/result.schema.json`](../../src/engineering/integration/oaif/contract/edition6/result.schema.json) |
| `edition6/README.md:60` | `trace.json` | `edition6/trace.json` | not vendored | [`OAIF/blob/154a75858…/edition6/trace.json`](https://github.com/zarc-labs/OAIF/blob/154a7585881b06a0e45547a9b7536eec277e62d3/edition6/trace.json) |
| `governance/README.md:10` | `../edition6/release.json` | `edition6/release.json` | executed corpus | [`src/engineering/integration/oaif/contract/edition6/release.json`](../../src/engineering/integration/oaif/contract/edition6/release.json) |
| `governance/verification.md:3` | `../RELEASE_CHECKLIST.md` | `RELEASE_CHECKLIST.md` | not vendored | [`OAIF/blob/154a75858…/RELEASE_CHECKLIST.md`](https://github.com/zarc-labs/OAIF/blob/154a7585881b06a0e45547a9b7536eec277e62d3/RELEASE_CHECKLIST.md) |

```
counts: rows=20, executed=14, not-vendored=6
```

Measured at the stated revision: `git ls-files docs/upstream/oaif-6.0.0 | wc -l` is 29 (28 documents plus
the manifest), and `src/engineering/integration/oaif/authority.json` pins 145 distinct paths across the two
homes — 118 executed and 28 documented, one path being carried in both. `tests/test_oaif6_vendor_navigation.py`
re-derives that count line from the tree on every run and refuses the record if it and the table disagree.

## Why the fourteen are elsewhere rather than missing

The vendor splits the release by use, not by habit
([`src/engineering/tooling/verification/oaif6_vendor.py:11-21`](../../src/engineering/tooling/verification/oaif6_vendor.py)).
`docs/upstream/oaif-6.0.0/` carries prose that a person reads and the consumer cites but never imports;
`src/engineering/integration/oaif/contract/` carries the bytes the offline consumer actually opens —
the edition-6 schemas, case corpora and example documents — declared individually so that
`tests/test_distribution_packaging.py` can keep refusing wildcard package data. Every one of these fourteen
targets is a document or a data file, not prose, so it lives in the executed home. Upstream's own layout
puts them side by side in `edition6/`; this repository does not, and that is the entire reason the links
do not resolve in place.

Copying the fourteen into the mirror as well would make most of the links resolve in place, and the tree
already carries one deliberate double home: `schemas/README.md` is listed in both `executed_paths` and
`documented_paths`, so `oaif6_vendor --check` requires the same digest in both roots. That route was
measured and not taken here. The fourteen are payloads this repository reads from one home, so a second
copy in the documentation tree exists only to satisfy a link, and in a repository that treats a second
statement of an identity as acceptable only when something checks it against the first
([`src/engineering/integration/oaif/edition6_candidate.py:146-149`](../../src/engineering/integration/oaif/edition6_candidate.py))
that is the weaker choice. It would also leave six of the twenty links — the not-vendored rows — exactly
as dangling, so this table is needed either way. What the gate checks instead is the single copy: that
each named in-repo target exists, is tracked, and is
a row of `authority.json` for the same upstream path with the same blob id as its
`docs/upstream/oaif-6.0.0/VENDOR-MANIFEST.json` census row.

## Why the six are not vendored

Four of the six — `edition6/migrated-temperature.json`, `edition6/meanings.json`, `edition6/work.json` and
`edition6/trace.json` — are `informative` in the `artifacts` table of the vendored
`edition6/release.json`, and are the sample leaves the vendor docstring names as deliberately excluded:
neither the edition-6 candidate nor the conformance-case scorer opens them, so vendoring them "would enter
the wheel as data no pin exercises"
([`src/engineering/tooling/verification/oaif6_vendor.py:27-30`](../../src/engineering/tooling/verification/oaif6_vendor.py)).

`RELEASE_CHECKLIST.md` is upstream's release-process document. It is not part of the contract surface this
build consumes and is not one of the prose documents listed in `DOCUMENTED`.

All six are still accounted for: each has a row in `docs/upstream/oaif-6.0.0/VENDOR-MANIFEST.json`, which
inventories the full 162-path release census at the pinned commit with bytes, SHA-256 and git blob id per
path, and each is inside a family that `cross_check_records()` permits to be inventoried without being
mirrored ([`src/engineering/tooling/verification/oaif6_vendor.py:653-658`](../../src/engineering/tooling/verification/oaif6_vendor.py)).
The permalink in the table resolves at the pinned commit rather than at a moving branch, so it keeps
describing the same bytes the census row digests.

Closing any of the six for real means adding the path to the vendor tool's `EXECUTED` or `DOCUMENTED`
allowlist and re-deriving with `oaif6_vendor --revision 154a7585881b06a0e45547a9b7536eec277e62d3 --write`,
which regenerates `authority.json` and the manifest from the object store. That is the only sanctioned route;
`oaif6_vendor.py` is at its recorded length ceiling in `tests/test_module_size_ledger.py`, so such a change
also carries that ledger row. This file records the navigation gap and closes it as documentation; it does
not widen the pin.

## What this record does not claim

It resolves navigation only. Vendoring prose is not adoption: `authority.json` still carries
`normative_admission: NOT_APPROVED`, `release_authorization: NOT_GRANTED`, `independent_review: NOT_RUN`,
`rights_clearance: NOT_RECORDED` and `consumer_cutover: NOT_AUTHORIZED`, upstream's own
`edition6/release.json` still states `publication: blocked` with the independent-review, rights and owner
decisions pending, and nothing here changes a §30 baseline state or qualifies anything for release.
