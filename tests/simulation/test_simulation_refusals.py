"""Regression checks for invalid simulation configurations and interchange inputs."""
# SPDX-License-Identifier: Apache-2.0
import io
import json
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from engineering.simulation import interchange as formats
from engineering.simulation import scenario_interchange as scenarios
from engineering.simulation.cosim_master import GraphMaster, SCHEMA, validate_graph
from engineering.simulation.closed_loop_scenario import SCHEMA as SCENARIO_SCHEMA
from engineering.simulation.twin_workbench import main


def archive(entries):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', compression=zipfile.ZIP_DEFLATED) as handle:
        for name, value in entries:
            handle.writestr(name, value)
    return out.getvalue()


PORT = '<ScalarVariable name="x" valueReference="1"><Real/></ScalarVariable>'
MODEL = '<fmiModelDescription fmiVersion="2.0" modelName="M"><CoSimulation modelIdentifier="m"/><ModelVariables>' + PORT + '</ModelVariables></fmiModelDescription>'


def fmu(model):
    return archive([('modelDescription.xml', model)])


class InterchangeRefusals(unittest.TestCase):
    def test_archive_and_model_boundaries(self):
        link = zipfile.ZipInfo('link')
        link.create_system = 3
        link.external_attr = 0o120777 << 16
        invalid = [b'', b'not a zip', archive([]), archive([('x', b'')]),
                   archive([('X', b''), ('x', b'')]), archive([(link, b'target')]),
                   fmu('<broken>'), fmu('<other/>'),
                   fmu(MODEL.replace('CoSimulation', 'ScheduledExecution')),
                   fmu(MODEL.replace('modelIdentifier="m"', 'modelIdentifier="bad-name"')),
                   fmu(MODEL.replace('<CoSimulation modelIdentifier="m"/>', '')),
                   fmu(MODEL.replace(PORT, PORT + PORT)),
                   fmu(MODEL.replace('valueReference="1"', 'valueReference="4294967296"')),
                   fmu(MODEL.replace('ScalarVariable', 'Real')),
                   fmu(MODEL.replace('modelName="M"', 'modelName=""'))]
        for value in invalid:
            with self.subTest(case=invalid.index(value)), self.assertRaises(ValueError):
                formats.inspect_fmu(value)
        scheduled = '<fmiModelDescription fmiVersion="3.0" modelName="M"><ScheduledExecution modelIdentifier="m"/><ModelVariables><Float64 name="x" valueReference="1"/></ModelVariables></fmiModelDescription>'
        self.assertIn('ScheduledExecution', formats.inspect_fmu(fmu(scheduled))['interfaces'])

    def test_road_scenario_and_trip_refusals(self):
        road = '<OpenDRIVE><header revMajor="1" revMinor="7"/>{}</OpenDRIVE>'
        item = '<road id="1" length="2"/>'
        scenario = '<OpenSCENARIO><FileHeader revMajor="1" revMinor="2"/>{}</OpenSCENARIO>'
        trip = '<tripinfo id="a" depart="0" arrival="1" duration="1" routeLength="2"/>'
        cases = [(formats.inspect_opendrive, b'<OpenDRIVE/>'),
                 (formats.inspect_opendrive, road.format(item+item).encode()),
                 (formats.inspect_opendrive, road.format(item.replace('length="2"', 'length="0"')).encode()),
                 (formats.inspect_opendrive, road.format(item.replace('length="2"', 'length="bad"')).encode()),
                 (formats.inspect_openscenario, b'<OpenSCENARIO/>'),
                 (formats.inspect_openscenario, scenario.format('<Entities><ScenarioObject name="a"/><ScenarioObject name="a"/></Entities>').encode()),
                 (formats.inspect_openscenario, scenario.format('<SpeedAction/>').encode()),
                 (formats.inspect_sumo_tripinfo, b'<other/>'),
                 (formats.inspect_sumo_tripinfo, ('<tripinfos>'+trip+trip+'</tripinfos>').encode())]
        for reader, value in cases:
            with self.subTest(reader=reader.__name__, value=value), self.assertRaises(ValueError):
                reader(value)

    def test_asset_inventory_and_chunk_boundaries(self):
        cases = [b'glTF', b'[]', b'{', b'{"asset":{"version":"1.0"}}',
                 b'{"asset":{"version":"2.0"},"nodes":{}}',
                 b'{"asset":{"version":"2.0"},"buffers":[{"byteLength":0}]}',
                 b'{"asset":{"version":"2.0"},"buffers":[{"byteLength":1}]}',
                 b'{"asset":{"version":"2.0"},"extra":NaN}']
        content = b'{"asset":{"version":"2.0"}}'
        content += b' ' * (-len(content) % 4)
        for tail in (b'bad', struct.pack('<I4s', 4, b'BAD!') + b'1234'):
            cases.append(struct.pack('<4sIII4s', b'glTF', 2, 20+len(content)+len(tail), len(content), b'JSON') + content + tail)
        cases.append(struct.pack('<4sIII4s', b'glTF', 2, 20+len(content), len(content)+4, b'JSON') + content)
        for data in cases:
            with self.subTest(data=data), self.assertRaises(ValueError):
                formats.inspect_gltf(data)

    def test_annotation_and_road_header_refusals(self):
        for data in (b'', b'[]', b'{"openlabel":{"metadata":{"schema_version":"2"}}}',
                     b'{"openlabel":{"metadata":{"schema_version":"1.0.0"},"objects":{"bad":{"name":"x","type":"car"}}}}',
                     b'{"openlabel":{"metadata":{"schema_version":"1.0.0"},"objects":{"1":{"name":"","type":"car"}}}}',
                     b'{"openlabel":{"metadata":{"schema_version":"1.0.0"},"frames":{"bad":{}}}}',
                     b'{"openlabel":{},"openlabel":{}}', b'{"openlabel":NaN}'):
            with self.subTest(data=data), self.assertRaises(ValueError):
                scenarios.inspect_openlabel(data)
        header = b'$CT\nFixture\n$\n$ROAD_CRG\nREFERENCE_LINE_INCREMENT=0.5\n$\n$KD_DEFINITION\n#:LRFI\nD:section\n$\n'
        for data in (b'$\n'+header, b'$ROAD_CRG\n', header.replace(b'$ROAD_CRG', b'$OTHER'),
                     header.replace(b'Fixture', b'X'*73), header.replace(b'0.5', b'nan'),
                     header.replace(b'REFERENCE_LINE_INCREMENT=', b'BAD-KEY='),
                     header.replace(b'LRFI', b'OTHER'), header.replace(b'D:section', b'D:section\nunknown')):
            with self.subTest(data=data), self.assertRaises(ValueError):
                scenarios.inspect_opencrg_header(data)


