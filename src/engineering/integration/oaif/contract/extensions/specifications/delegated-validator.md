# Delegated validator extension semantics (illustrative refusal)

Extension key: `org.example.oaif.ext.validator_delegate`
Extension version: `1.0.0`
Machine-readable schema: `extensions/schemas/diagnostics-code.schema.json`
Conformance vectors: `extensions/vectors/org.example.oaif.ext.validator_delegate.json`
Admission record: `extensions/records/org.example.oaif.ext.validator_delegate.json`

This document describes an extension this framework **refuses**, and it exists so the refusal is
readable rather than implied. The `org.example.oaif.ext` namespace is declared in
`extensions/register.json` under the `ILLUSTRATIVE_REFUSAL` policy, which admits no state but
`REJECTED`, so nothing under that prefix can be mistaken for a candidate reference the way the
`org.zarc_labs.oaif.ext` rows are. The name is a reserved documentation namespace, and no owner is
asserted for it.

## 1. What the refused record declares

A diagnostics coding table whose checks are performed by a program the record names. The rule set reads
as a normal coding-table rule set, and one rule's statement says that the decision is taken by a
validator module this repository would be told to open. That single sentence is the whole of the defect
being illustrated: the surrounding record is otherwise well-formed, so the refusal this record draws
names the hazard and nothing else.

## 2. Why it is refused rather than sandboxed

`oaif/extensions.py` scans every document it is about to judge before it judges any of it, and a record
that names something to load, open, fetch or run is refused with `EXECUTABLE_REFERENCE` before its
identity, its pins, its vectors or its evidence are read. It is not admitted under a narrower scope, it
is not admitted with the executable left unrun, and it is not deferred to a runtime that might check
what the program does. Deferring the question is exactly what turns a description of semantics into an
instruction, which is the condition the admission framework exists to refuse.

The same shape is refused in three further guises, each with its own code: a retrieval target carrying
a scheme is `REMOTE_RETRIEVAL`, a field asserting a grant instead of stating its absence is
`GRANT_CLAIM`, and a validation mode that names anything other than the one declarative interface is
`VALIDATOR_NOT_DECLARATIVE`.

## 3. What a reader should take from it

That a record passing through this framework was not stopped here means nothing about the extension,
and a record stopped here says nothing about the publisher. The register lists this row precisely so a
reader can re-derive the refusal: `python -m oaif.extensions --check` runs `diagnose` against it and
fails if the declared refusal code list and the derived one disagree, so an illustration that quietly
stopped refusing turns the suite red instead of silently becoming a document that demonstrates nothing.

The refused record's payload vectors are still pinned and still exercise the coding-table schema,
because a refusal has to be about the hazard and not about the arithmetic beside it.
