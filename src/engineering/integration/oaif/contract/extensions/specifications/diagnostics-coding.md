# Diagnostics coding table extension semantics (candidate reference)

Extension key: `org.zarc_labs.oaif.ext.diagnostics_coding`
Extension version: `1.0.0`
Machine-readable schema: `extensions/schemas/diagnostics-code.schema.json`
Conformance vectors: `extensions/vectors/org.zarc_labs.oaif.ext.diagnostics_coding.json`
Admission record: `extensions/records/org.zarc_labs.oaif.ext.diagnostics_coding.json`

This document is the public semantic specification for a diagnostics coding table: which numeric code
space exists, which fixed severity each allocated code carries, and which namespace owns the
allocation. It describes a semantics. It names no code to load, no target to retrieve from and no
grant of any kind.

## 1. What the extension declares

A payload is one allocation table. Each entry maps a numeric code to the namespace that owns it, the
severity that code carries, and optionally the release since which it has been allocated. The table is
keyed by code, so one code is allocated once by construction and a census of the space is a count of
keys rather than a judgement about the list.

| Field | Meaning | Bound |
| --- | --- | --- |
| `codes` | the allocated code space | 1 to 1024 entries, keys of one to four digits |
| `owner` | the namespace holding the allocation | the dotted namespace grammar the interface schema declares for extension keys |
| `severity` | what the code means | one of ADVISORY, CAUTION, CRITICAL, FAULT |
| `since` | the release it was allocated in, optional | one to three dotted numeric parts |
| `edition` | the edition of the table | one concrete lowercase token |
| `source` | a name for what the table transcribes | free text, not a resolvable identifier |

## 2. The rules, each with its decision procedure

`diagnostics_table_closed` --- STRUCTURAL. `closed` is the literal true: a reader may not extend the
allocation space on its own, because an unallocated code would then mean different things to two
readers of one contract.

`diagnostics_code_lexical` --- STRUCTURAL. A code is one to four ASCII digits and nothing else. A code
written with a prefix, a space or a leading sign is not a code in this space.

`diagnostics_owner_namespaced` --- STRUCTURAL. Every allocation names an owner under the dotted
namespace grammar the published interface schema already declares for extension keys, so an allocation
is attributable to a publisher rather than to an unattributed team name.

`diagnostics_severity_closed` --- STRUCTURAL. Each code carries exactly one severity drawn from the
four tokens above, and the payload states no remedy, no handler and no retry: those belong to a member
declaration, not to a table of codes.

`diagnostics_edition_declared` --- STRUCTURAL. The payload names the edition it is an allocation of.
Without an edition token, two tables sharing a code space cannot be told apart, which is the whole
point of pinning one.

## 3. What this extension does not decide

It says nothing about what a recipient does with a code. A payload that carries a remedy, a handler, a
retry policy or an escalation route turns a table into an instruction, and the closed shape refuses it
before any of it is read. It does not decide whether a code is correct, whether a severity is
appropriate for a fault, or whether an implementation emits the codes it claims: those are target
questions owned by the conformance corpus and the technology compatibility kit, and both stay
unqualified here.

The record carrying these semantics is `PROVISIONAL`, not admitted. The code space, the severity names
and the release token shape follow an external diagnostics table whose edition and redistribution
terms are not readable from any file in this repository, and the payload in this tree carries only
allocations invented under the `org.zarc_labs` namespace as illustrations of the shape. Copying a
table into a repository does not clear its rights, so `RIGHTS_EDITION_PROVENANCE` and
`EXTERNAL_EDITION_UNPINNABLE` are recorded as outstanding needs beside `INDEPENDENT_REVIEW`.

## 4. Compatibility

One extension version at a time under `EXACT_VERSION`. Allocating a code that a consumer already reads
as unallocated, retiring a code, or changing a code's severity are breaking changes for that version:
a consumer that treated a retired code as meaningful would read a different table than the pinned one,
and no arithmetic in this document can tell it that the table moved.
