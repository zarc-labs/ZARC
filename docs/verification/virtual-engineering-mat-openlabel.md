<!-- SPDX-License-Identifier: Apache-2.0 -->
# Offline technology interoperability: MATLAB MAT and OpenLABEL

This increment addresses bounded artifact subsets of WP15, WP16, WP17 and
WP19. Neither adapter runs a vehicle system or a third-party application.
The underlying OAIF 7.0.0 measurement contract is unchanged.

## MATLAB Level 5

`virtual_engineering_mat.export_mat_measurement` returns companion JSON and
an ordinary Level 5 MAT file. `import_mat_measurement` accepts that layout.
Each measurement has ordered signed or unsigned 64-bit numerator and
unsigned 64-bit denominator columns for original and canonical values and
uncertainties, and an explicit presence column. The companion JSON preserves
the semantic library, timing, metadata, units, observations and quality.
Unavailable samples carry no numeric observation; their zero-filled storage
columns are required placeholders and are not interpreted as zero measurements.
The importer refuses mismatched shape, type, layout or availability; the
reconstructed document must pass frozen OAIF admission. MAT headers may contain
writer metadata, so byte-for-byte binary reproducibility is not claimed.

The reference library API is documented at
https://docs.scipy.org/doc/scipy/reference/generated/scipy.io.matlab.savemat.html .
Optional NumPy 2.4.5 and SciPy 1.17.1 were present and tested on the local
Python 3.14.10 host; no repository dependency lock or install surface is
changed. This is a declared ZARC measurement-array layout, not arbitrary MAT
files, an independent MATLAB application, Simulink models or HDF5 MAT v7.3.

## ASAM OpenLABEL

`virtual_engineering_openlabel.import_openlabel_static_boxes` and
`export_openlabel_static_boxes` are a bidirectional, static integer rectangle
subset of the public OpenLABEL 1.0.0 object/bbox example shape in ASAM's
introductory format webinar (17 November 2021):
https://www.asam.net/fileadmin/Events/2021_11_17_Webinar_Intro_OpenLABEL/7_OpenLABEL_Format.pdf .
The normalized record preserves object identity, names, types and ordered
named rectangle values. It orders decimal object identifiers numerically;
JSON object member order has no annotation meaning. No floating coordinates,
attributes, frames, tracking or other object data are admitted. Unknown fields
or incompatible versions are refused, not silently stripped. This is not a
full normative schema validation or independent ASAM tool qualification.

## Observed local results

Twenty-six virtual engineering tests and twenty-five existing OAIF native tests
passed in the staged local subset. Seven new regressions include an independently
constructed MAT file, signed/unsigned integer extremes, standard reader checks,
missing values, static annotation round trips and explicit unsupported-field
refusals. PyArrow was not available; Arrow/Parquet remain unqualified. The
compatibility catalogue records supported subsets, not external acceptance.
Consolidated hosted verification, native vendor qualification and full
WP11-WP20 requirement closure remain outstanding.
