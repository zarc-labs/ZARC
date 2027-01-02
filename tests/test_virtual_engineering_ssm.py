# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest

from engineering.integration.virtual_engineering_project import ProjectError
from engineering.integration.virtual_engineering_ssm import import_ssm_mapping, export_ssm_mapping, preview_ssm_mapping
from engineering.integration.virtual_engineering_ssv_parameters import import_ssv_parameters


MAPPING = b'''<ParameterMapping xmlns="http://ssp-standard.org/SSP1/SystemStructureParameterMapping"
 xmlns:ssc="http://ssp-standard.org/SSP1/SystemStructureCommon" version="2.0">
 <MappingEntry source="width" target="drawing.width" suppressUnitConversion="1"><ssc:LinearTransformation factor="2.00" offset=".25"/></MappingEntry>
 <MappingEntry source="width" target="drawing.reference" suppressUnitConversion="true"/>
 <MappingEntry source="name" target="drawing.name" suppressUnitConversion="true"/>
 <MappingEntry source="width" target="drawing.unknownUnit"/>
 <MappingEntry source="absent" target="drawing.absent" suppressUnitConversion="true"/>
 <MappingEntry source="name" target="drawing.unsupported" suppressUnitConversion="true"><ssc:LinearTransformation/></MappingEntry>
 </ParameterMapping>'''
SSV = b'''<ParameterSet xmlns="http://ssp-standard.org/SSP1/SystemStructureParameterValues" version="2.0" name="Fictional drawing"><Parameters>
 <Parameter name="width"><Real value="1.5"/></Parameter><Parameter name="name"><String value="sample"/></Parameter>
 <Parameter name="unmapped"><Boolean value="true"/></Parameter></Parameters></ParameterSet>'''


class MappingTests(unittest.TestCase):
    def test_roundtrip_preserves_order_fanout_and_explicit_declarations(self):
        doc = import_ssm_mapping(MAPPING)
        self.assertEqual(len(doc['mappings']), 6)
        self.assertEqual(doc['mappings'][0]['transformation'], {'kind': 'linear', 'factor': '2', 'offset': '0.25'})
        self.assertIsNone(doc['mappings'][3]['suppressUnitConversion'])
        self.assertEqual(doc['mappings'][5]['transformation'], {'kind': 'linear', 'factor': None, 'offset': None})
        raw = export_ssm_mapping(doc)
        self.assertEqual(import_ssm_mapping(raw), doc)
        self.assertEqual(export_ssm_mapping(import_ssm_mapping(raw)), raw)
        self.assertEqual(doc['binding'], 'NOT RUN')

    def test_exact_preview_and_incomplete_rows(self):
        source, mapping = import_ssv_parameters(SSV), import_ssm_mapping(MAPPING)
        before = deepcopy((source, mapping))
        report = preview_ssm_mapping(source, mapping)
        self.assertEqual(report['rows'][0]['exactRational'], {'numerator': '13', 'denominator': '4'})
        self.assertEqual(report['rows'][1]['previewValue'], '1.5')
        self.assertEqual(report['rows'][2]['previewValue'], 'sample')
        self.assertEqual([x['status'] for x in report['rows'][3:]], ['TARGET UNIT NOT ASSESSED', 'SOURCE ABSENT', 'UNSUPPORTED SOURCE TYPE FOR LINEAR TRANSFORMATION'])
        self.assertTrue(all(x['previewValue'] is None and x['exactRational'] is None for x in report['rows'][3:]))
        self.assertEqual(report['unmappedSources'], ['unmapped'])
        self.assertEqual(report['binding'], 'NOT RUN')
        self.assertEqual((source, mapping), before)

    def test_refusal_of_unsupported_versions_transformations_and_duplicates(self):
        for raw in (MAPPING.replace(b'version="2.0"', b'version="1.0"'),
                    MAPPING.replace(b'target="drawing.name"', b'target="drawing.width"'),
                    MAPPING.replace(b'<ssc:LinearTransformation/>', b'<ssc:BooleanMappingTransformation/>'),
                    MAPPING.replace(b'factor="2.00"', b'factor="NaN"'),
                    MAPPING.replace(b'suppressUnitConversion="1"', b'suppressUnitConversion="yes"'),
                    MAPPING.replace(b'<ssc:LinearTransformation/>', b'<ssc:LinearTransformation/><ssc:LinearTransformation/>')):
            with self.subTest(raw=raw), self.assertRaises(ProjectError):
                import_ssm_mapping(raw)
        altered = import_ssm_mapping(MAPPING)
        altered['binding'] = 'PASS'
        with self.assertRaises(ProjectError):
            export_ssm_mapping(altered)

    def test_defaults_explicit_false_and_zero_factor(self):
        source = import_ssv_parameters(SSV)
        doc = import_ssm_mapping(MAPPING.replace(b'factor="2.00"', b'factor="0"').replace(b'source="name" target="drawing.unsupported"', b'source="width" target="drawing.unsupported"').replace(b'target="drawing.unknownUnit"/', b'target="drawing.unknownUnit" suppressUnitConversion="0"/'))
        report = preview_ssm_mapping(source, doc)
        self.assertEqual(report['rows'][0]['exactRational'], {'numerator': '1', 'denominator': '4'})
        self.assertEqual(report['rows'][-1]['exactRational'], {'numerator': '3', 'denominator': '2'})
        self.assertIs(doc['mappings'][3]['suppressUnitConversion'], False)
        self.assertEqual(report['rows'][3]['status'], 'TARGET UNIT NOT ASSESSED')


if __name__ == '__main__':
    unittest.main()
