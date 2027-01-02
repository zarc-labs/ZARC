<!-- SPDX-License-Identifier: Apache-2.0 -->
# Extended offline ecosystem metadata

This increment retains the primitive-only ROS and line-only OpenDRIVE APIs.
It adds bounded offline adapters, not native execution or complete standards
implementations. All fixtures are fictional.

- AUTOSAR R23-11: namespace r4.0 package tree and named element inventory.
  Edition is caller declared; only the selected schema location or absent
  location is admitted. Non-name element content is omitted explicitly;
  no ARXML re-export or schema validation is claimed.
  Reference: https://www.autosar.org/fileadmin/standards/R23-11/FO/AUTOSAR_FO_TPS_GenericStructureTemplate.pdf
- OpenDRIVE 1.8.1: version 2 static planView fragment admits line, arc and
  spiral metadata with decimal normalization, contiguous distance ordering,
  positive lengths and explicit units. No spatial continuity or geometry
  evaluation is claimed. Zero curvature arc and equal curvature spiral are
  outside the supported subset.
  References: https://publications.pages.asam.net/standards/ASAM_OpenDRIVE/ASAM_OpenDRIVE_Specification/v1.8.1/specification/09_geometries/09_04_spiral.html
  and https://publications.pages.asam.net/standards/ASAM_OpenDRIVE/ASAM_OpenDRIVE_Specification/v1.8.1/specification/09_geometries/09_05_arc.html
- ROS 2: declared relative or package-qualified named message references,
  including fixed, bounded and unbounded arrays. No resolution, constants,
  defaults, wire compatibility or runtime messaging.
  Reference: https://design.ros2.org/articles/legacy_interface_definition.html
- FMI 2.0: ModelVariables fragment with scalar variable metadata and selected
  Real, Integer, Boolean, String and Enumeration attributes. Values are opaque
  text, not evaluated; defaults and unit/type resolution are not performed.
  No complete FMU import, model validity or execution claim.
  Reference: https://fmi-standard.org/assets/releases/FMI_for_ModelExchange_and_CoSimulation_v2.0.pdf
- OpenLABEL 1.0.0: exact safe-integer 2D and 3D static points without coordinate
  system or point-ID fields. Scalar labels and rectangles remain supported.
  Reference: https://www.asam.net/fileadmin/Standards/OpenLABEL/ASAM_OpenLABEL_BS_V1-0-0.html

The updated offline reference campaign covers these subsets and the previously
added buildhistory adapter. Observed: 62 virtual-engineering unit tests and 25
OAIF native tests passed; the campaign reported 17 PASS, 0 FAIL, 0 NOT RUN,
with 27 byte artifacts. Optional MAT and Protobuf libraries were available.
PyArrow and ASAM MDF dependencies and OpenModelica executable were not found;
native or independent peer qualification remains unestablished. JSON, CSV and
XML were exercised in the bounded suite; complete repository CI was not run.
The frozen OAIF specification remains unchanged.
