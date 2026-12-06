# Portable bench, USDA export and SUMO execution

WP35/37/39, IDC-15/16. Numeric checks consume a digest-bound functional
observation record and explicit sequence, identifier, unit, min/max. Missing
or incompatible signals are refused, unavailable quality is not a pass,
and a failed check dominates the aggregate verdict. This is a local fixture
oracle, not an ASAM XIL adapter or independent acceptance. A digest alone
does not authenticate a producer or establish replay.

USDA 1.0 export is a time-sampled illustrative Xform, using millimetres
converted to metres, one time code per millisecond and explicit source digest.
No vehicle mesh, native OpenUSD validation or actual ECU mapping is claimed.

The SUMO fixture constructs a fixed local synthetic road and one vehicle,
invokes actual installed netconvert/SUMO binaries without a shell in a
temporary directory, and inspects a completed trip. It records versions,
input digest, seed and observation digest. Provision trusted executables in
an isolated development environment; the runner does not provide sandboxing,
or approve a particular upstream version. A missing tool is not a pass.
Reference: https://sumo.dlr.de/docs/Networks/PlainXML.html and
https://openusd.org/release/api/class_sdf_layer.html.

Run `PYTHONPATH=src:. python -m unittest tests.simulation.test_portable_bench -v`.
Native SUMO test explicitly skips when tools are not installed; USDA output
requires independent OpenUSD validation. No frozen requirement changes.
