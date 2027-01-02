<!-- SPDX-License-Identifier: Apache-2.0 -->
# SSP 2.0 standalone descriptive system structure exchange

Baseline: ZARC `78fa07ff145daab2efe4043279278778016da880`.
The supported offline subset is based on sections 5.1–5.4 and 4.5.1 of
[SSP 2.0](https://ssp-standard.org/docs/2.0/). It extends the existing SSV scalar
parameter adapter and is separate from the existing executable graph API.

`import_ssd_description(data)` maps admitted UTF-8 SSD XML to a versioned
ZARC-local JSON-shaped description. `export_ssd_description(doc)` emits XML
and rechecks the admitted document, preserving nested element order, declared
connector ordering, exact type identifiers, connection endpoint ordering,
and the distinction between absent and authored component source/media type.
Whitespace, comments, namespaces prefixes and empty optional containers are
normalized. Only SSP edition 2.0 is admitted by this adapter.

Nested System and Component declarations support input and output connectors
with an explicit unitless scalar SSP common type. The parser checks local
identity uniqueness, reference scope, declared type equality, and compatible
input/output relationships irrespective of the authored endpoint order. It
rejects duplicate connections/destinations, unknown structures, missing
references, multiple type declarations and excessive hierarchy depth. Sources
and media types are opaque authored descriptions; no file/URI is resolved or
executed. Unimplemented components are allowed and remain distinguishable.

Arrays, units, other connector kinds, signal dictionaries, transformations,
parameter bindings, geometry, annotations, archive packaging and native
behavior are explicitly outside this API. This is not XSD-wide conformance
or native SSP/FMI interoperability. No timing, physical or independent peer
qualification follows. The existing lab bundle format, OAIF normative files
and controlled acceptance registers remain unchanged.

The fictional catalogue fixture exercises a nested group and an atomic
placeholder. Tests cover independently expected hierarchy and connector
identities, lossless normalized round trips, unsupported and incompatible
fields, missing references, duplicate connections, and qualification posture.
The local exchange campaign emits the normalized `specimen.ssd` XML and
`specimen.ssd-description.json` inventory, with an explicit unexecuted status.
This is bounded WP01, WP05, WP08 and WP10 candidate evidence, not full work
package closure.
