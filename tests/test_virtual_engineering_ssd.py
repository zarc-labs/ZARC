# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest

from engineering.integration.virtual_engineering_project import ProjectError
from engineering.integration.virtual_engineering_ssd import import_ssd_description, export_ssd_description


SPECIMEN = b'''<SystemStructureDescription xmlns="http://ssp-standard.org/SSP1/SystemStructureDescription"
 xmlns:ssc="http://ssp-standard.org/SSP1/SystemStructureCommon" name="Fictional geometry catalogue" version="2.0">
 <System name="Catalogue"><Connectors><Connector name="count" kind="input"><ssc:UInt64/></Connector>
 <Connector name="label" kind="output"><ssc:String/></Connector></Connectors><Elements>
 <System name="Grouping"><Connectors><Connector name="label" kind="output"><ssc:String/></Connector></Connectors>
 <Elements><Component name="Label"><Connectors><Connector name="text" kind="output"><ssc:String/></Connector></Connectors></Component></Elements>
 <Connections><Connection startConnector="label" endElement="Label" endConnector="text"/></Connections></System>
 <Component name="Specimen" source="resources/specimen.fmu" type="application/x-fmu-sharedlibrary">
 <Connectors><Connector name="count" kind="input"><ssc:UInt64/></Connector></Connectors></Component></Elements>
 <Connections><Connection startElement="Specimen" startConnector="count" endConnector="count"/>
 <Connection startElement="Grouping" startConnector="label" endConnector="label"/></Connections></System></SystemStructureDescription>'''


class SSDDescriptionTests(unittest.TestCase):
    def test_nested_roundtrip_and_independently_expected_topology(self):
        doc = import_ssd_description(SPECIMEN)
        root = doc['system']
        self.assertEqual(root['name'], 'Catalogue')
        self.assertEqual([x['name'] for x in root['elements']], ['Grouping', 'Specimen'])
        self.assertEqual(root['elements'][0]['elements'][0]['name'], 'Label')
        self.assertIsNone(root['elements'][0]['elements'][0]['source'])
        self.assertEqual(root['elements'][1]['source'], 'resources/specimen.fmu')
        self.assertEqual(root['connectors'], [{'name': 'count', 'kind': 'input', 'type': 'UInt64'},
                                              {'name': 'label', 'kind': 'output', 'type': 'String'}])
        self.assertEqual(root['connections'][0], {'startElement': 'Specimen', 'startConnector': 'count',
                                                  'endElement': None, 'endConnector': 'count'})
        self.assertEqual(doc['execution'], doc['peerQualification'])
        self.assertEqual(doc['execution'], 'NOT RUN')
        encoded = export_ssd_description(doc)
        self.assertEqual(import_ssd_description(encoded), doc)
        self.assertEqual(export_ssd_description(import_ssd_description(encoded)), encoded)

    def test_unsupported_version_types_and_structure(self):
        for data in (
            SPECIMEN.replace(b'version="2.0"', b'version="1.0"'),
            SPECIMEN.replace(b'<ssc:UInt64/>', b'<ssc:UInt64 unit="m"/>', 1),
            SPECIMEN.replace(b'<ssc:UInt64/>', b'<ssc:UInt64/><Dimension size="2"/>', 1),
            SPECIMEN.replace(b'<ssc:UInt64/>', b'<ssc:Float64/>', 1),
            SPECIMEN.replace(b'startElement="Specimen"', b'startElement="Unknown"'),
            SPECIMEN.replace(b'endConnector="count"', b'endConnector="unknown"'),
            SPECIMEN.replace(b'kind="input"', b'kind="output"', 1),
            SPECIMEN.replace(b'name="Specimen"', b'name="Grouping"'),
            SPECIMEN.replace(b'<Connections>', b'<Connections><Connection startElement="Specimen" startConnector="count" endConnector="count"/>', 1),
            SPECIMEN.replace(b'<Component name="Label">', b'<Component name="Label"><ParameterBindings/>'),
            SPECIMEN.replace(b'<ssc:String/>', b'<ssc:String/><ssc:String/>', 1),
        ):
            with self.subTest(data=data), self.assertRaises(ProjectError):
                import_ssd_description(data)

    def test_export_rejects_modified_metadata_and_invalid_structure(self):
        doc = import_ssd_description(SPECIMEN)
        for field in ('execution', 'peerQualification'):
            altered = deepcopy(doc)
            altered[field] = 'PASS'
            with self.assertRaises(ProjectError):
                export_ssd_description(altered)
        altered = deepcopy(doc)
        altered['system']['connections'].append(deepcopy(altered['system']['connections'][1]))
        with self.assertRaises(ProjectError):
            export_ssd_description(altered)
        altered = deepcopy(doc)
        altered['system']['elements'][0]['elements'][0]['name'] = ''
        with self.assertRaises(ProjectError):
            export_ssd_description(altered)

    def test_unimplemented_placeholder_and_depth(self):
        data = b'<SystemStructureDescription xmlns="http://ssp-standard.org/SSP1/SystemStructureDescription" version="2.0" name="Sketch"><System name="Root"><Elements><Component name="Placeholder"/></Elements></System></SystemStructureDescription>'
        doc = import_ssd_description(data)
        self.assertEqual(doc['system']['elements'], [{'kind': 'component', 'name': 'Placeholder', 'connectors': [], 'source': None, 'mediaType': None}])
        self.assertEqual(import_ssd_description(export_ssd_description(doc)), doc)
        deep = data.replace(b'<Component name="Placeholder"/>', b'<System name="Nested"><Elements>'*32 + b'<Component name="Leaf"/>' + b'</Elements></System>'*32)
        with self.assertRaises(ProjectError):
            import_ssd_description(deep)


if __name__ == '__main__':
    unittest.main()
