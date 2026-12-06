# Simulation interchange inspection

IDC-15/16, WP34–39. Read-only inspection of selected native file formats.
No third-party executable is loaded. XML is bounded UTF-8 without DTD/entities;
ZIP members are read in memory with bounded inventory and expansion, no extraction.
Results preserve a source SHA-256 and explicitly mark independent validation,
execution and acceptance NOT RUN. Metadata inspection is not XSD validation.

| Format | Selected version and implemented inspection | Unimplemented |
|---|---|---|
| FMU | FMI 2.0 / 3.0 archive, model interfaces and scalar declarations | native lifecycle, co-simulation and scheduled execution |
| SSP | SSP 1.0 flat local FMU components, causal connector references | nested structures, parameter sets, units and transformations, execution |
| OpenSCENARIO | XML 1.2 entity/absolute-speed-action inventory | trigger and actor evaluation, full schema |
| OpenDRIVE | 1.7 road length and geometry inventory | road geometry and connectivity |
| glTF/GLB | 2.0 inventory and GLB header/chunk bounds | full asset validation, rendering and live binding |
| SUMO tripinfo | completed trip durations and distance | native traffic runner, independent provenance |

Source references (selected versions, not a latest-version claim):
- https://fmi-standard.org/docs/3.0.2/
- https://ssp-standard.org/
- https://releases.asam.net/OpenSCENARIO/1.2.0/modelDocumentation/RenderedXsdOutput.html
- https://www.asam.net/standards/detail/opendrive/
- https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html
- https://sumo.dlr.de/docs/Simulation/Output/TripInfo.html

Run `PYTHONPATH=src:. python -m unittest tests.simulation.test_interchange tests.simulation.test_closed_loop_scenario -v`.
Synthetic fixtures are not independently validated standards examples.
Candidate trace ZARC-VER-014, ZARC-ENG-010/011/013, ZARC-ADOPT-047/046.
No frozen baseline change. ASAM XIL, OSI, OpenCRG, OpenLABEL, CARLA,
OpenModelica, ns-3/OMNeT++, SystemC/TLM, Verilator, OpenUSD and actual
independent model/telemetry execution remain open. No external dependencies added.
