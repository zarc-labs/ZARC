# Derived unit composition extension semantics (candidate reference)

Extension key: `org.zarc_labs.oaif.ext.derived_unit_composition`
Extension version: `1.0.0`
Machine-readable schema: `extensions/schemas/derived-unit.schema.json`
Conformance vectors: `extensions/vectors/org.zarc_labs.oaif.ext.derived_unit_composition.json`
Admission record: `extensions/records/org.zarc_labs.oaif.ext.derived_unit_composition.json`

This document is the public semantic specification for one derived rule: how a unit that is not in a
registry is written as a composition over registry base codes. It describes a semantics. It names no
code to load, no target to retrieve from and no grant of any kind.

## 1. What the extension declares

One composition payload introduces one unit code and states it as an exponent vector over base codes
times one exact rational scale. Reading a payload, the value of the composed unit expressed in the
base codes is the declared value multiplied by the scale numerator, divided by the scale denominator,
and multiplied by each base code raised to its declared exponent. Every operand is a bounded integer,
so the composition is decidable by arithmetic in any reader and no floating-point result, rounding
mode or shared maths library enters it.

An absent exponent entry means exponent zero. The exponent census is therefore the payload's own keys,
and a reader never has to guess whether an omitted base code was meant to cancel.

| Field | Meaning | Bound |
| --- | --- | --- |
| `symbol` | the code this composition introduces | the published core unit-code grammar |
| `exponents` | power of each base code | integers from -128 to 128, at least one entry, at most 32 |
| `scale` | exact rational applied first | two integers, each from 1 to 9007199254740991 |
| `edition` | the edition this composition is written against | one literal token |
| `closed` | the payload may not be widened by a reader | the literal true |

## 2. The rules, each with its decision procedure

`derived_registry_closed` --- STRUCTURAL. `closed` is the literal true, so the set of compositions a
reader accepts is the set written here and nothing a reader adds to it.

`derived_symbol_lexical` --- STRUCTURAL. The code this composition introduces is checked against
`schemas/interface.schema.json` `$defs/unit`, referenced rather than restated. A code that is prose,
carries a space or differs only in case is not a code.

`derived_exponent_integral` --- ARITHMETIC. Each exponent is an integer within -128 to 128. A
fractional power is refused rather than evaluated, because a half power is not a composition of a
unit registry, it is a new maths surface that no reader outside this repository is obliged to share.

`derived_scale_exact` --- ARITHMETIC. The scale is a pair of bounded integers, so the composition's
rational is exact and its overflow behaviour is decidable before a value is ever applied to it.

`derived_edition_declared` --- STRUCTURAL. The payload names the edition it is written against with
one concrete token. A composition written against an unnamed edition cannot be compared with a
registry, because there would be nothing to say which registry it was compared against.

## 3. What this extension does not decide

It decides nothing about a unit it does not compose: no offset, no affine shift, no logarithmic scale
and no rounding, so a member that needs one is outside these semantics and stays outside the core
checker's lexical comparison. It cannot turn a code it introduces into a dimension, and it does not
reconcile two spellings of one physical quantity.

It also does not rest on an admitted registry, and that is a limit of the evidence rather than of the
arithmetic. The registry its base codes belong to is listed in `extensions/register.json` as
`PROVISIONAL`, and `oaif/extensions.py` refuses to let a record depend on a row that is not
`ADMITTED`, so this record declares no dependency pin at all: a declared dependency on a
non-admitted row would be a claim that part of this record's verifiability rests on bytes nobody
admitted. The composition is therefore checkable as a shape and as arithmetic, and it is not
checkable as a mapping onto a registry until a registry is admitted.

## 4. Compatibility

One edition token and one extension version at a time under `EXACT_VERSION`. Widening the exponent
range or admitting a fractional power is a breaking change to this key, because a composition accepted
under the wider rule would mean a different quantity under the narrower one that a reader already
pinned.
