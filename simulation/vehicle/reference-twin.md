# Whole-vehicle host evidence twin

The exporter consumes a completed host C evidence envelope and an externally
selected record digest. Nested record hashes, logical reference replay,
route allocations, topology identity and host artifact allocation are checked.
It refuses altered frames and target/physical acceptance claims. It emits a
self-contained glTF 2.0 scene with all 21 ECU role markers, 24 observation
frames, normalized illustrative translation, animated lamps and all original
frame observations in extras. There is no reverse authority. The digest does
not authenticate the host producer; replay is not a live 3D target twin.

Run from the root of the candidate checkout:

```sh
PYTHONPATH=src:. python -m engineering.simulation.reference_host_campaign > host.json
# Supply the independently selected record_sha256, not the file SHA-256.
PYTHONPATH=src:. python -m engineering.simulation.reference_twin host.json RECORD_SHA256 vehicle.gltf
PYTHONPATH=src:. python -m unittest tests.simulation.test_reference_twin -v
```

Geometry and motion are illustrative, not CAD, measurements or production
vehicle behavior. Target execution, wire exchange, live 3D integration,
physical correlation and independent acceptance remain open (C0).
