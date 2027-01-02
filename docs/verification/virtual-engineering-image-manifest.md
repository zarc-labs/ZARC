<!-- SPDX-License-Identifier: Apache-2.0 -->
# Offline Yocto-compatible image package inventory

This module implements a bounded artifact subset of WP11, WP14 and WP19:
three-column Yocto Project `IMAGE_MANIFEST` inventory files, using the
[Yocto Project 5.1 reference](https://docs.yoctoproject.org/styhead/ref-manual/variables.html#term-IMAGE_MANIFEST).
The [AGL Vimba overview](https://docs.automotivelinux.org/en/vimba/04_Developer_Guides/02_AGL_Platform_Development/01_AGL_Yocto_Layers/01_Overview/)
documents AGL's compatibility with Yocto Project/OpenEmbedded layers. AGL is
therefore admitted only as a **caller-declared** source family for an artifact
meeting this exact Yocto-compatible three-column shape, not as evidence of
an AGL image or a verified platform.

`virtual_engineering_image_manifest.import_image_manifest` returns a local
`zarc.yocto-image-manifest/1` document containing package name, architecture,
and version as opaque strings. The function accepts ASCII tokens (up to 256
characters), LF/CRLF, ordinary spaces/tabs, up to 100,000 rows and the common
16 MB artifact bound. It supports empty declared inventories, multiple versions
of the same name/architecture and architecture-specific rows. It rejects
duplicates, malformed rows, comments, unknown source families, and unsupported
encodings; it never infers missing package information.

`export_image_manifest` returns canonical three-column text: lexical sort by
name/architecture/version, single spaces, LF, and normalized blank lines.
Source textual ordering and whitespace are not preserved, but all admitted
field values are preserved. `compare_image_manifests` describes inventory
membership and changed exact version sets without inferring version ordering,
compatibility, package presence on an observed system, or vendor qualification.
The caller's source-family declarations remain attached to comparisons. The
platform qualification field remains `NOT ASSESSED`.

The fixture data are fictional. Four local unit tests passed (round-trip with
opaque version tokens and multiple versions, cross-source comparison,
unsupported artifact/duplicate refusal, and qualification/normalization
refusal). This is not a native Yocto/AGL build or observed-image qualification;
independent artifact evidence remains outstanding. The OAIF contract is
unchanged.
