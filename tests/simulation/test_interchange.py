"""Synthetic interchange fixtures, not independent conformance results."""
# SPDX-License-Identifier: Apache-2.0
import io
import struct
import unittest
import zipfile

from engineering.simulation.interchange import (
    inspect_fmu, inspect_ssp, inspect_openscenario, inspect_opendrive,
    inspect_gltf, inspect_sumo_tripinfo,
)


def pack(entries):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name, value in entries:
            archive.writestr(name, value)
    return stream.getvalue()


def fmu(version="2.0"):
    ports = ('<ScalarVariable name="u" valueReference="1" causality="input"><Real unit="m/s"/></ScalarVariable>'
             '<ScalarVariable name="y" valueReference="2" causality="output"><Real/></ScalarVariable>') if version == "2.0" else (
             '<Float64 name="u" valueReference="1" causality="input" unit="m/s"/>'
             '<Float64 name="y" valueReference="2" causality="output"/>')
    return pack([("modelDescription.xml", f'<fmiModelDescription fmiVersion="{version}" modelName="Plant">'
                 f'<CoSimulation modelIdentifier="plant"/><ModelVariables>{ports}</ModelVariables></fmiModelDescription>')])


def ssp(destination="u"):
    data = f'<SystemStructureDescription xmlns="http://ssp-standard.org/SSP1/SystemStructureDescription" version="1.0"><System name="Pair"><Elements><Component name="a" source="resources/a.fmu"><Connectors><Connector name="y" kind="output"/></Connectors></Component><Component name="b" source="resources/b.fmu"><Connectors><Connector name="u" kind="input"/></Connectors></Component></Elements><Connections><Connection startElement="a" startConnector="y" endElement="b" endConnector="{destination}"/></Connections></System></SystemStructureDescription>'
    return pack([("SystemStructure.ssd", data), ("resources/a.fmu", fmu()),
                 ("resources/b.fmu", fmu("3.0"))])


class InterchangeTests(unittest.TestCase):
    def test_fmi_versions(self):
        for version in ("2.0", "3.0"):
            report = inspect_fmu(fmu(version))
            self.assertEqual(report["version"], version)
            self.assertEqual(report["variables"]["u"]["unit"], "m/s")
            self.assertEqual(report["interfaces"]["CoSimulation"], "plant")
            self.assertFalse(report["binaries_loaded"])
            self.assertEqual(report["acceptance"], "NOT RUN")

    def test_reject_archive_paths(self):
        with self.assertRaises(ValueError):
            inspect_fmu(pack([("../outside", b"x")]))
        with self.assertRaises(ValueError):
            inspect_fmu(pack([("modelDescription.xml", b"<!DOCTYPE x><x/>")]))

    def test_ssp_connections(self):
        self.assertEqual(inspect_ssp(ssp())["connections"], [["a", "y", "b", "u"]])
        with self.assertRaises(ValueError):
            inspect_ssp(ssp("missing"))

    def test_scenario_inventory(self):
        data = b'<OpenSCENARIO><FileHeader revMajor="1" revMinor="2"/><Entities><ScenarioObject name="ego"/></Entities><Storyboard><SpeedAction><SpeedActionDynamics dynamicsShape="step" dynamicsDimension="time" value="0"/><SpeedActionTarget><AbsoluteTargetSpeed value="10"/></SpeedActionTarget></SpeedAction></Storyboard></OpenSCENARIO>'
        self.assertEqual(inspect_openscenario(data)["speed_actions"][0]["target_m_s"], 10)
        with self.assertRaises(ValueError):
            inspect_openscenario(data.replace(b'value="10"', b'value="NaN"'))

    def test_road_inventory(self):
        data = b'<OpenDRIVE><header revMajor="1" revMinor="7"/><road id="1" length="12.5" junction="-1"><planView><geometry/></planView></road></OpenDRIVE>'
        self.assertEqual(inspect_opendrive(data)["roads"]["1"]["length_m"], 12.5)
        with self.assertRaises(ValueError):
            inspect_opendrive(data.replace(b"12.5", b"-1"))

    def test_gltf_and_glb(self):
        data = b'{"asset":{"version":"2.0"},"nodes":[{}]}'
        self.assertEqual(inspect_gltf(data)["counts"]["nodes"], 1)
        data += b" " * (-len(data) % 4)
        blob = struct.pack("<4sIII4s", b"glTF", 2, 20+len(data), len(data), b"JSON")+data
        self.assertEqual(inspect_gltf(blob)["format"], "GLB")
        with self.assertRaises(ValueError):
            inspect_gltf(blob[:-1])
        with self.assertRaises(ValueError):
            inspect_gltf(b'{"asset":{"version":"2.0","version":"1.0"}}')

    def test_sumo_completed_trip(self):
        data = b'<tripinfos><tripinfo id="ego" depart="1" arrival="3" duration="2" routeLength="20"/></tripinfos>'
        self.assertEqual(inspect_sumo_tripinfo(data)["trips"]["ego"]["duration_s"], 2)
        with self.assertRaises(ValueError):
            inspect_sumo_tripinfo(data.replace(b'duration="2"', b'duration="3"'))


if __name__ == "__main__":
    unittest.main()
