# ZARC-ADOPT-019: versioned VSS signal mapping

The selected SIL low-beam bench command retains its COVESA VSS 5.0 path,
stable ZARC mapping identifier, catalog revision, mapping revision, datatype,
unit, quality and read-only authority. The projection is not a measured
physical lamp state and cannot authorize reverse writes.

The mapping set declares exactly one catalog and mapping revision. Duplicate
stable identifiers or paths, unknown identifiers, unsupported datatypes,
mismatched revision, source role, units, quality, authority and invalid values
are refused. Schema evolution explicitly lists preserved, incompatible and
unsupported identifiers in either revision. Additive fields are unsupported
by the previous schema; removed or semantically changed fields block admission.
A rename or unit conversion is not inferred. Changed content at the same
revision is rejected.

The selected catalog is validated by the existing pinned VSS provider check,
including its path, kind, datatype and unit. Unit tests use synthetic old/new
schemas, including numeric boundaries and incompatible semantic changes; these
fixtures are not representations of a published future VSS release.

Run from the full repository checkout with PYTHONPATH set:

    python -m unittest tests.simulation.test_vss_mapping tests.simulation.test_vehicle_scene -v

The scope is a selected read-only SIL mapping and a conservative schema
evolution mechanism. An independently approved mapping register for each
selected vehicle profile, actual old/new published catalog pairs and physical
signal evidence remain required where applicable. Requirement acceptance
remains NOT RUN. No standard or product conformance is claimed.
