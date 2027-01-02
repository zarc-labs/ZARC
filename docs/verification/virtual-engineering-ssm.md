<!-- SPDX-License-Identifier: Apache-2.0 -->
# SSP 2.0 descriptive parameter mapping and exact offline data preview

Baseline: ZARC `510030ba7b9aaef4f96312bf24f7be47ae54d3b1`.
This increment adds standalone SSM import/export for the direct-name and
linear metadata subset described in [SSP 2.0 sections 7 and 4.5.2.1](https://ssp-standard.org/docs/2.0/).
It reuses the existing unitless scalar SSV document interface. It does not
bind parameters to any component, simulator, target or deployed system.

`import_ssm_mapping` retains mapping order, exact authored source/target
names, the tri-state unit-conversion declaration, and optional affine
factor/offset decimal metadata. Source fanout is admitted, duplicate targets
are refused. Decimal and boolean spellings, XML whitespace and prefixes are
normalized. `export_ssm_mapping` re-admits rendered XML and rejects a mismatch.
Only edition 2.0 is admitted; unsupported transformations and unknown fields
are refused instead of being silently dropped.

`preview_ssm_mapping` returns a separate descriptive record for benign
offline SSV data. It refuses to calculate values when the unit-conversion
declaration is absent or false, because the target unit is not supplied.
It retains missing sources, unmapped sources and unsupported source types.
With explicit suppression and a declared real-valued source it calculates
the exact rational form of the authored affine metadata; absent coefficients
use the specification defaults 1 and 0. Direct copies retain the admitted
source value string. There is no assumption of target existence, target type
compatibility, native floating-point precision or actual binding.

The campaign's independently calculated reference uses a fictional drawing
ratio of 5/4, factor 2 and offset 1/4 to obtain 11/4. It also checks lossless
copy of the largest unsigned 64-bit scalar. The generated `specimen.ssm` and
`specimen.ssm-preview.json` artifacts retain `binding: NOT RUN`. An observed
round-trip result is not target or peer qualification.

Arrays, units and target conversion, other transformation kinds, packaged
SSP binding and independent tool qualification remain outside this subset.
This provides additional bounded WP04, WP05, WP08 and WP10 candidate evidence.
No frozen OAIF contract, controlled acceptance or historical evidence changes.
