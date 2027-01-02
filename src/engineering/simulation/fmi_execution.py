"""Optional FMI co-simulation of internally built trusted Modelica fixtures."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from importlib.metadata import version as package_version
import math
from pathlib import Path
import tempfile
import zipfile

from .native_models import _hash, _report, _run, _tool

MODEL = '''model Fixture
  input Real u(start=2);
  output Real y(start=0, fixed=true);
equation
  der(y) = u;
end Fixture;
'''
SSD = '''<SystemStructureDescription xmlns="http://ssp-standard.org/SSP1/SystemStructureDescription" version="1.0" name="Pair">
<System name="Pair"><Elements>
<Component name="a" source="resources/Fixture.fmu"><Connectors><Connector name="u" kind="input"/><Connector name="y" kind="output"/></Connectors></Component>
<Component name="b" source="resources/Fixture.fmu"><Connectors><Connector name="u" kind="input"/><Connector name="y" kind="output"/></Connectors></Component>
</Elements><Connections><Connection startElement="a" startConnector="y" endElement="b" endConnector="u"/></Connections></System></SystemStructureDescription>
'''


def _build(root, fmi_version):
    if fmi_version not in ("2.0", "3.0"):
        raise ValueError("unsupported FMI co-simulation version")
    omc = _tool("omc")
    script = f'loadFile("Fixture.mo");\nbuildModelFMU(Fixture, version="{fmi_version}", fmuType="cs", fileNamePrefix="Fixture");\ngetErrorString();\n'
    sources = {"Fixture.mo": MODEL, "build.mos": script}
    for name, text in sources.items():
        (root / name).write_text(text, encoding="utf-8")
    tool_version = _run([omc, "--version"], root).strip()
    _run([omc, "build.mos"], root, timeout=180)
    fmu = root / "Fixture.fmu"
    if not fmu.is_file() or fmu.stat().st_size > 64*1024*1024:
        raise ValueError("generated FMU missing or oversized")
    return fmu, sources, tool_version


def _fmpy():
    try:
        import fmpy
    except ImportError as exc:
        raise RuntimeError("trusted FMPy package unavailable") from exc
    return fmpy


def review_fmi_samples(values):
    """Validate every communication point of the fixed analytic fixture."""
    if len(values) != 11:
        raise ValueError("FMI fixture sample count mismatch")
    errors = []
    for index, row in enumerate(values):
        time, y = float(row["time"]), float(row["y"])
        if (not math.isclose(time, index / 10, rel_tol=0, abs_tol=1e-8)
                or not math.isclose(y, index / 5, rel_tol=0, abs_tol=1e-5)):
            raise ValueError("FMI analytic fixture mismatch at communication point")
        errors.append(abs(y - index / 5))
    return {"sample_count": len(values), "max_absolute_error": max(errors),
            "final_time_s": float(values[-1]["time"]), "final_y": float(values[-1]["y"]),
            "absolute_tolerance": 1e-5}


def run_fmi_fixture(fmi_version="2.0"):
    if fmi_version not in ("2.0", "3.0"):
        raise ValueError("unsupported FMI co-simulation version")
    fmpy = _fmpy()
    with tempfile.TemporaryDirectory(prefix="zarc-fmi-") as temp:
        root = Path(temp)
        fmu, sources, tool_version = _build(root, fmi_version)
        description = fmpy.read_model_description(str(fmu), validate=True)
        if description.fmiVersion != fmi_version or description.coSimulation is None:
            raise ValueError("generated FMU interface mismatch")
        values = fmpy.simulate_fmu(str(fmu), fmi_type="CoSimulation", start_time=0.0,
                                   stop_time=1.0, output_interval=0.1, step_size=0.1,
                                   start_values={"u": 2.0}, output=["y"])
        samples = review_fmi_samples(values)
        return _report("FMI " + fmi_version + " co-simulation", tool_version, sources,
                       {"importer_version": package_version("FMPy"),
                        "fmu_sha256": _hash(fmu.read_bytes()), **samples})


def review_ssp_frames(frames):
    """Check all prior-output communication points in the fixed two-instance fixture."""
    if len(frames) != 10:
        raise ValueError("SSP fixture sample count mismatch")
    errors = []
    for index, frame in enumerate(frames):
        try:
            time, a, b = (float(frame[key]) for key in ("time_s", "a", "b"))
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise ValueError("invalid SSP sample") from exc
        expected_a, expected_b = (index + 1) / 5, index * (index + 1) / 100
        if (not math.isclose(time, (index + 1) / 10, rel_tol=0, abs_tol=1e-8)
                or not math.isclose(a, expected_a, rel_tol=0, abs_tol=1e-5)
                or not math.isclose(b, expected_b, rel_tol=0, abs_tol=1e-5)):
            raise ValueError("SSP coupled analytic fixture mismatch")
        errors.extend((abs(a - expected_a), abs(b - expected_b)))
    return {"sample_count": len(frames), "max_absolute_error": max(errors),
            "absolute_tolerance": 1e-5}


def run_ssp_fixture():
    """Fixed flat two-instance FMI2 logical master using prior-output exchange."""
    fmpy = _fmpy()
    from fmpy.fmi2 import FMU2Slave
    with tempfile.TemporaryDirectory(prefix="zarc-ssp-") as temp:
        root = Path(temp)
        fmu, sources, tool_version = _build(root, "2.0")
        sources["SystemStructure.ssd"] = SSD
        description = fmpy.read_model_description(str(fmu), validate=True)
        if description.fmiVersion != "2.0" or description.coSimulation is None:
            raise ValueError("FMI2 co-simulation required")
        variables = {variable.name: variable.valueReference for variable in description.modelVariables}
        u, y = variables["u"], variables["y"]
        package = root / "Pair.ssp"
        with zipfile.ZipFile(package, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("SystemStructure.ssd", SSD)
            archive.write(fmu, "resources/Fixture.fmu")
        models, initialized = [], []
        try:
            for name in ("a", "b"):
                folder = root / name
                fmpy.extract(str(fmu), unzipdir=str(folder))
                model = FMU2Slave(guid=description.guid, unzipDirectory=str(folder),
                                  modelIdentifier=description.coSimulation.modelIdentifier, instanceName=name)
                model.instantiate()
                models.append(model)
                model.setupExperiment(startTime=0.0, stopTime=1.0)
                model.enterInitializationMode()
                model.setReal([u], [2.0 if name == "a" else 0.0])
                model.exitInitializationMode()
                initialized.append(model)
            a, b = models
            frames = []
            for i in range(10):
                time = i / 10
                prior = a.getReal([y])[0]
                a.setReal([u], [2.0])
                b.setReal([u], [prior])
                for model in models:
                    model.doStep(currentCommunicationPoint=time, communicationStepSize=0.1)
                av, bv = a.getReal([y])[0], b.getReal([y])[0]
                frames.append({"time_s": (i+1)/10, "a": av, "b": bv})
            samples = review_ssp_frames(frames)
        finally:
            for model in reversed(models):
                try:
                    if model in initialized:
                        model.terminate()
                finally:
                    model.freeInstance()
        return _report("SSP flat FMI2 co-simulation fixture", tool_version, sources,
                       {"importer_version": package_version("FMPy"), "ssp_sha256": _hash(package.read_bytes()),
                        "fmu_sha256": _hash(fmu.read_bytes()), "clock": "SINGLE_LOGICAL_AUTHORITY",
                        "exchange": "PRIOR_OUTPUT", "step_s": 0.1, "frames": frames, **samples,
                        "generic_ssp_execution": "NOT IMPLEMENTED"})
