# Unit registry extension semantics (candidate reference)

Extension key: `org.zarc_labs.oaif.ext.unit_registry`
Extension version: `1.0.0`
Machine-readable schema: `extensions/schemas/unit-registry.schema.json`
Conformance vectors: `extensions/vectors/org.zarc_labs.oaif.ext.unit_registry.json`
Admission record: `extensions/records/org.zarc_labs.oaif.ext.unit_registry.json`

This document is the public semantic specification that `specification/core.md` section 6 asks a
registered extension to carry. It describes a semantics. It names no code to load, no target to
retrieve from and no grant of any kind, and a record that did any of those three things is refused
by `oaif/extensions.py` before anything in this file is read.

## 1. What the extension declares

A registry payload declares a closed set of dimensions and a closed set of units, each unit filed
under exactly one declared dimension, each carrying one exact rational factor to that dimension's
base code and one relation direction. The whole of the semantics is these four declarations; a
reader that holds the bytes can decide every question this extension answers without this repository,
without a runtime and without a shared maths library.

| Dimension | Base code | Declared base factor |
| --- | --- | --- |
| length | `m` | numerator 1, denominator 1, relation MULTIPLY |
| mass | `kg` | numerator 1, denominator 1, relation MULTIPLY |
| time | `s` | numerator 1, denominator 1, relation MULTIPLY |
| electric_current | `A` | numerator 1, denominator 1, relation MULTIPLY |
| thermodynamic_temperature | `K` | numerator 1, denominator 1, relation MULTIPLY |
| luminous_intensity | `cd` | numerator 1, denominator 1, relation MULTIPLY |

The base code of each dimension is the unit whose factor to itself is one, so a dimension has one
anchor and a reader never has to choose between two of them. The table is finite on purpose: the
dimension census is the six quantities `schemas/interface.schema.json` and this edition name, and the
unit census is bounded by the pinned schema.

## 2. The rules, each with its decision procedure

`unit_registry_closed` --- STRUCTURAL. The payload sets `closed` to the literal true. An open registry
is not a semantics anyone can verify, because the set of codes it admits would depend on what a
particular reader added to it. Decided by comparing one field against one literal.

`unit_code_lexical` --- STRUCTURAL. Every unit key, every `base_code` and every dimension base code is
a code the published core unit-code grammar accepts: the keys of `units` and the value of
`base_code` are checked against `schemas/interface.schema.json` `$defs/unit`, which is referenced
rather than restated so the two cannot drift apart. Decided by one string match, with no case folding
and no trimming.

`unit_dimension_declared` --- STRUCTURAL. A unit's `dimension` is one of the dimension names this
payload declares, and every declared dimension names a `base_code` that is itself a unit of that
dimension or the declared base. Decided by set membership over the payload's own keys.

`unit_factor_exact` --- ARITHMETIC. A factor is a pair of integers, both at least one and neither above
9007199254740991, the largest integer a JSON number carries without ambiguity. A decimal, a fraction
written as text, a negative or a zero denominator is refused rather than rounded. Decided by two
integer comparisons.

`unit_conversion_exact` --- ARITHMETIC. Two units of one dimension are convertible exactly when the
rational `factor(a) / factor(b)` is representable inside the same bound; the conversion of a value is
that rational applied to the value, and a reader that cannot hold it reports the overflow instead of
narrowing the value. Decided by integer multiplication of two bounded pairs.

## 3. What this extension does not decide

It assigns no dimension to a code that is not declared here, so two contracts naming different
spellings of one physical quantity stay different, exactly as `specification/core.md` section 3 states.
It declares no offset, no affine shift and no rounding mode, so a temperature code written in this
table never converts to another temperature scale. It decides nothing about a value, a member, a
transport or an implementation; a payload this schema accepts is a payload, not a measurement and not
a qualification of anything. It does not say that a code is correct in any external registry: the
symbols above are the ones an external standards body defines, and this repository holds no readable
rights statement or edition pin for that source, which is why the admission record for this extension
is `PROVISIONAL` with `RIGHTS_EDITION_PROVENANCE` and `INDEPENDENT_REVIEW` named as outstanding rather
than satisfied.

## 4. Compatibility

One edition token, `oaif.units.candidate.1`, and one extension version at a time under
`EXACT_VERSION`: a document naming a version this record does not carry is refused rather than
rounded to the nearest one. A new edition arrives as a new version of this extension key, and a
removed unit is a breaking change for that version, because a contract that declared it would
otherwise resolve to a registry that no longer answers.
