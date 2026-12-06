# Scene and road interchange

WP36, IDC-15. Selected read-only subsets, not conformance.

OpenLABEL 1.0.0 JSON inventory records root object identities/types and frame
references. It refuses duplicate JSON keys and unresolved objects; geometry,
coordinate systems and annotation semantics are not assessed.

OpenCRG 1.2 header-only profile reads road parameters and channel definitions
from bounded ISO-8859-1 sections. No binary or ASCII grid payload is interpreted.
External file references and other header sections are outside the profile.

OSI 3.7.0 raw SensorData protobuf decoder uses separately provisioned upstream
generated Python bindings, requires explicit version and timestamp, inventories
moving/stationary observations and does not infer object geometry or accuracy.
No network transport or stream framing is supplied.

References:
- https://www.asam.net/fileadmin/Standards/OpenLABEL/ASAM_OpenLABEL_BS_V1-0-0.html
- https://www.asam.net/fileadmin/Standards/OpenCRG/ASAM_OpenCRG_Specification_BS_1.2.0.html
- https://opensimulationinterface.github.io/osi-antora-generator/asamosi/V3.7.0/gen/structosi3_1_1SensorData.html

Run `PYTHONPATH=src:. python -m unittest tests.simulation.test_scenario_interchange -v`.
Synthetic fixtures; native OSI binding test skips when absent.
No frozen requirement changes or independent acceptance.