class Participant:
    def reset(self):
        return {'y': 0}

    def step(self, time_ms, step_ms, inputs):
        return {'y': inputs['u']}


def graph():
    return {'schema': SCHEMA, 'step_ms': 100, 'steps': 1,
            'components': {'a': {'model': 'm', 'inputs': {'u': 'm'}, 'outputs': {'y': 'm'}}},
            'connections': []}


class GraphRefusals(unittest.TestCase):
    def test_configuration_inventory(self):
        for key, value in [('schema', 'bad'), ('step_ms', 0), ('components', {}), ('connections', {}),
                           ('connections', [['a']]), ('connections', [['a', 'y', 'b', 'u']])]:
            candidate = graph()
            candidate[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                validate_graph(candidate)
        for key, value in [('model', ''), ('inputs', []), ('outputs', {})]:
            candidate = graph()
            candidate['components']['a'][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_graph(candidate)
        candidate = graph()
        candidate['components']['a']['extra'] = 1
        with self.assertRaises(ValueError):
            validate_graph(candidate)
        candidate = graph()
        candidate['components']['b'] = candidate['components']['a'].copy()
        participant = Participant()
        with self.assertRaises(ValueError):
            GraphMaster(candidate, {'a': participant, 'b': participant})

    def test_lifecycle_and_exact_inputs(self):
        master = GraphMaster(graph(), {'a': Participant()})
        master.start()
        with self.assertRaises(ValueError):
            master.start()
        for value in ({}, {'a': {}}, {'a': {'u': 10**13}}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                master.step(value)
        self.assertEqual(master.step({'a': {'u': 2}})['outputs'], {'a': {'y': 2}})
        self.assertEqual(master.state, 'COMPLETED')
        with self.assertRaises(ValueError):
            master.step({'a': {'u': 2}})

    def test_wrong_output_invalidates_grant(self):
        class WrongOutput(Participant):
            def step(self, time_ms, step_ms, inputs):
                return {'unexpected': 1}
        master = GraphMaster(graph(), {'a': WrongOutput()})
        master.start()
        with self.assertRaises(ValueError):
            master.step({'a': {'u': 2}})
        self.assertEqual(master.state, 'INVALID')


@unittest.skipUnless(shutil.which('g++'), 'C++ compiler unavailable')
class TwinCliRegression(unittest.TestCase):
    def test_functional_cli_and_overwrite_refusal(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            scenario, checks, output, report = [root / name for name in ('scenario.json', 'checks.json', 'vehicle.gltf', 'report.json')]
            scenario.write_text(json.dumps({'schema': SCENARIO_SCHEMA, 'seed': 42, 'steps': 1, 'initial_speed_mm_s': 1000, 'targets_mm_s': [3000], 'sensor_unavailable_steps': []}), encoding='utf-8')
            checks.write_text(json.dumps([{'sequence': 0, 'id': 'Zarc.Bench.PlantPosition', 'unit': 'mm', 'min': 110, 'max': 110}]), encoding='utf-8')
            args = ['twin', 'functional', '--scenario', str(scenario), '--checks', str(checks), '--output', str(output), '--report', str(report)]
            with patch.object(sys, 'argv', args):
                main()
                self.assertEqual(formats.inspect_gltf(output.read_bytes())['format'], 'glTF')
                self.assertEqual(json.loads(report.read_text())['record']['comparison']['verdict'], 'MATCH')
                with self.assertRaises(ValueError):
                    main()
            output.unlink()
            report.unlink()
            scenario.unlink()
            with patch.object(sys, 'argv', args), self.assertRaises(ValueError):
                main()


if __name__ == '__main__':
    unittest.main()
