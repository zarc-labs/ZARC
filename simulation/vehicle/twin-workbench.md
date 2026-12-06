# Twin workbench entry point

WP39, IDC-16. Two intentionally separate asset export modes:

- functional: execute the common Python/C++ campaign, require complete
  functional-model equality, then generate a self-contained glTF 2.0 scene
  with illustrative geometry and translation animation derived from logical
  plant position. The campaign report retains source observations, portable
  test verdicts and the USDA asset. An unsuccessful numeric check is preserved
  in asset metadata, not promoted to a passing verdict.
- recorded-native: delegate to the existing vehicle_scene export, which
  verifies the native capture evidence envelope against a supplied digest
  and emits the separate four-ECU recorded replay scene.

No reverse command authority, no CAD fidelity, no physical vehicle or
independent acceptance. Functional and recorded sources are never merged
into an invented common native trajectory.

`PYTHONPATH=src:. python -m engineering.simulation.twin_workbench functional --scenario scenario.json --checks checks.json --output vehicle.gltf --report campaign.json`

`PYTHONPATH=src:. python -m engineering.simulation.twin_workbench recorded-native --bundle build/vehicle-exchange --expected-digest EXPECTED --variant revised --run first --output recorded.gltf`

Tests: `PYTHONPATH=src:. python -m unittest tests.simulation.test_twin_workbench -v`.
The optional trimesh reader checks geometry loading, not complete glTF
conformance or actual animation rendering. No public Pages deployment
or native evidence run in this increment. No frozen requirement changes.
