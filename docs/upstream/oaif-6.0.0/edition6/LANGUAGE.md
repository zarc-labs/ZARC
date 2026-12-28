# Edition 6 language and admission

The normative concrete grammar is JSON Schema 2020-12 in bundle.schema.json. Structural validation precedes semantic validation. Interpret x-oaif-profiles and x-oaif-mappings as normative tables for the semantic pass. A generic schema validator alone cannot establish admission.

## Document grammar

The abstract productions below use JSON objects, lists and strings. Brackets surrounding a production in this notation denote optional presence. The schema fixes field names, cardinalities and allowed values. No ordering of object keys is significant.

```ebnf
bundle = format, contract, [profiles], [extensions], {section} ;
contract = id, version, [description], [types], members ;
typeName = primitive | "@", name ;
definition = record | variant | enum | flags | fixed | array | sequence
           | optional | map | tensor | opaque ;
member = name, kind, typeName, unit, meaning, access,
         [range], [quantity], [quality], [wire], [call], [flow] ;
section = mapping | service | delivery | timing | node | deployment | package
        | inventory | update | assurance | privacy | model | registry
        | machine | twin | power | session | link ;
```

Read UTF-8 once. Reject duplicate object keys before validation. Reject unknown fields and formats, nonfinite numbers and integers outside −9007199254740991 through 9007199254740991. This bound applies to numeric fields including signed offsets, temperatures and counters; use decimal strings where the grammar specifies them. Hash RFC 8785 bytes with SHA-256. A digest covers either the contract object or the whole bundle as specified. Lists preserve order. Example cases use field replacement on a fresh document. A validator must report refusal when any rule fails. It may report additional errors after the first.

## Definitions and values

* A type name beginning with @ must resolve within the contract. Reject duplicate names, recursive definitions and dependency chains over 64 levels. A record is an ordered list of unique fields. Optional fields may be absent. A variant selects one named alternative and cannot contain optional alternatives. Optional as a value type admits null in addition to its element. A map has distinct string or integer keys.
* Signed integers use two's complement. Bounds are inclusive decimal strings. Signed and unsigned 64-bit bounds remain strings even when outside the JSON safe integer interval. Floating formats are finite IEEE binary16, binary32 and binary64 with conservative maximum magnitudes 65504, 3.402823466e38 and 1.7976931348623157e308. A fixed value equals raw integer times numerator divided by denominator plus offset. Inverse conversion rounds to nearest with ties to even, floors, or rejects any fractional result as selected. Overflow always refuses.
* Timestamp and duration denote signed 64-bit nanoseconds. Timestamps require an agreed clock and epoch for comparison. Booleans occupy one byte in packed layouts. Strings are Unicode text. Bytes and opaque values are uninterpreted octets. Opaque bounds are bytes. Fixed arrays have exactly bound elements. Sequences and maps have at most bound entries. Tensor shape is a positive ordered vector of at most eight dimensions. Row-major varies the last index fastest. Column-major varies the first fastest. Reject storage size above the safe integer limit.
* Enum values are unique nonnegative codes fitting the stated width. Flags additionally require one set bit each. Names and values must both be unique. For a known fixed width, maxBytes must fit the unpadded member. A variable-length value needs independent runtime bounds enforcement. Alignment is a power-of-two byte boundary. Wire order describes scalar byte order. No native language structure layout is assumed.
* Meaning identifies the physical quantity. Dimension, frame and rational resolution refine it. Quality lists admissible states. Invalid, stale, uncertain or unavailable observations must not silently become valid. No equality follows from unit spelling alone.

## Interaction, state and composition

An operation alone uses invoke access and requires call. The member type is its successful result. Inputs and errors are separately unique typed fields. One-way calls require void, no response errors and no cancellation. Other calls require a non-void result. A retry budget above zero requires idempotence. Timeouts use positive nanoseconds. All-or-nothing disallows visible partial success. A cancellation request alone does not establish cancellation.

Streaming calls require flow direction in for client streams, out for server streams and duplex for bidirectional streams. Event and stream members may declare flow directly. Reject drop-oldest with at-least-once delivery. Queue capacity counts messages. Borrowing expires at lifetimeNs, transfer relinquishes producer ownership and copying creates independent storage. Runtime ordering, acknowledgement and release require implementation evidence.

State machines must name a member and an initial state. Every state must be reachable. For each source and trigger, at most one transition is legal. Session IDs are unique. Select exactly one discovered, authorized provider. Required capabilities include provider prerequisites and fit the offered subset. Select the greatest common major and match the contract major. The lease interval excludes its end. Allowed edges are created to open, open to paused, offline or closed, paused or offline to open or closed. A reconnected open session replays at checkpoint plus one or resumes from a newer snapshot. Reject exhausted retry budgets.

Each local link resolves distinct members. A consumer has one producer. Types, kinds, meanings, quantities, quality, ranges, flow and wire constraints must agree. Intersecting mandatory and lost obligations refuse admission. Identity uses 1/1. This edition also permits unbounded floating speed conversion between km/h and m/s with exact ratios 5/18 and 18/5. Refuse all other implicit conversions. The ratio alone gives no guarantee of exact floating representation.

## Profiles and projections

Core is implicit. Each selected profile requires every section listed in the profile table. Embedded additionally requires a wire declaration on each member. Unselected sections remain subject to all their rules when supplied. No profile requires the 75-record demonstration. The only required extension understood here is oaif.clock/1, which must name a declared timing clock. Reject duplicate extension IDs or any unrecognized required extension. Informational extensions cannot alter normative semantics.

A projection must use the exact edition, member kind, full selector pattern and mandatory loss marker from the mapping table. Preserve member type, unit and meaning except for the declared float32 to float VSS/KUKSA spelling. Never silently remove a required obligation. Each target, edition and selector tuple is unique. Only an unambiguous Vehicle.Speed entry admits a reverse lookup in the supplied catalogue. All other inverse requests must refuse. Forward scope is limited to the named metadata. Mapping acceptance confers no native protocol support.

CAN, CAN FD, DBC and LIN selectors contain decimal frame ID, starting bit and bit width. Only little-endian uint8/16/32/64 signals fit. LIN uses 0–59 and 64 bits. CAN and DBC use 0–2047 and 64 bits. CAN FD uses 0–2047 and 512 bits. Protobuf accepts field numbers 1 through 536870911 excluding 19000–19999 for bool, string, bytes, 32/64-bit integers and 32/64-bit floats. UDS and GraphQL are read-only. SOME/IP, gRPC, OpenAPI and AUTOSAR Adaptive operations are synchronous.

Digital twin arrays use aligned sample order, identical units, equal lengths and absolute error no greater than tolerance. Power admission requires a known node and simultaneous compliance with the power, temperature and energy ceilings. Multiply milliwatts by milliseconds and divide by 1000 for millijoules.

## Change rules

Compare the same contract identity in the old-consumer direction. Existing member changes, including signature, constraints and named type definition changes, are breaking. Pure member additions are compatible at that scope. A changed deployment, profile, extension, mapping or other side section requires explicit reassessment even when the member result is compatible. Version numbers do not bypass admission. Unsupported historical fields must cause migration refusal. See INTEGRATION.md for the reversible subset.

## Release clarifications

Require unique member/provider pairs, unique installed package IDs and an initially closed dependency set on the correct hardware. Check every offline-to-open reconnection, including when a later transition closes the session. Local links form an acyclic directed graph. For frame selectors compare each decimal component numerically when detecting duplicates, so leading zeros cannot create a distinct mapping.
