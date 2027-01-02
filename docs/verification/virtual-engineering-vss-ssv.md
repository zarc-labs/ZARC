<!-- SPDX-License-Identifier: Apache-2.0 -->
# Offline VSS description derivation and SSP scalar parameters

The VSS adapter uses a ZARC flat JSON encoding of VSS 4.2 descriptive entries
with caller-declared source version; it is not the native VSS JSON exporter,
VSS include/instance processing, Kuksa transport, or external data access.
Branches, sensor and attribute declarations support scalar numeric, boolean and
string types. Physical unit conversion is restricted to metres, millimetres,
centimetres and kilometres in this ZARC dialect;
other units, arrays, defaults and other metadata are refused. A derived OAIF
7 semantic library is checked by the bundled frozen semantic schema and
admission implementation. Unit-bearing quantities preserve description and
dimension, with metre scale 1, millimetre scale 1/1000, centimetre scale 1/100,
kilometre scale 1000, and zero offsets. Existing m/mm-only declarations retain
their original derived unit ordering. The caller-declared 4.2 label is not
independent verification against the complete VSS 4.2 unit catalogue.
For new artifacts, `derive_versioned_oaif_semantics` derives a content-specific
library identifier by appending the SHA-256 of the canonical admitted legacy
library declaration. Distinct unit declarations therefore have distinct identities.
The original `derive_oaif_semantics` output remains unchanged for existing
consumers. The generated library is admitted again against the frozen schema;
its content identity does not establish a vendor or an independent peer.
The derived record is an authored nonoptional field declaration, not a
guarantee that a value is present. Original descriptions are retained in the
source document; the ledger explicitly identifies metadata not represented in
OAIF. The local regression expectations include 1250 mm and 125 cm corresponding
to 5/4 m, and 1.5 km corresponding to 1500 m.
References:
https://covesa.github.io/vehicle_signal_specification/rule_set/data_entry/data_types/
https://covesa.github.io/vehicle_signal_specification/rule_set/data_entry/data_units/

The SSP 2.0 standalone SSV adapter admits ordered unitless scalar parameter
sets containing Real/Float32/Float64 decimal metadata, signed and unsigned
integer declarations within width bounds, Boolean and String. It canonicalizes
integers, admitted finite decimal text and Boolean lexical variants, preserves
empty strings, and refuses duplicate names, unit references, arrays, external
bindings, unsupported versions and unknown elements. Decimal declarations
are not evaluated in native floating-point precision. It neither binds nor
applies a parameter set. See https://ssp-standard.org/docs/2.0/ section 6.

Both adapters run in the consolidated fictional reference exchange campaign.
Native tool, independent peer, comprehensive schema and repository-level CI
qualification remain outstanding. The OAIF contract was not modified.
