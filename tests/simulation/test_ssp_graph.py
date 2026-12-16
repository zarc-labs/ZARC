"""Selected SSP metadata drives an executable local graph, not native FMU execution."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
import io
import unittest
import zipfile
from engineering.simulation.ssp_graph import compile_graph, run_ssp_graph


def pack(entries):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name, data in entries:
            archive.writestr(name, data)
    return stream.getvalue()


def fixture(transform=False, units="m"):
    fmu = pack([("modelDescription.xml", f'<fmiModelDescription fmiVersion="2.0" modelName="Model"><CoSimulation modelIdentifier="fixture"/><ModelVariables><ScalarVariable name="u" valueReference="1" causality="input"><Real unit="{units}"/></ScalarVariable><ScalarVariable name="y" valueReference="2" causality="output"><Real unit="m"/></ScalarVariable></ModelVariables></fmiModelDescription>')])
    connection = '<Connection startElement="a" startConnector="y" endElement="b" endConnector="u"/>'
    if transform:
        connection = connection.replace("/>", "><LinearTransformation factor=\"2\"/></Connection>")
    components = "".join(f'<Component name="{name}" source="resources/model.fmu"><Connectors><Connector name="u" kind="input"/><Connector name="y" kind="output"/></Connectors></Component>' for name in ("a", "b"))
    ssd = f'<SystemStructureDescription xmlns="http://ssp-standard.org/SSP1/SystemStructureDescription" version="1.0"><System name="Pair"><Elements>{components}</Elements><Connections>{connection}</Connections></System></SystemStructureDescription>'
    return pack([("SystemStructure.ssd", ssd), ("resources/model.fmu", fmu)]), hashlib.sha256(fmu).hexdigest()


class Model:
    def reset(self):
        self.y = 0
        return {"y": 0}

    def step(self, time_ms, step_ms, inputs):
        self.y += inputs["u"]
        return {"y": self.y}


class SspGraphTests(unittest.TestCase):
    def test_graph_execution(self):
        data, digest = fixture()
        stimulus = [{"a": {"u": 2}, "b": {}} for _ in range(3)]
        result = run_ssp_graph(data, 100, stimulus, {digest: Model})["record"]
        frames = result["result"]["record"]["frames"]
        self.assertEqual([frame["outputs"]["a"]["y"] for frame in frames], [2, 4, 6])
        self.assertEqual([frame["outputs"]["b"]["y"] for frame in frames], [0, 2, 6])
        self.assertEqual(result["fmu_binary_execution"], "NOT RUN")

    def test_refusal(self):
        for data in (fixture(transform=True)[0], fixture(units="s")[0]):
            with self.assertRaises(ValueError):
                compile_graph(data, 100, 3)
        data, _ = fixture()
        with self.assertRaises(ValueError):
            run_ssp_graph(data, 100, [{"a": {"u": 2}, "b": {}}], {})


if __name__ == "__main__":
    unittest.main()
