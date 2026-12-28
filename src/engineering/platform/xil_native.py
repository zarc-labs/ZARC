"""Selected native ASAM XIL 2.1 Typhoon MAPort virtual model client."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET


def _virtual_config(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        raw = stream.read(65537)
    if not 0 < len(raw) <= 65536 or b"\x00" in raw or b"<!" in raw:
        raise ValueError("configuration must be a bounded plain XML file")
    root = ET.fromstring(raw)
    if root.tag != "root" or root.attrib or len(root) != 3:
        raise ValueError("expected exact virtual model configuration")
    fields = {}
    for child in root:
        if child.tag in fields or child.attrib or len(child):
            raise ValueError("duplicate or nested model configuration")
        fields[child.tag] = (child.text or "").strip()
    if set(fields) != {"schematic_path", "vhil_device", "debug"} or fields["vhil_device"] != "true" or fields["debug"] != "false":
        raise ValueError("only explicit non-debug virtual HIL is supported")
    model = Path(fields["schematic_path"])
    if not model.is_absolute() or not model.is_file() or model.suffix.lower() != ".tse":
        raise ValueError("virtual schematic must be an existing absolute .tse path")
    return path, hashlib.sha256(raw).hexdigest()


def _load_testbench(assembly_root):
    root = Path(assembly_root).resolve(strict=True)
    if root.name != "C#" or root.parent.name != "XILVersion_2.1.0":
        raise ValueError("expected installed Typhoon XILVersion_2.1.0/C# SDK")
    for name in ("ASAM.XIL.Implementation.Testbench", "TyphoonHIL.ASAM.XIL.Server"):
        if not (root / (name + ".dll")).is_file():
            raise ValueError("required XIL assembly is not installed: " + name)
    import clr
    sys.path.insert(0, str(root))
    try:
        for name in ("ASAM.XIL.Implementation.Testbench", "TyphoonHIL.ASAM.XIL.Server"):
            clr.AddReference(str(root / (name + ".dll")))
        from TyphoonHIL.ASAM.XIL.Server import Testbench
        return Testbench()
    finally:
        sys.path.remove(str(root))


def _read_float(port, variable):
    if not port.IsReadable(variable):
        raise ValueError("MAPort variable is not readable: " + variable)
    wrapped = port.Read(variable)
    native = getattr(wrapped, "__raw_implementation__", wrapped)
    value = native.Value
    if isinstance(value, (bool, str, bytes)):
        raise ValueError("MAPort variable must be numeric")
    converted = float(value)
    if not math.isfinite(converted):
        raise ValueError("MAPort variable must be finite")
    return converted


def _exercise(testbench, config, variable, expected, tolerance):
    port = testbench.MAPortFactory.CreateMAPort("ZARC Virtual Model Access")
    started = False
    try:
        port.Configure(port.LoadConfiguration(str(config)), False)
        port.StartSimulation()
        started = True
        if not port.IsReadable(variable):
            raise ValueError("selected MAPort variable is not readable")
        value = _read_float(port, variable)
        if not math.isclose(value, expected, rel_tol=0.0, abs_tol=tolerance):
            raise ValueError("native MAPort reading differs from expected model value")
        return value
    finally:
        try:
            if started:
                port.StopSimulation()
        finally:
            try:
                port.Disconnect()
            finally:
                port.Dispose()


def read_virtual_model(assembly_root, configuration, variable, expected, tolerance=0.001):
    """Connect to a real vendor MAPort, start virtual model, read, compare and clean up."""
    if type(variable) is not str or not 1 <= len(variable) <= 128 or any(ord(c) < 32 for c in variable):
        raise ValueError("invalid selected model variable")
    if type(expected) not in (int, float) or not math.isfinite(expected):
        raise ValueError("expected model value must be finite")
    if type(tolerance) not in (int, float) or not math.isfinite(tolerance) or not 0 <= tolerance <= 1:
        raise ValueError("tolerance must be finite in [0, 1]")
    config, digest = _virtual_config(configuration)
    bench = _load_testbench(assembly_root)
    # Verify the operator-controlled config again immediately before vendor load.
    if _virtual_config(config)[1] != digest:
        raise ValueError("virtual configuration changed before native call")
    value = _exercise(bench, config, variable, expected, tolerance)
    return {"schema": "zarc.xil-native-model-read/1", "api_version": "2.1.0",
            "vendor": "Typhoon HIL", "mode": "VHIL", "variable": variable,
            "value": value, "expected": expected, "tolerance": tolerance,
            "configuration_sha256": digest, "selected_read": "PASS",
            "physical_hil": "NOT RUN", "conformance": "NOT ASSERTED", "acceptance": "NOT RUN"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assembly-root", required=True)
    parser.add_argument("--configuration", required=True)
    parser.add_argument("--variable", required=True)
    parser.add_argument("--expected", required=True, type=float)
    parser.add_argument("--tolerance", default=0.001, type=float)
    args = parser.parse_args()
    result = read_virtual_model(args.assembly_root, args.configuration, args.variable, args.expected, args.tolerance)
    print(json.dumps(result, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
