<!-- SPDX-License-Identifier: Apache-2.0 -->
# Offline engineering interchange campaign

The campaign generates a fictional reference lab and performs actual local
admitted round trips. It returns a report and byte artifacts with sizes and
content digests; the example `examples/virtual-sdv-lab/generate_exchange_campaign.py`
writes the report. Source revision is a caller-provided label. Report status
distinguishes PASS, FAIL and NOT RUN. Optional dependency absence is NOT RUN;
failed comparisons do not publish artifacts. A local pass cannot establish
independent peer, native platform, physical or hosted release acceptance.

The parallel increment adds Yocto 5.1 IMAGE_MANIFEST package inventory (an AGL
source family may be declared by the caller), ZARC Protobuf measurement file
layout 1, and OpenLABEL 1.0.0 static generic object labels (named integer,
text, boolean and homogeneous vector labels plus bounded rectangles).
The OpenSCENARIO 1.2.0 subset is restricted to descriptive FileHeader metadata
and an empty Catalog; no scenario behavior or external references are
interpreted. The header/catalog structure is documented at
https://releases.asam.net/OpenSCENARIO/1.2.0/modelDocumentation/content/OpenScenario.html .
Both ASAM subsets refuse unsupported fields and preserve admitted values;
neither claims normative schema-wide conformance.

The audit follow-up adds actual campaign artifacts for an admitted OpenSCENARIO
licence text containing a carriage return, declared Yocto/AGL comparison
provenance, and distinct content-specific VSS libraries for mm, cm and km.
Legacy artifact names and format versions remain available. The added checks
test value and identity preservation only, not native platform execution.

Observed on the staged Python 3.14.10 host: 51 virtual engineering tests and
25 existing OAIF native tests passed. The local campaign ran 12 successful
observations, producing 21 byte artifacts with zero failures or not-run cases.
MAT and Protobuf optional libraries were available on this host. These are
bounded offline sample results, not independent vendor qualification.
No normative OAIF or controlled acceptance files changed. Full hosted
verification remains outstanding, as do the other technology and WP gates.
