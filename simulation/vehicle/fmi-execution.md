# FMI co-simulation and fixed SSP fixture

WP34, IDC-15. Requires locally provisioned, trusted OpenModelica and FMPy.
The runner generates a fixed analytic integrator FMU from repository source,
validates the generated model description using FMPy, invokes native
co-simulation and checks the final output against a predefined tolerance.
FMI2/3 co-simulation selected; FMI3 requires a compiler release supporting it.
No user-supplied executable model is loaded. A temporary folder is not a
security sandbox.

The fixed two-component FMI2 master writes a flat SSD/SSP fixture package
and uses FMPy instances of the internally generated integrator. A single
logical authority advances 100 ms steps using prior-output exchange and
an analytic per-step oracle. The package is a selected fixture description,
not full SSP schema validation or a generic package executor.

Evidence includes model, script, package/binary digests, compiler/importer
versions and observed outputs. Scheduled execution, event modes, generic
SSP graph/parameterization, independent conformance and physical correlation
remain open. Native tests skip when tools are absent; no result inferred.
References: https://fmi-standard.org/docs/3.0.2/ and
https://build.openmodelica.org/Documentation/OpenModelica.Scripting.buildModelFMU.html
and https://github.com/CATIA-Systems/FMPy.
Run `PYTHONPATH=src:. python -m unittest tests.simulation.test_fmi_execution -v`.
Candidate partial trace ZARC-VER-014, ZARC-ENG-013. No frozen baseline change.
