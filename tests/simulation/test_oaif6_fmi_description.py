# SPDX-License-Identifier: Apache-2.0
"""Tests for the FMI 2.0 model-description surface and the FMU container reader.

Every expectation here is a hand-authored document or a hand-written digest. Nothing in this module
instantiates an FMU or runs a solver, so each assertion is about what the descriptor and the
container say, never about what an FMI implementation would do.
"""
import hashlib
import io
import os
import struct
import unittest
import zipfile

from engineering.integration.oaif.edition6_interop_ledger import (
    InteropRefusal, PERMITTED_CONVERSIONS, conversion_factor, load_ledger)
from engineering.simulation.oaif6_fmi_description import (
    DESCRIPTOR, FmiRefusal, MAX_ENTRY, build_fmu_container, model_signature, parse_model_description,
    read_fmu_container, serialize_model_description, tuple_unit_definition, tuple_variable,
    verify_tuple_projection)

ROW_ID = "E6I-15-FMI"
OPEN = ('<?xml version="1.0" encoding="UTF-8"?>\n'
        '<fmiModelDescription fmiVersion="2.0" modelName="Probe" guid="probe-1">\n')
CLOSE = "</fmiModelDescription>\n"
PAIR = '  <CoSimulation modelIdentifier="Probe"/>\n'
#: The one small document whose serialized bytes are pinned, so the emitter is fixed rather than
#: merely equal to itself. Hand-written: canonical element and attribute order, two-space indent,
#: self-closing leaves, LF newlines, 15 lines.
PINNED = (OPEN +
          '  <UnitDefinitions>\n'
          '    <Unit name="1">\n'
          '      <DisplayUnit name="one" displayLabel="1"/>\n'
          '    </Unit>\n'
          '  </UnitDefinitions>\n'
          + PAIR.replace('modelIdentifier="Probe"',
                         'modelIdentifier="Probe" canHandleVariableCommunicationStepSize="true"'
                         ' canGetAndSetFMUstate="false"') +
          '  <DefaultExperiment stopTime="1" stepSize="0.1"/>\n'
          '  <ModelVariables>\n'
          '    <ScalarVariable name="Speed" valueReference="7" causality="output"'
          ' variability="discrete" description="sample">\n'
          '      <Integer start="0" min="0" max="65535"/>\n'
          '    </ScalarVariable>\n'
          '  </ModelVariables>\n' + CLOSE).encode("utf-8")
PINNED_SHA256 = hashlib.sha256(PINNED).hexdigest()
#: The richer document: every admitted container and all five variable types.
RICH = (OPEN +
        '  <ModelOptions canGetAndSetFMUstate="true"/>\n'
        '  <UnitDefinitions>\n'
        '    <Unit name="1"/>\n'
        '    <Unit name="km/h" displayUnit="mph">\n'
        '      <DisplayUnit name="km_per_h" displayLabel="km per hour"/>\n'
        '      <DisplayUnit name="mph" displayLabel="miles per hour"/>\n'
        '    </Unit>\n'
        '  </UnitDefinitions>\n'
        '  <VendorAnnotations>\n'
        '    <Tool name="zarc" version="6">\n'
        '      <Data name="note">\n        authored in this wave\n      </Data>\n'
        '    </Tool>\n'
        '  </VendorAnnotations>\n'
        + PAIR.replace('modelIdentifier="Probe"',
                       'modelIdentifier="Probe" canHandleVariableCommunicationStepSize="true"'
                       ' canGetAndSetFMUstate="true"') +
        '  <ModelExchange modelIdentifier="ProbeMe"/>\n'
        '  <DefaultExperiment startTime="0" stopTime="1" tolerance="0.001" stepSize="0.1"/>\n'
        '  <ModelVariables>\n'
        '    <ScalarVariable name="speed" valueReference="1" causality="output"'
        ' variability="continuous" description="sample">\n'
        '      <Real start="12.5" min="0" max="100" nominal="50" unit="km/h" displayUnit="mph"'
        ' quantity="speed"/>\n'
        '    </ScalarVariable>\n'
        '    <ScalarVariable name="gear" valueReference="2" causality="output" variability="discrete">\n'
        '      <Integer start="3" min="-5" max="8"/>\n'
        '    </ScalarVariable>\n'
        '    <ScalarVariable name="ignition" valueReference="3" causality="input"'
        ' variability="tunable">\n'
        '      <Boolean start="true"/>\n'
        '    </ScalarVariable>\n'
        '    <ScalarVariable name="label" valueReference="4" causality="input" variability="tunable">\n'
        '      <String start="zarc"/>\n'
        '    </ScalarVariable>\n'
        '    <ScalarVariable name="mode" valueReference="5" causality="input" variability="fixed">\n'
        '      <Enumeration start="2" min="0" max="2">\n'
        '        <Value name="level_0" value="0"/>\n'
        '        <Value name="level_1" value="1"/>\n'
        '        <Value name="level_2" value="2"/>\n'
        '      </Enumeration>\n'
        '    </ScalarVariable>\n'
        '  </ModelVariables>\n' + CLOSE).encode("utf-8")
#: Parses cleanly, but its children and attributes are not in the canonical order the emitter writes.
NON_CANONICAL = (OPEN + '  <ModelVariables>\n    <ScalarVariable valueReference="7" name="Speed">\n'
                 '      <Integer/>\n    </ScalarVariable>\n  </ModelVariables>\n' + PAIR
                 + CLOSE).encode("utf-8")


def document(inner: str) -> bytes:
    """A complete descriptor carrying `inner` as its child elements."""
    return (OPEN + inner + CLOSE).encode("utf-8")


def variables(body: str) -> str:
    """One ScalarVariable element, so a law test only has to write the part under test."""
    return ('  <ModelVariables>\n    <ScalarVariable name="v" valueReference="1">\n'
            + body + "\n    </ScalarVariable>\n  </ModelVariables>\n")


def variables_of(model: dict) -> list:
    """The ScalarVariable nodes, which sit inside the single ModelVariables container."""
    return model["ModelVariables"][0]["ScalarVariable"]


def units_of(model: dict) -> list:
    return model.get("UnitDefinitions", [{}])[0].get("Unit", [])


def rebuilt(parsed: dict, members: list) -> dict:
    """A model tree whose ModelVariables container holds exactly `members`."""
    container = dict(parsed["model"]["ModelVariables"][0], ScalarVariable=members)
    return dict(parsed["model"], ModelVariables=[container])


def craft(entries: list) -> bytes:
    """An arbitrary ZIP, so a hostile member name can be put where the reader must meet it."""
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name, body in entries:
            info = zipfile.ZipInfo("placeholder", date_time=(1980, 1, 1, 0, 0, 0))
            # Assigned after construction: ZipInfo's own constructor folds os.sep and os.altsep into
            # "/", so a hostile name has to be set on the instance to reach the archive at all. The
            # backslash shape still does not survive the read path -- asserted where it is tested.
            info.filename = name
            archive.writestr(info, body)
    return stream.getvalue()


def craft_method(name: str, body: bytes, method: int) -> bytes:
    """A member that declares a compression method, so the reader meets one it will not unpack.

    The stdlib writer will happily record ZIP_BZIP2 and friends; it is the FMU reader that
    refuses to accept anything outside the stored/deflate pair, and that law is the point.
    """
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
        info.compress_type = method
        archive.writestr(info, body)
    return stream.getvalue()


def patch_central(raw: bytes, name: str, *, encrypted: bool = False,
                  declared_size: int | None = None) -> bytes:
    """Bend one central-directory record: the header the reader trusts, not the bytes it yields.

    ``ZipInfo`` recomputes ``flag_bits`` and ``file_size`` when the stdlib writer closes a
    member, so an encrypted entry or a lying size cannot be *written*; they have to be patched
    into the archive the way a hostile publisher's ZIP would carry them.
    """
    out = bytearray(raw)
    eocd = raw.rindex(b"PK\x05\x06")
    count = struct.unpack_from("<H", raw, eocd + 10)[0]
    position = struct.unpack_from("<I", raw, eocd + 16)[0]
    hits = 0
    for _ in range(count):
        name_len, extra_len, comment_len = struct.unpack_from("<HHH", raw, position + 28)
        start = position + 46
        if raw[start:start + name_len] == name.encode("utf-8"):
            if encrypted:
                out[position + 8] = raw[position + 8] | 0x01
            if declared_size is not None:
                struct.pack_into("<I", out, position + 24, declared_size)
            hits += 1
        position = start + name_len + extra_len + comment_len
    assert hits == 1, f"central directory carried {hits} records named {name!r}"
    return bytes(out)


def refusal(action):
    """Run an action that must refuse, and hand back the refusal so its reason and text can be read.

    Keeps each law assertion to the two things it states: the token held and the words named in it.
    """
    try:
        action()
    except FmiRefusal as error:
        return error
    raise AssertionError("the surface accepted input it is required to refuse")


class FMIDescriptorReadingTests(unittest.TestCase):
    def test_reads_every_admitted_descriptor_element(self):
        parsed = parse_model_description(RICH)
        model = parsed["model"]
        self.assertEqual([unit["name"] for unit in units_of(model)], ["1", "km/h"])
        self.assertEqual(parsed["fmi_version"], "2.0")
        self.assertEqual(parsed["counts"], {"model_variables": 5, "units_declared": 2,
                                           "implementations": 2})
        self.assertEqual(model["model_name"], "Probe")
        self.assertEqual(model["guid"], "probe-1")
        self.assertEqual(model["ModelOptions"][0]["can_get_and_set_fmu_state"], "true")
        self.assertEqual(model["CoSimulation"][0]["model_identifier"], "Probe")
        self.assertEqual(model["CoSimulation"][0]["can_handle_variable_communication_step_size"], "true")
        self.assertEqual(model["CoSimulation"][0]["can_get_and_set_fmu_state"], "true")
        self.assertEqual(model["ModelExchange"][0]["model_identifier"], "ProbeMe")
        self.assertEqual(model["DefaultExperiment"][0]["tolerance"], "0.001")
        self.assertEqual(model["VendorAnnotations"][0]["Tool"][0]["tool_version"], "6")
        self.assertEqual(model["VendorAnnotations"][0]["Tool"][0]["Data"][0]["text"],
                         "authored in this wave")
        self.assertEqual(parsed["document_sha256"], hashlib.sha256(RICH).hexdigest())
        for field in ("instantiation", "solver_execution", "schema_validation", "acceptance"):
            self.assertEqual(parsed[field], "NOT RUN", field)
        self.assertEqual(parsed["scope"], "DESCRIPTOR_METADATA_ONLY_NO_C_INTERFACE")
        self.assertEqual(parsed["schema"], "zarc.fmi2.model-description/1")

    def test_reads_the_optional_descriptive_root_attributes(self):
        raw = ('<?xml version="1.0"?>\n<fmiModelDescription fmiVersion="2.0.1" modelName="Probe"'
               ' guid="{8a4b-1}" description="a probe" author="ZARC" version="7"'
               ' generationTool="zarc-emit" generationDateAndTime="2026-12-30T00:00:00"'
               ' variableNamingConvention="structured" numberOfEventIndicators="2">\n'
               + PAIR + variables('      <Real/>\n') + CLOSE).encode("utf-8")
        model = parse_model_description(raw)["model"]
        self.assertEqual(model["fmi_version"], "2.0.1")
        self.assertEqual((model["description"], model["author"], model["revision"]),
                         ("a probe", "ZARC", "7"))
        self.assertEqual(model["generation_tool"], "zarc-emit")
        self.assertEqual(model["number_of_event_indicators"], "2")
        self.assertEqual(model["variable_naming_convention"], "structured")

    def test_reads_each_typed_variable_and_its_domain(self):
        model = parse_model_description(RICH)["model"]
        typed = {item["name"]: item["type"] for item in variables_of(model)}
        self.assertEqual({name: item["element"] for name, item in typed.items()},
                         {"speed": "Real", "gear": "Integer", "ignition": "Boolean",
                          "label": "String", "mode": "Enumeration"})
        real = typed["speed"]
        self.assertEqual((real["start"], real["min"], real["max"], real["nominal"]),
                         ("12.5", "0", "100", "50"))
        self.assertEqual((real["unit"], real["display_unit"], real["quantity"]),
                         ("km/h", "mph", "speed"))
        self.assertEqual((typed["gear"]["start"], typed["gear"]["min"], typed["gear"]["max"]),
                         ("3", "-5", "8"))
        self.assertEqual(typed["ignition"]["start"], "true")
        self.assertEqual(typed["label"]["start"], "zarc")
        self.assertEqual([item["name"] for item in typed["mode"]["Value"]],
                         ["level_0", "level_1", "level_2"])
        self.assertEqual([item["value"] for item in typed["mode"]["Value"]], ["0", "1", "2"])
        kmh = next(unit for unit in units_of(model) if unit["name"] == "km/h")
        display = {item["name"]: item["display_label"] for item in kmh["DisplayUnit"]}
        self.assertEqual(display, {"km_per_h": "km per hour", "mph": "miles per hour"})
        self.assertEqual(kmh["display_unit"], "mph")

    def test_absent_causality_and_variability_are_recorded_as_defaults(self):
        parsed = parse_model_description(document(PAIR + variables('      <Integer start="1"/>\n')))
        variable = variables_of(parsed["model"])[0]
        self.assertEqual((variable["causality"], variable["variability"]), ("local", "continuous"))
        self.assertIn("causality and variability", " ".join(parsed["normalizations"]))
        self.assertTrue(parsed["normalizations"])

    def test_refuses_attributes_outside_the_2_0_subset(self):
        cases = [('  <ModelVariables>\n    <ScalarVariable name="v" valueReference="1"'
                  ' canHandleHotPatch="true">\n      <Real/>\n    </ScalarVariable>\n'
                  '  </ModelVariables>\n', "canHandleHotPatch"),
                 (variables('      <String mapping="none"/>\n'), "mapping"),
                 (variables('      <Real default="1"/>\n'), "default")]
        for inner, named in cases:
            with self.subTest(named=named):
                with self.assertRaises(FmiRefusal) as caught:
                    parse_model_description(document(PAIR + inner))
                self.assertEqual(caught.exception.reason, "ATTRIBUTE_UNKNOWN")
                self.assertIn("@" + named, str(caught.exception))
                self.assertIn("ignored attribute is a", str(caught.exception))
        with self.assertRaises(FmiRefusal) as caught:
            parse_model_description(document('  <CoSimulation modelIdentifier="Probe"'
                                             ' canRunAsModel="true"/>\n' + variables('      <Real/>\n')))
        self.assertEqual(caught.exception.reason, "ATTRIBUTE_UNKNOWN")
        self.assertIn("@canRunAsModel", str(caught.exception))

    def test_refuses_elements_outside_the_subset_by_name(self):
        cases = [('  <Documentation>\n    <Title>prose</Title>\n  </Documentation>\n',
                  "ELEMENT_OUT_OF_SUBSET"),
                 ('  <LogCategories/>\n', "ELEMENT_OUT_OF_SUBSET"),
                 ('  <Outputs/>\n', "ELEMENT_OUT_OF_SUBSET"),
                 ('  <UnitDefinitions>\n    <Unit name="km/h">\n      <DisplayUnit name="mph"/>\n'
                  '      <SIUnit kind="speed"/>\n    </Unit>\n  </UnitDefinitions>\n',
                  "UNIT_BASE_DIMENSIONS_UNMODELED"),
                 (variables('      <Real2/>\n'), "ELEMENT_OUT_OF_SUBSET"),
                 (variables('      <Real><DisplayUnit name="mph"/></Real>\n'),
                  "ELEMENT_OUT_OF_SUBSET"),
                 (variables('      <Real/><Integer/>\n'), "TYPED_CHILD_AMBIGUOUS"),
                 (variables('      <Constant/>\n'), "ELEMENT_OUT_OF_SUBSET"),
                 (variables('      <Real value="1"/>\n'), "ATTRIBUTE_UNKNOWN")]
        for inner, token in cases:
            with self.subTest(token=token):
                with self.assertRaises(FmiRefusal) as caught:
                    parse_model_description(document(PAIR + inner))
                self.assertEqual(caught.exception.reason, token)
        for named in ("Documentation", "Annotations", "ModelStructure"):
            with self.subTest(element=named):
                with self.assertRaises(FmiRefusal) as caught:
                    parse_model_description(document(PAIR + variables('      <Real/>\n').replace(
                        "  <ModelVariables>", "  <%s/>\n  <ModelVariables>" % named)))
                self.assertEqual(caught.exception.reason, "ELEMENT_OUT_OF_SUBSET")
                self.assertIn(named, str(caught.exception))

    def test_refuses_namespaced_and_foreign_root_documents(self):
        prefixed = (OPEN.replace('<fmiModelDescription ',
                                 '<fmiModelDescription xmlns:fmi3="http://fmi-standard.org/" ')
                    + '  <CoSimulation modelIdentifier="Probe"/>\n'
                    + variables('      <Real fmi3:description="x"/>\n') + CLOSE).encode("utf-8")
        for raw, token in ((b'<?xml version="1.0"?><modelDescription'
                            b' xmlns="http://fmi-standard.org"/>', "NAMESPACE_UNSUPPORTED"),
                           (b'<?xml version="1.0"?><ModelDescription/>', "ROOT_ELEMENT"),
                           (b"", "XML_SIZE"), (b"not xml at all", "XML_INVALID"),
                           (b"<", "XML_INVALID"),
                           (b'<!DOCTYPE fmiModelDescription [<!ENTITY x "y">]>\n' + OPEN.encode()
                            + CLOSE.encode(), "DTD_REFUSED"),
                           (OPEN.encode("utf-16"), "XML_NOT_UTF8"),
                           (OPEN.encode() + variables('      <Real/>\n').encode()
                            + b'  <CoSimulation modelIdentifier="Probe"/>', "XML_INVALID"),
                           (prefixed, "ATTRIBUTE_UNKNOWN")):
            with self.subTest(token=token):
                with self.assertRaises(FmiRefusal) as caught:
                    parse_model_description(raw)
                self.assertEqual(caught.exception.reason, token)
        with self.assertRaises(FmiRefusal) as caught:
            parse_model_description(prefixed)
        self.assertIn("fmi-standard.org", str(caught.exception))
        with self.assertRaises(FmiRefusal) as caught:
            parse_model_description("x" * (1024 * 1024 + 8))
        self.assertEqual(caught.exception.reason, "XML_SIZE")
        many = ('  <ModelVariables>\n' + "".join(
            '    <ScalarVariable name="v%d" valueReference="%d">\n      <Real/>\n'
            '    </ScalarVariable>\n' % (index, index) for index in range(5000))
            + '  </ModelVariables>\n')
        with self.assertRaises(FmiRefusal) as caught:
            parse_model_description(document(PAIR + many))
        self.assertEqual(caught.exception.reason, "XML_ELEMENT_BUDGET")
        with self.assertRaises(FmiRefusal) as caught:
            parse_model_description(document(PAIR + variables('      <Real/>\n      <Real/>\n')))
        self.assertEqual(caught.exception.reason, "TYPED_CHILD_AMBIGUOUS")

    def test_refuses_non_2_x_version_naming_both_versions(self):
        for version in ("1.0", "3.0", "2", "2.1.0.1", "2.0-alpha"):
            raw = ('<?xml version="1.0"?>\n<fmiModelDescription fmiVersion="%s" modelName="Probe"'
                   ' guid="probe-1">\n' % version + PAIR + variables('      <Real/>\n')
                   + CLOSE).encode("utf-8")
            with self.subTest(version=version):
                with self.assertRaises(FmiRefusal) as caught:
                    parse_model_description(raw)
                self.assertEqual(caught.exception.reason, "FMI_VERSION_UNSUPPORTED")
                self.assertIn(version, str(caught.exception))
                self.assertIn("2.0", str(caught.exception))
                self.assertIn("3.0", str(caught.exception))
        for version in ("2.0", "2.0.1", "2.0.4"):
            raw = ('<?xml version="1.0"?>\n<fmiModelDescription fmiVersion="%s" modelName="Probe"'
                   ' guid="probe-1">\n' % version + PAIR + variables('      <Real/>\n')
                   + CLOSE).encode("utf-8")
            with self.subTest(accepted=version):
                self.assertEqual(parse_model_description(raw)["fmi_version"], version)

    def test_refuses_a_capability_declared_twice_with_two_values(self):
        raw = document('  <ModelOptions canGetAndSetFMUstate="true"/>\n'
                       '  <CoSimulation modelIdentifier="Probe" canGetAndSetFMUstate="false"/>\n'
                       + variables('      <Real/>\n'))
        with self.assertRaises(FmiRefusal) as caught:
            parse_model_description(raw)
        self.assertEqual(caught.exception.reason, "OPTION_CONFLICT")
        self.assertIn("canGetAndSetFMUstate", str(caught.exception))
        self.assertIn("ModelOptions", str(caught.exception))
        agreed = raw.decode().replace('canGetAndSetFMUstate="false"', 'canGetAndSetFMUstate="true"')
        self.assertEqual(parse_model_description(agreed.encode())["counts"]["model_variables"], 1)

    def test_refuses_implementation_without_a_model_identifier(self):
        for inner, token in ((variables('      <Real/>\n'), "IMPLEMENTATION_ABSENT"),
                             ('  <CoSimulation/>\n' + variables('      <Real/>\n'),
                              "ATTRIBUTE_MISSING"),
                             ('  <CoSimulation modelIdentifier="Pro be"/>\n'
                              + variables('      <Real/>\n'), "MODEL_IDENTIFIER_INVALID"),
                             ('  <CoSimulation modelIdentifier="Probe.a"/>\n'
                              + variables('      <Real/>\n'), "MODEL_IDENTIFIER_INVALID"),
                             ('  <CoSimulation modelIdentifier="Probe"/>\n', "CHILD_CARDINALITY"),
                             (variables('      <Real>\n        <Integer/>\n      </Real>\n'),
                              "ELEMENT_OUT_OF_SUBSET")):
            with self.subTest(token=token):
                with self.assertRaises(FmiRefusal) as caught:
                    parse_model_description(document(inner))
                self.assertEqual(caught.exception.reason, token)


class FMI20LawTests(unittest.TestCase):
    pair = PAIR

    def parsed(self, body, causality, variability, extra=""):
        inner = (self.pair + '  <ModelVariables>\n    <ScalarVariable name="v" valueReference="1"'
                 + (f' causality="{causality}"' if causality else "")
                 + (f' variability="{variability}"' if variability else "") + extra + ">\n"
                 + body + "\n    </ScalarVariable>\n  </ModelVariables>\n")
        return parse_model_description(document(inner))

    def test_refuses_causality_variability_pairs_the_spec_forbids(self):
        forbidden = [("structuralParameter", "continuous"), ("structuralParameter", "tunable"),
                     ("structuralParameter", "discrete"), ("input", "constant"),
                     ("output", "constant"), ("calculatedParameter", "constant")]
        for causality, variability in forbidden:
            with self.subTest(pair=(causality, variability)):
                with self.assertRaises(FmiRefusal) as caught:
                    self.parsed('      <Real/>\n', causality, variability)
                self.assertEqual(caught.exception.reason, "CAUSALITY_VARIABILITY_FORBIDDEN")
                self.assertIn(causality, str(caught.exception))
                self.assertIn(variability, str(caught.exception))
        self.assertEqual(self.parsed('      <Real start="1"/>\n', "structuralParameter", "fixed")
                         ["model"]["ModelVariables"][0]["ScalarVariable"][0]["causality"],
                         "structuralParameter")
        self.parsed('      <Real/>\n', "local", "constant")
        self.parsed('      <Real start="1"/>\n', "output", "fixed")
        self.parsed('      <Real/>\n', "calculatedParameter", "tunable")
        self.parsed('      <Real/>\n', None, None)

    def test_refuses_causality_words_from_other_fmi_versions(self):
        for causality, named in (("microstepParameter", "FMI 3.0"), ("parameter", "FMI 1.0")):
            with self.subTest(causality=causality):
                with self.assertRaises(FmiRefusal) as caught:
                    self.parsed('      <Real/>\n', causality, "continuous")
                self.assertEqual(caught.exception.reason, "ENUM_VALUE_UNKNOWN")
                self.assertIn(named, str(caught.exception))
        with self.assertRaises(FmiRefusal) as caught:
            self.parsed('      <Real/>\n', "output", "parameter")
        self.assertEqual(caught.exception.reason, "ENUM_VALUE_UNKNOWN")

    def test_refuses_duplicate_variable_names_and_value_references(self):
        pair = self.pair + ('  <ModelVariables>\n'
                            '    <ScalarVariable name="v" valueReference="1">\n      <Real/>\n'
                            '    </ScalarVariable>\n    <ScalarVariable name="v"'
                            ' valueReference="2">\n      <Real/>\n    </ScalarVariable>\n'
                            '  </ModelVariables>\n')
        with self.assertRaises(FmiRefusal) as caught:
            parse_model_description(document(pair))
        self.assertEqual(caught.exception.reason, "DUPLICATE_VARIABLE_NAME")
        self.assertIn("valueReference 1", str(caught.exception))
        references_only = pair.replace('<ScalarVariable name="v" valueReference="2">',
                                       '<ScalarVariable name="w" valueReference="1">')
        with self.assertRaises(FmiRefusal) as caught:
            parse_model_description(document(references_only))
        self.assertEqual(caught.exception.reason, "DUPLICATE_VALUE_REFERENCE")
        self.assertIn("'v'", str(caught.exception))
        self.assertNotEqual(pair, references_only)

    def test_refuses_a_duplicated_unit_or_display_unit_name(self):
        inner = ('  <UnitDefinitions>\n    <Unit name="km/h"/>\n    <Unit name="km/h"/>\n'
                 '  </UnitDefinitions>\n' + self.pair + variables('      <Real/>\n'))
        with self.assertRaises(FmiRefusal) as caught:
            parse_model_description(document(inner))
        self.assertEqual(caught.exception.reason, "DUPLICATE_CHILD_NAME")
        self.assertIn("km/h", str(caught.exception))
        display = ('  <UnitDefinitions>\n    <Unit name="km/h">\n'
                   '      <DisplayUnit name="mph" displayLabel="a"/>\n'
                   '      <DisplayUnit name="mph" displayLabel="b"/>\n    </Unit>\n'
                   '  </UnitDefinitions>\n' + self.pair + variables('      <Real/>\n'))
        with self.assertRaises(FmiRefusal) as caught:
            parse_model_description(document(display))
        self.assertEqual(caught.exception.reason, "DUPLICATE_CHILD_NAME")

    def test_refuses_start_outside_the_declared_interval(self):
        for body, token in (('      <Real start="150" min="0" max="100"/>\n', "START_OUTSIDE_BOUNDS"),
                            ('      <Real start="-5" min="0" max="100"/>\n', "START_OUTSIDE_BOUNDS"),
                            ('      <Real min="100" max="0"/>\n', "BOUNDS_INVERTED"),
                            ('      <Integer start="9" min="0" max="8"/>\n', "START_OUTSIDE_BOUNDS"),
                            ('      <Integer min="-1" max="-9"/>\n', "BOUNDS_INVERTED"),
                            ('      <Enumeration start="3">\n        <Value name="off" value="0"/>\n'
                             '      </Enumeration>\n', "ENUMERATION_START_UNDECLARED")):
            with self.subTest(token=token):
                with self.assertRaises(FmiRefusal) as caught:
                    self.parsed(body, "output", "continuous")
                self.assertEqual(caught.exception.reason, token)
        self.parsed('      <Real start="150" unbounded="true"/>\n', "output", "continuous")
        self.parsed('      <Enumeration start="1">\n        <Value name="off" value="0"/>\n'
                    '        <Value name="on" value="1"/>\n      </Enumeration>\n',
                    "output", "continuous")
        with self.assertRaises(FmiRefusal) as caught:
            self.parsed('      <Enumeration start="1">\n        <Value name="off" value="0"/>\n'
                        '        <Value name="on" value="0"/>\n      </Enumeration>\n',
                        "output", "continuous")
        self.assertEqual(caught.exception.reason, "ENUMERATION_VALUE_DUPLICATE")

    def test_refuses_a_fixed_variable_without_a_start_value(self):
        with self.assertRaises(FmiRefusal) as caught:
            self.parsed('      <Integer min="0" max="8"/>\n', "output", "fixed")
        self.assertEqual(caught.exception.reason, "START_REQUIRED_FOR_FIXED")
        self.assertIn("undefined", str(caught.exception))
        self.parsed('      <Integer start="4" min="0" max="8"/>\n', "output", "fixed")

    def test_refuses_unit_references_that_resolve_to_nothing(self):
        for body, token in (('      <Real unit="km/h"/>\n', "UNIT_UNDEFINED"),
                            ('      <Real unit="km/h" displayUnit="mph"/>\n', "UNIT_UNDEFINED"),
                            ('      <Real displayUnit="mph"/>\n', "DISPLAY_UNIT_WITHOUT_UNIT"),
                            ('      <Integer unit="1"/>\n', "ATTRIBUTE_UNKNOWN")):
            with self.subTest(token=token):
                with self.assertRaises(FmiRefusal) as caught:
                    self.parsed(body, "output", "continuous")
                self.assertEqual(caught.exception.reason, token)
                if token == "UNIT_UNDEFINED":
                    self.assertIn("refuses rather than dropping", str(caught.exception))
        declared = ('  <UnitDefinitions>\n    <Unit name="km/h">\n'
                    '      <DisplayUnit name="km_per_h" displayLabel="km/h"/>\n    </Unit>\n'
                    '  </UnitDefinitions>\n')
        with self.assertRaises(FmiRefusal) as caught:
            parse_model_description(document(declared + self.pair
                                             + variables('      <Real unit="km/h" displayUnit="mph"/>\n')))
        self.assertEqual(caught.exception.reason, "DISPLAY_UNIT_UNDEFINED")
        self.assertIn("km_per_h", str(caught.exception))
        parse_model_description(document(declared + self.pair
                                         + variables('      <Real unit="km/h"'
                                                     ' displayUnit="km_per_h"/>\n')))

    def test_refuses_non_2_0_boolean_spellings_and_oversized_references(self):
        for body in ('      <Boolean start="1"/>\n', '      <Boolean start="TRUE"/>\n'):
            with self.subTest(body=body):
                with self.assertRaises(FmiRefusal) as caught:
                    self.parsed(body, "input", "tunable")
                self.assertEqual(caught.exception.reason, "BOOLEAN_SPELLING")
        self.parsed('      <Boolean start="false"/>\n', "input", "tunable")
        for reference, token in ((str(2**32), "ATTRIBUTE_RANGE"), ("+1", "ATTRIBUTE_VALUE_INVALID"),
                                 ("-1", "ATTRIBUTE_VALUE_INVALID"), ("01", "ATTRIBUTE_VALUE_INVALID")):
            with self.subTest(reference=reference):
                raw = document(self.pair + '  <ModelVariables>\n    <ScalarVariable name="v"'
                               ' valueReference="' + reference + '">\n      <Real/>\n'
                               '    </ScalarVariable>\n  </ModelVariables>\n')
                with self.assertRaises(FmiRefusal) as caught:
                    parse_model_description(raw)
                self.assertEqual(caught.exception.reason, token)

    def test_refuses_a_co_simulation_only_attribute_on_model_exchange(self):
        inner = ('  <ModelExchange modelIdentifier="Probe"/>\n  <ModelVariables>\n'
                 '    <ScalarVariable name="v" valueReference="1"'
                 ' canHandleMultipleSetPerTimeInstant="true">\n      <Real/>\n'
                 '    </ScalarVariable>\n  </ModelVariables>\n')
        with self.assertRaises(FmiRefusal) as caught:
            parse_model_description(document(inner))
        self.assertEqual(caught.exception.reason, "CS_ONLY_ATTRIBUTE")
        both = document('  <CoSimulation modelIdentifier="Probe"/>\n  <ModelExchange'
                        ' modelIdentifier="Probe"/>\n  <ModelVariables>\n    <ScalarVariable'
                        ' name="v" valueReference="1" canHandleMultipleSetPerTimeInstant="true">\n'
                        '      <Real/>\n    </ScalarVariable>\n  </ModelVariables>\n')
        self.assertEqual(parse_model_description(both)["counts"]["implementations"], 2)

    def test_refuses_an_empty_experiment_interval_and_unknown_naming_convention(self):
        with self.assertRaises(FmiRefusal) as caught:
            parse_model_description(document(self.pair
                                             + '  <DefaultExperiment startTime="1" stopTime="1"/>\n'
                                             + variables('      <Real/>\n')))
        self.assertEqual(caught.exception.reason, "EXPERIMENT_INTERVAL_EMPTY")
        with self.assertRaises(FmiRefusal) as caught:
            parse_model_description(('<?xml version="1.0"?>\n<fmiModelDescription fmiVersion="2.0"'
                                     ' modelName="Probe" guid="probe-1"'
                                     ' variableNamingConvention="structured2">\n' + self.pair
                                     + variables('      <Real/>\n') + CLOSE).encode("utf-8"))
        self.assertEqual(caught.exception.reason, "ENUM_VALUE_UNKNOWN")
        with self.assertRaises(FmiRefusal) as caught:
            parse_model_description(document(self.pair
                                             + '  <DefaultExperiment startTime="0"/>\n'
                                             + variables('      <Real name="v2"/>\n')))
        self.assertEqual(caught.exception.reason, "ATTRIBUTE_UNKNOWN")

    def test_refuses_a_missing_required_root_attribute(self):
        for raw, named in ((b'<?xml version="1.0"?>\n<fmiModelDescription fmiVersion="2.0"'
                            b' guid="probe-1">\n' + self.pair.encode()
                            + variables('      <Real/>\n').encode() + CLOSE.encode(), "modelName"),
                           (b'<?xml version="1.0"?>\n<fmiModelDescription modelName="Probe"'
                            b' guid="probe-1">\n' + self.pair.encode()
                            + variables('      <Real/>\n').encode() + CLOSE.encode(), "fmiVersion"),
                           (OPEN.encode() + b'  <ModelVariables>\n    <ScalarVariable'
                            b' name="v">\n      <Real/>\n    </ScalarVariable>\n  </ModelVariables>\n'
                            + CLOSE.encode(), "valueReference")):
            with self.subTest(named=named):
                with self.assertRaises(FmiRefusal) as caught:
                    parse_model_description(raw)
                self.assertEqual(caught.exception.reason, "ATTRIBUTE_MISSING")
                self.assertIn(named, str(caught.exception))


class FMIRoundTripTests(unittest.TestCase):
    def test_pinned_bytes_are_reproduced_exactly(self):
        parsed = parse_model_description(PINNED)
        emitted = serialize_model_description(parsed)
        self.assertEqual(emitted, PINNED)
        self.assertEqual(len(PINNED.splitlines()), 15)
        self.assertEqual(emitted.count(b"\n"), 15)
        self.assertEqual(emitted.splitlines()[0], b'<?xml version="1.0" encoding="UTF-8"?>')
        self.assertEqual(PINNED_SHA256, hashlib.sha256(emitted).hexdigest())
        self.assertEqual(PINNED_SHA256, parsed["document_sha256"])

    def test_round_trip_holds_attribute_sets_and_variable_lists(self):
        first = parse_model_description(RICH)
        emitted = serialize_model_description(first)
        self.assertEqual(emitted, RICH)
        second = parse_model_description(emitted)
        self.assertEqual(first["model"], second["model"])
        self.assertEqual(model_signature(first), model_signature(second))
        self.assertEqual(second["document_sha256"], hashlib.sha256(RICH).hexdigest())
        signature = model_signature(first)
        self.assertEqual(signature["variable_count"], 5)
        self.assertEqual(signature["variables"][0][:5],
                         ("speed", "1", "output", "continuous", "Real"))
        self.assertEqual(signature["variables"][0][5],
                         ("12.5", "0", "100", "50", "km/h", "mph", "speed"))
        self.assertEqual(signature["variables"][4][5][:2], ("2", "0"))
        self.assertEqual(signature["attribute_sets"]["fmiModelDescription"],
                         ["fmi_version", "guid", "model_name"])
        self.assertEqual(signature["attribute_sets"]["fmiModelDescription/ModelVariables"
                                                   "/ScalarVariable[]"],
                         ["causality", "description", "name", "value_reference", "variability"])
        self.assertEqual(signature["attribute_sets"]["fmiModelDescription/ModelVariables"
                                                   "/ScalarVariable[]/Real"],
                         ["display_unit", "max", "min", "nominal", "quantity", "start", "unit"])
        self.assertEqual(signature["attribute_sets"]["fmiModelDescription/UnitDefinitions/Unit"],
                         ["display_unit", "name"])

    def test_reordered_document_parses_to_the_same_model(self):
        reordered = (OPEN + '  <ModelVariables>\n'
                     '    <ScalarVariable valueReference="7" name="Speed" description="sample"'
                     ' variability="discrete" causality="output">\n'
                     '      <Integer max="65535" min="0" start="0"/>\n    </ScalarVariable>\n'
                     '  </ModelVariables>\n'
                     '  <DefaultExperiment stepSize="0.1" stopTime="1"/>\n'
                     '  <CoSimulation canGetAndSetFMUstate="false"'
                     ' canHandleVariableCommunicationStepSize="true" modelIdentifier="Probe"/>\n'
                     '  <UnitDefinitions>\n    <Unit name="1">\n'
                     '      <DisplayUnit displayLabel="1" name="one"/>\n    </Unit>\n'
                     '  </UnitDefinitions>\n' + CLOSE).encode("utf-8")
        first = parse_model_description(PINNED)
        second = parse_model_description(reordered)
        self.assertEqual(first["model"], second["model"])
        self.assertNotEqual(first["document_sha256"], second["document_sha256"])
        self.assertEqual(serialize_model_description(second), PINNED)
        self.assertEqual(model_signature(first), model_signature(second))
        self.assertEqual(model_signature(first)["variables"], model_signature(second)["variables"])

    def test_emission_escapes_markup_in_text_and_attributes(self):
        inner = ('  <VendorAnnotations>\n    <Tool name="a&quot;b &lt;c&gt; d">\n'
                 '      <Data name="note">&lt;not an element&gt; &amp; more</Data>\n    </Tool>\n'
                 '  </VendorAnnotations>\n' + PAIR + variables('      <Real/>\n'))
        parsed = parse_model_description(document(inner))
        emitted = serialize_model_description(parsed)
        self.assertEqual(parse_model_description(emitted)["model"], parsed["model"])
        self.assertEqual(emitted, serialize_model_description(parse_model_description(emitted)))
        self.assertIn(b"&lt;not an element&gt; &amp; more", emitted)
        self.assertIn(b'a&quot;b &lt;c&gt; d', emitted)
        self.assertEqual(parsed["model"]["VendorAnnotations"][0]["Tool"][0]["Data"][0]["text"],
                         "<not an element> & more")

    def test_refuses_text_where_the_grammar_forbids_it(self):
        with self.assertRaises(FmiRefusal) as caught:
            parse_model_description(document('  <CoSimulation modelIdentifier="Probe">\n'
                                             '      stray text\n  </CoSimulation>\n'
                                             + variables('      <Real/>\n')))
        self.assertEqual(caught.exception.reason, "TEXT_UNEXPECTED")
        with self.assertRaises(FmiRefusal) as caught:
            parse_model_description(document(PAIR
                                             + '  <VendorAnnotations>\n    <Tool name="zarc">\n'
                                             '      <Data name="a">one<Extra/>two</Data>\n'
                                             '    </Tool>\n  </VendorAnnotations>\n'
                                             + variables('      <Real/>\n')))
        self.assertEqual(caught.exception.reason, "TEXT_CHILD_FORBIDDEN")
        self.assertIn("mixes text and child elements", str(caught.exception))
        with self.assertRaises(FmiRefusal) as caught:
            parse_model_description(document(PAIR
                                             + '  <VendorAnnotations>\n    <Tool name="zarc">\n'
                                             '      <Data name="a">one</Data>\n'
                                             '      stray text\n    </Tool>\n  </VendorAnnotations>\n'
                                             + variables('      <Real/>\n')))
        self.assertEqual(caught.exception.reason, "TEXT_UNEXPECTED")
        self.assertIn("after a child element", str(caught.exception))

    def test_signature_and_serialization_refuse_a_foreign_shape(self):
        for bad, token in (({"model_name": "Probe"}, "MODEL_SHAPE"),
                           ([], "MODEL_SHAPE"), (b"bytes", "MODEL_SHAPE")):
            with self.subTest(token=token):
                with self.assertRaises(FmiRefusal) as caught:
                    serialize_model_description(bad)
                self.assertEqual(caught.exception.reason, token)
        parsed = parse_model_description(PINNED)
        self.assertEqual(serialize_model_description(parsed["model"]), PINNED)
        self.assertEqual(sorted(model_signature(parsed)),
                         ["attribute_sets", "variable_count", "variables"])


class FMUContainerTests(unittest.TestCase):
    def setUp(self):
        self.model = parse_model_description(PINNED)
        self.container = build_fmu_container(self.model, platform="linux64",
                                            sources=(("sources/note.txt", "no native build ran"),))

    def test_container_round_trip_names_the_descriptor_and_the_empty_binary_slot(self):
        report = read_fmu_container(self.container, platform="linux64")
        self.assertEqual(report["schema"], "zarc.fmi2.fmu-container/1")
        self.assertEqual(report["entry_count"], 2)
        self.assertEqual([item["path"] for item in report["entries"]],
                         [DESCRIPTOR, "sources/note.txt"])
        self.assertEqual(report["model_description_sha256"], PINNED_SHA256)
        self.assertEqual(report["container_sha256"], hashlib.sha256(self.container).hexdigest())
        note = report["entries"][1]
        self.assertEqual(note["sha256"], hashlib.sha256(b"no native build ran").hexdigest())
        self.assertEqual(note["bytes"], len(b"no native build ran"))
        slot = report["binary_slot"]
        self.assertEqual(slot["path"], "binaries/linux64/Probe.so")
        self.assertFalse(slot["present"])
        self.assertEqual(slot["status"], "ABSENT_NOT_BUILT")
        self.assertIn("no native build", slot["reason"])
        self.assertEqual(report["native_library"], "ABSENT_NOT_BUILT")
        self.assertEqual(report["c_interface"], "NOT_IMPLEMENTED")
        self.assertEqual(report["instantiation"], "NOT RUN")
        self.assertEqual(report["scope"], "CONTAINER_LAYOUT_AND_DIGESTS_ONLY")
        self.assertEqual(report["descriptor"]["model_identifier"], "Probe")
        self.assertEqual(report["descriptor"]["fmi_version"], "2.0")
        self.assertTrue(report["layout"].endswith("binary slot named and empty"))
        self.assertNotIn("binaries/", " ".join(item["path"] for item in report["entries"]))

    def test_container_bytes_and_manifest_are_deterministic(self):
        again = build_fmu_container(self.model, platform="linux64",
                                    sources=(("sources/note.txt", "no native build ran"),))
        self.assertEqual(again, self.container)
        self.assertEqual(read_fmu_container(self.container)["entries"],
                         read_fmu_container(again)["entries"])
        self.assertEqual([item["path"] for item in read_fmu_container(again)["entries"]],
                         sorted(item["path"] for item in read_fmu_container(again)["entries"]))
        with zipfile.ZipFile(io.BytesIO(self.container)) as archive:
            self.assertEqual(sorted(archive.namelist()),
                             [item["path"] for item in read_fmu_container(again)["entries"]])
            self.assertEqual(archive.read(DESCRIPTOR), PINNED)

    def test_a_pinned_descriptor_digest_refuses_a_substituted_member(self):
        # fmi:757 DESCRIPTOR_DIGEST, repaired in wave C. The manifest arm was the whole guard and it
        # compared sha256_hex(body) against a manifest entry built from that same body, so no archive
        # -- patched, truncated or rebuilt -- could falsify it. That arm stays as the serialization
        # self-check it honestly is; the input law is now the caller's pin. RICH is canonical for its
        # own tree, so a container rebuilt around it passes parse and DESCRIPTOR_CANONICAL alike and
        # only a pinned digest can name the swap.
        rich_sha256 = hashlib.sha256(RICH).hexdigest()
        swapped = craft([(DESCRIPTOR, RICH), ("sources/note.txt", b"no native build ran")])
        with zipfile.ZipFile(io.BytesIO(swapped)) as archive:
            self.assertEqual(archive.read(DESCRIPTOR), RICH)
        self.assertEqual(serialize_model_description(parse_model_description(RICH)["model"]), RICH)
        caught = refusal(lambda: read_fmu_container(swapped, pinned_descriptor_sha256=PINNED_SHA256))
        self.assertEqual(caught.reason, "DESCRIPTOR_DIGEST")
        self.assertIn(rich_sha256, str(caught))
        self.assertIn(PINNED_SHA256, str(caught))
        mismatched = refusal(lambda: read_fmu_container(self.container,
                                                        pinned_descriptor_sha256="0" * 64))
        self.assertEqual(mismatched.reason, "DESCRIPTOR_DIGEST")
        # Positive controls: the pin that matches accepts, and a caller that pins nothing keeps the
        # behaviour the wave-B suite already pinned for this reader.
        report = read_fmu_container(swapped, pinned_descriptor_sha256=rich_sha256)
        self.assertEqual(report["model_description_sha256"], rich_sha256)
        self.assertEqual(report["descriptor"]["model_identifier"], "Probe")
        self.assertEqual(read_fmu_container(swapped)["model_description_sha256"], rich_sha256)
        self.assertEqual(read_fmu_container(self.container,
                                            pinned_descriptor_sha256=PINNED_SHA256)["entries"],
                         read_fmu_container(self.container)["entries"])

    def test_container_records_a_foreign_binary_entry_without_loading_it(self):
        with_binary = craft([(DESCRIPTOR, PINNED), ("binaries/linux64/Probe.so", b"\x7fELF stand-in")])
        report = read_fmu_container(with_binary, platform="linux64")
        slot = report["binary_slot"]
        self.assertTrue(slot["present"])
        self.assertEqual(slot["status"], "PRESENT_READ_NOT_LOADED")
        self.assertIn("never loads it", slot["reason"])
        self.assertEqual(report["native_library"], "PRESENT_READ_NOT_LOADED")
        self.assertEqual(report["c_interface"], "NOT_IMPLEMENTED")
        stored = next(item for item in report["entries"] if item["path"] == DESCRIPTOR)
        self.assertEqual(stored["sha256"], PINNED_SHA256)
        self.assertEqual(report["entries"][0]["path"], "binaries/linux64/Probe.so")
        self.assertEqual(report["entries"][0]["bytes"], len(b"\x7fELF stand-in"))

    def test_container_refuses_a_traversing_entry(self):
        hostile = craft([(DESCRIPTOR, PINNED), ("../outside.txt", b"beside the fmu")])
        with self.assertRaises(FmiRefusal) as caught:
            read_fmu_container(hostile)
        self.assertEqual(caught.exception.reason, "ENTRY_ZIP_SLIP")
        self.assertIn("../outside.txt", str(caught.exception))
        nested = craft([(DESCRIPTOR, PINNED), ("resources/../../escape.txt", b"x")])
        with self.assertRaises(FmiRefusal) as caught:
            read_fmu_container(nested)
        self.assertEqual(caught.exception.reason, "ENTRY_ZIP_SLIP")
        with self.assertRaises(FmiRefusal) as caught:
            build_fmu_container(self.model, sources=(("resources/../../escape.txt", "x"),))
        self.assertEqual(caught.exception.reason, "ENTRY_ZIP_SLIP")

    def test_container_refuses_absolute_drive_and_backslash_entries(self):
        for name, token in (("/etc/zarc-outside.txt", "ENTRY_ABSOLUTE_PATH"),
                            ("C:/Windows/outside.dll", "ENTRY_ABSOLUTE_PATH"),
                            ("c:\\Windows\\outside.dll", "ENTRY_ABSOLUTE_PATH"),
                            ("//host/share/x.txt", "ENTRY_ABSOLUTE_PATH"),
                            ("resources//x.txt", "ENTRY_NAME_EMPTY"),
                            ("", "ENTRY_NAME_EMPTY"),
                            ("resources/", "ENTRY_NOT_A_FILE")):
            with self.subTest(name=name):
                with self.assertRaises(FmiRefusal) as caught:
                    read_fmu_container(craft([(DESCRIPTOR, PINNED), (name, b"payload")]))
                self.assertEqual(caught.exception.reason, token)
        # A backslash member name reaches this reader only on a POSIX host: ZipInfo rewrites os.altsep
        # to "/" in its constructor (Lib/zipfile/__init__.py:417-419), so on Windows the stdlib
        # sanitises the name before the reader meets it. That is measured here rather than assumed, and
        # the rule itself is exercised on the path where the name is the module's own input.
        self.assertEqual(zipfile.ZipInfo("binaries\\win64\\Probe.dll").filename,
                         "binaries/win64/Probe.dll" if os.altsep else "binaries\\win64\\Probe.dll")
        for name, token in (("binaries\\win64\\a.dll", "ENTRY_BACKSLASH"),
                            ("sources\\build\\note.txt", "ENTRY_BACKSLASH"),
                            ("/etc/zarc-outside.txt", "ENTRY_ABSOLUTE_PATH"),
                            ("C:/Windows/outside.dll", "ENTRY_ABSOLUTE_PATH"),
                            ("resources//x.txt", "ENTRY_NAME_EMPTY"),
                            ("sources/", "ENTRY_NOT_A_FILE"),
                            ("../outside.txt", "ENTRY_ZIP_SLIP"),
                            ("binaries/../escape.txt", "ENTRY_ZIP_SLIP")):
            with self.subTest(built=name):
                with self.assertRaises(FmiRefusal) as caught:
                    build_fmu_container(self.model, sources=((name, "x"),))
                self.assertEqual(caught.exception.reason, token)
        with self.assertRaises(FmiRefusal) as caught:
            build_fmu_container(self.model, sources="not-pairs")
        self.assertEqual(caught.exception.reason, "SOURCE_SHAPE")

    def test_container_refuses_missing_descriptor_and_duplicate_entries(self):
        cases = [(lambda: read_fmu_container(craft([("sources/note.txt", b"no descriptor")])),
                  "MISSING_MODEL_DESCRIPTION", DESCRIPTOR),
                 (lambda: read_fmu_container(craft([(DESCRIPTOR, PINNED), (DESCRIPTOR, PINNED)])),
                  "DUPLICATE_ENTRY", DESCRIPTOR),
                 (lambda: build_fmu_container(self.model, sources=((DESCRIPTOR, "overwrite"),)),
                  "DUPLICATE_ENTRY", DESCRIPTOR)]
        for action, token, named in cases:
            caught = refusal(action)
            self.assertEqual(caught.reason, token)
            self.assertIn(named, str(caught))

    def test_container_refuses_an_encrypted_member_before_reading_its_bytes(self):
        # fmi:740 ENTRY_ENCRYPTED: an encrypted member has no digestable bytes, so the manifest
        # cannot be built. The refusal names the member, and the reader stops there rather than
        # reaching zipfile's own password complaint.
        hostile = patch_central(craft([(DESCRIPTOR, PINNED)]), DESCRIPTOR, encrypted=True)
        with zipfile.ZipFile(io.BytesIO(hostile)) as archive:
            self.assertTrue(archive.getinfo(DESCRIPTOR).flag_bits & 0x1)
        caught = refusal(lambda: read_fmu_container(hostile))
        self.assertEqual(caught.reason, "ENTRY_ENCRYPTED")
        self.assertIn(DESCRIPTOR, str(caught))
        self.assertIn("encrypted", str(caught))

    def test_container_refuses_a_member_using_a_compression_method_it_will_not_unpack(self):
        # fmi:742 ENTRY_COMPRESSION: only stored and deflate are read. The token carries the
        # numeric method, so a reader that silently accepted bzip2 would be caught here.
        hostile = craft_method(DESCRIPTOR, PINNED, zipfile.ZIP_BZIP2)
        with zipfile.ZipFile(io.BytesIO(hostile)) as archive:
            self.assertEqual(archive.getinfo(DESCRIPTOR).compress_type, zipfile.ZIP_BZIP2)
        caught = refusal(lambda: read_fmu_container(hostile))
        self.assertEqual(caught.reason, "ENTRY_COMPRESSION")
        self.assertIn(DESCRIPTOR, str(caught))
        self.assertIn(str(zipfile.ZIP_BZIP2), str(caught))

    def test_container_refuses_a_member_whose_central_directory_lies_about_its_size(self):
        # fmi:749 ENTRY_SIZE_MISMATCH: the record says more bytes than the member yields, so the
        # digest the manifest would publish describes a payload that was never read.
        hostile = patch_central(craft([(DESCRIPTOR, PINNED)]), DESCRIPTOR,
                                declared_size=len(PINNED) + 7)
        with zipfile.ZipFile(io.BytesIO(hostile)) as archive:
            self.assertEqual(archive.getinfo(DESCRIPTOR).file_size, len(PINNED) + 7)
        caught = refusal(lambda: read_fmu_container(hostile))
        self.assertEqual(caught.reason, "ENTRY_SIZE_MISMATCH")
        self.assertIn(DESCRIPTOR, str(caught))
        self.assertIn(str(len(PINNED) + 7), str(caught))

    def test_container_refuses_a_member_declaring_more_bytes_than_the_entry_bound_allows(self):
        # fmi:745 ENTRY_SIZE, read side: the bound is enforced against the declared size, before
        # a single octet is inflated, so an oversized claim costs the reader nothing.
        hostile = patch_central(craft([(DESCRIPTOR, PINNED)]), DESCRIPTOR,
                                declared_size=MAX_ENTRY + 1)
        caught = refusal(lambda: read_fmu_container(hostile))
        self.assertEqual(caught.reason, "ENTRY_SIZE")
        self.assertIn(DESCRIPTOR, str(caught))
        self.assertIn(str(MAX_ENTRY), str(caught))

    def test_build_refuses_a_source_past_the_entry_bound_before_writing_anything(self):
        # fmi:707 ENTRY_SIZE, write side: ZARC will not author the container it refuses to read.
        caught = refusal(lambda: build_fmu_container(
            self.model, sources=(("sources/big.txt", "x" * (MAX_ENTRY + 1)),)))
        self.assertEqual(caught.reason, "ENTRY_SIZE")
        self.assertIn("sources/big.txt", str(caught))
        self.assertIn(str(MAX_ENTRY), str(caught))
        at_bound = build_fmu_container(self.model, sources=(("sources/note.txt", "x" * MAX_ENTRY),))
        self.assertTrue(at_bound.startswith(b"PK\x03\x04"))

    def test_container_refuses_unreadable_and_uncanonical_payloads(self):
        cases = [(lambda: read_fmu_container(b"this is not a zip archive"), "ZIP_UNREADABLE"),
                 (lambda: read_fmu_container(b""), "ZIP_SIZE"),
                 (lambda: read_fmu_container(self.container, platform="win32"), "PLATFORM_UNKNOWN"),
                 (lambda: build_fmu_container(self.model, platform="win32"), "PLATFORM_UNKNOWN"),
                 (lambda: read_fmu_container(craft([(DESCRIPTOR, NON_CANONICAL)])),
                  "DESCRIPTOR_CANONICAL"),
                 (lambda: read_fmu_container(craft([(DESCRIPTOR,
                                                     b'<?xml version="1.0"?>\n'
                                                     b'<fmiModelDescription/>')])),
                  "ATTRIBUTE_MISSING")]
        for action, token in cases:
            self.assertEqual(refusal(action).reason, token)


class Edition6TupleBindingTests(unittest.TestCase):
    """Bind the `E6I-15-FMI` row, read from the ledger, onto a declared FMI 2.0 variable."""

    def row(self):
        record = load_ledger()
        matches = [item for item in record["rows"] if item.get("id") == ROW_ID]
        self.assertEqual(len(matches), 1)
        row = matches[0]
        self.assertEqual(row["target"], "FMI")
        self.assertEqual(row["kind"], "catalogue")
        self.assertIn("no conversion", row["unit_convention"].lower())
        return row

    def synthetic(self, row, unit=None):
        """A descriptor tree this module authored from the row, taken through bytes and back."""
        declaration = tuple_unit_definition(row)
        if unit is not None:
            declaration = dict(declaration, name=unit)
        root = {"element": "fmiModelDescription", "fmi_version": "2.0",
                "model_name": "ZarcE6I15Fmi", "guid": ROW_ID.lower(),
                "UnitDefinitions": [{"element": "UnitDefinitions", "Unit": [declaration]}],
                "CoSimulation": [{"element": "CoSimulation", "model_identifier": "ZarcE6I15Fmi"}],
                "ModelVariables": [{"element": "ModelVariables",
                                    "ScalarVariable": [tuple_variable(row, value_reference=7,
                                                                     start=0)]}]}
        return parse_model_description(serialize_model_description(root))

    def bare(self, row):
        """The same tree with no UnitDefinitions at all, so an absent unit can be named."""
        root = {"element": "fmiModelDescription", "fmi_version": "2.0",
                "model_name": "ZarcE6I15Fmi", "guid": ROW_ID.lower(),
                "CoSimulation": [{"element": "CoSimulation", "model_identifier": "ZarcE6I15Fmi"}],
                "ModelVariables": [{"element": "ModelVariables",
                                    "ScalarVariable": [tuple_variable(row, value_reference=7,
                                                                     start=0)]}]}
        return parse_model_description(serialize_model_description(root))

    def test_a_real_variable_refuses_a_start_that_is_not_a_number(self):
        # fmi:835 VALUE_NOT_REAL: the row's datatype, not the caller's convenience, decides the
        # FMI type. A digit-shaped string has no Real/@start spelling, and the refusal names both
        # the offending value and the datatype that demanded a number.
        row = dict(self.row(), datatype="float64")
        caught = refusal(lambda: tuple_variable(row, value_reference=1, start="3.5"))
        self.assertEqual(caught.reason, "VALUE_NOT_REAL")
        self.assertIn("float64", str(caught))
        self.assertIn("'3.5'", str(caught))
        declared = tuple_variable(row, value_reference=1, start=3.5)
        self.assertEqual(declared["type"]["element"], "Real")
        self.assertEqual(declared["type"]["start"], "3.5")

    def test_row_fields_drive_the_declared_variable(self):
        row = self.row()
        parsed = self.synthetic(row)
        variable = variables_of(parsed["model"])[0]
        self.assertEqual(variable["name"], row["selector"])
        self.assertEqual(variable["causality"], "output" if row["direction"] == "out" else "input")
        self.assertEqual(variable["description"], row["meaning"])
        self.assertEqual(variable["type"]["element"], "Integer")
        self.assertEqual(variable["type"]["max"], str(2**16 - 1))
        self.assertEqual(variable["value_reference"], "7")
        self.assertEqual(row["datatype"], "uint16")
        self.assertEqual(row["member"], "property")
        self.assertEqual(row["unit"], "1")

    def test_unit_survives_descriptor_parse_serialize_reparse(self):
        row = self.row()
        authored = self.synthetic(row)
        bytes_out = serialize_model_description(authored)
        again = parse_model_description(bytes_out)
        self.assertEqual(authored["model"], again["model"])
        self.assertEqual(model_signature(authored), model_signature(again))
        self.assertIn('<Unit name="%s"/>' % row["unit"], bytes_out.decode("utf-8"))
        for label, parsed in (("authored", authored), ("re-parsed", again)):
            with self.subTest(label):
                report = verify_tuple_projection(row, parsed, variable_name=row["selector"],
                                                 acknowledged_losses=["signedness"])
                self.assertEqual(report["unit"], row["unit"])
                self.assertEqual(report["declared_units"], [row["unit"]])
                self.assertEqual(report["unit_preserved"], True)
                self.assertEqual(report["meaning_preserved"], True)
                self.assertEqual(report["unit_carrier"], "UnitDefinitions/Unit/@name")
                self.assertEqual(report["variable"]["name"], row["selector"])
                self.assertEqual(report["variable"]["fmi_type"], "Integer")
                self.assertEqual(report["variable"]["unit_attribute"], None)
                self.assertEqual(report["obligations_checked"], {"meaning": True})
                self.assertEqual(report["row_id"], ROW_ID)
                self.assertEqual(report["scope"], "DESCRIPTOR_METADATA_BINDING_ONLY")

    def test_a_disagreeing_unit_string_refuses(self):
        row = self.row()
        disagreeing = next(left for left, _right in PERMITTED_CONVERSIONS if left != row["unit"])
        parsed = self.synthetic(row, unit=disagreeing)
        self.assertEqual([unit["name"] for unit in units_of(parsed["model"])], [disagreeing])
        with self.assertRaises(FmiRefusal) as caught:
            verify_tuple_projection(row, parsed, variable_name=row["selector"],
                                    acknowledged_losses=["signedness"])
        self.assertEqual(caught.exception.reason, "UNIT_NOT_PRESERVED")
        self.assertIn(disagreeing, str(caught.exception))
        self.assertIn(row["unit"], str(caught.exception))
        bare = self.bare(row)
        self.assertEqual(units_of(bare["model"]), [])
        with self.assertRaises(FmiRefusal) as caught:
            verify_tuple_projection(row, bare, variable_name=row["selector"],
                                    acknowledged_losses=["signedness"])
        self.assertEqual(caught.exception.reason, "UNIT_NOT_PRESERVED")

    def test_placeholder_unit_admits_no_conversion(self):
        row = self.row()
        for other in sorted({pair[0] for pair in PERMITTED_CONVERSIONS} | {pair[1]
                                                                          for pair in PERMITTED_CONVERSIONS}):
            if other == row["unit"]:
                continue
            with self.subTest(other=other):
                with self.assertRaises(InteropRefusal) as caught:
                    conversion_factor(row["unit"], other)
                self.assertEqual(caught.exception.reason, "CONVERSION_UNSUPPORTED")

    def test_projection_losses_must_be_acknowledged_by_name(self):
        row = self.row()
        parsed = self.synthetic(row)
        for losses in ([], ["clock"], ["signedness", "identity"]):
            with self.subTest(losses=losses):
                with self.assertRaises(FmiRefusal) as caught:
                    verify_tuple_projection(row, parsed, variable_name=row["selector"],
                                            acknowledged_losses=losses)
                self.assertEqual(caught.exception.reason, "LOSS_NOT_ACKNOWLEDGED")
                self.assertIn("signedness", str(caught.exception))
        report = verify_tuple_projection(row, parsed, variable_name=row["selector"],
                                         acknowledged_losses=["signedness"])
        self.assertEqual(report["projection_losses"], ["signedness"])
        self.assertEqual(report["edition6_permitted_loss"], list(row["permitted_loss"]))
        self.assertEqual(report["edition6_permitted_loss"], ["clock"])
        self.assertTrue(report["clock"].startswith("ABSENT"))
        self.assertEqual(report["instantiation"], "NOT RUN")
        self.assertEqual(report["solver_execution"], "NOT RUN")
        self.assertEqual(report["native_protocol_support"], "NOT_CONFERRED")

    def test_binding_refuses_a_variable_that_is_not_the_tuple(self):
        row = self.row()
        parsed = self.synthetic(row)
        with self.assertRaises(FmiRefusal) as caught:
            verify_tuple_projection(row, parsed, variable_name="Vehicle.Speed",
                                    acknowledged_losses=["signedness"])
        self.assertEqual(caught.exception.reason, "VARIABLE_NOT_DECLARED")
        declared = variables_of(parsed["model"])[0]
        cases = [(dict(declared, causality="input"), "Speed", "DIRECTION_CAUSALITY_CONFLICT"),
                 (dict(declared, name="Other"), "Other", "SELECTOR_NOT_PRESERVED"),
                 (dict(declared, description="vehicle-ground-speed"), "Speed",
                  "MEANING_NOT_PRESERVED"),
                 (dict(declared, type=dict(declared["type"], element="Real", start="0",
                                           min="0", max="65535", unit=row["unit"])),
                  "Speed", "DATATYPE_NOT_PRESERVED"),
                 (dict(declared, variability="continuous"), "Speed", "OBLIGATION_UNMODELED")]
        for variable, wanted, token in cases:
            with self.subTest(token=token):
                if token == "OBLIGATION_UNMODELED":
                    obligation = dict(row, required_preservation=["meaning", "identity"])
                    with self.assertRaises(FmiRefusal) as caught:
                        verify_tuple_projection(obligation, rebuilt(parsed, [variable]),
                                                variable_name=wanted,
                                                acknowledged_losses=["signedness"])
                else:
                    with self.assertRaises(FmiRefusal) as caught:
                        verify_tuple_projection(row, rebuilt(parsed, [variable]),
                                                variable_name=wanted,
                                                acknowledged_losses=["signedness"])
                self.assertEqual(caught.exception.reason, token)

    def test_domain_of_the_declared_variable_must_fit_the_row_datatype(self):
        row = self.row()
        parsed = self.synthetic(row)
        original = variables_of(parsed["model"])[0]
        narrower = dict(original, type=dict(original["type"], max="255"))
        report = verify_tuple_projection(row, rebuilt(parsed, [narrower]),
                                         variable_name=row["selector"],
                                         acknowledged_losses=["signedness"])
        self.assertEqual(report["variable"]["declared_domain"], ["0", "255"])
        for typed, token in ((dict(original["type"], min="-1"), "DATATYPE_RANGE_EXCEEDED"),
                            ({key: value for key, value in original["type"].items() if key != "max"},
                             "DATATYPE_RANGE_UNDECLARED")):
            model = rebuilt(parsed, [dict(original, type=typed)])
            with self.subTest(token=token):
                with self.assertRaises(FmiRefusal) as caught:
                    verify_tuple_projection(row, parse_model_description(
                        serialize_model_description(model)), variable_name=row["selector"],
                        acknowledged_losses=["signedness"])
                self.assertEqual(caught.exception.reason, token)
        with self.assertRaises(FmiRefusal) as caught:
            verify_tuple_projection(dict(row, datatype="uint64"), parsed,
                                    variable_name=row["selector"], acknowledged_losses=["signedness"])
        self.assertEqual(caught.exception.reason, "DATATYPE_UNSUPPORTED")
        with self.assertRaises(FmiRefusal) as caught:
            verify_tuple_projection(dict(row, unit=""), parsed, variable_name=row["selector"],
                                    acknowledged_losses=["signedness"])
        self.assertEqual(caught.exception.reason, "UNIT_NOT_PRESERVED")
        with self.assertRaises(FmiRefusal) as caught:
            verify_tuple_projection(dict(row, unit="km/h"), parsed, variable_name=row["selector"],
                                    acknowledged_losses=["signedness"])
        self.assertEqual(caught.exception.reason, "UNIT_NOT_PRESERVED")
        with self.assertRaises(FmiRefusal) as caught:
            verify_tuple_projection({key: value for key, value in row.items() if key != "unit"},
                                    parsed, variable_name=row["selector"],
                                    acknowledged_losses=["signedness"])
        self.assertEqual(caught.exception.reason, "ROW_INCOMPLETE")

    def test_real_carrier_holds_the_unit_as_an_attribute(self):
        row = dict(self.row(), datatype="float32")
        self.assertEqual(row["id"], ROW_ID)
        parsed = self.synthetic(row)
        variable = variables_of(parsed["model"])[0]
        self.assertEqual(variable["type"]["element"], "Real")
        self.assertEqual(variable["type"]["unit"], row["unit"])
        self.assertEqual(variable["variability"], "continuous")
        report = verify_tuple_projection(row, parsed, variable_name=row["selector"],
                                         acknowledged_losses=[])
        self.assertEqual(report["unit_carrier"], "ScalarVariable/@unit")
        self.assertEqual(report["projection_losses"], [])
        self.assertEqual(report["variable"]["unit_attribute"], row["unit"])
        self.assertEqual(report["declared_units"], [row["unit"]])
        stripped = dict(variable, type={key: value for key, value in variable["type"].items()
                                        if key != "unit"})
        with self.assertRaises(FmiRefusal) as caught:
            verify_tuple_projection(row, rebuilt(parsed, [stripped]), variable_name=row["selector"],
                                    acknowledged_losses=[])
        self.assertEqual(caught.exception.reason, "UNIT_NOT_PRESERVED")
        renamed = dict(variable, type=dict(variable["type"], unit="km/h"))
        with self.assertRaises(FmiRefusal) as caught:
            verify_tuple_projection(row, rebuilt(parsed, [renamed]), variable_name=row["selector"],
                                    acknowledged_losses=[])
        self.assertEqual(caught.exception.reason, "UNIT_NOT_PRESERVED")
        self.assertIn("km/h", str(caught.exception))
        self.assertIn(row["unit"], str(caught.exception))
        with self.assertRaises(FmiRefusal) as caught:
            verify_tuple_projection(row, parsed, variable_name=row["selector"],
                                    acknowledged_losses=["signedness"])
        self.assertEqual(caught.exception.reason, "LOSS_NOT_ACKNOWLEDGED")

    def test_tuple_declaration_refuses_a_row_it_cannot_honour(self):
        row = self.row()
        for field, value, token in (("member", "event", "MEMBER_UNSUPPORTED"),
                                    ("datatype", "uint64", "DATATYPE_UNSUPPORTED"),
                                    ("direction", "sideways", "DIRECTION_INVALID"),
                                    ("selector", "9bad name", "SELECTOR_UNSPELLABLE"),
                                    ("unit", "not a unit \x00", "UNIT_UNSPELLABLE"),
                                    ("meaning", None, "MEANING_UNSPELLABLE")):
            variant = dict(row, **{field: value})
            with self.subTest(field=field):
                with self.assertRaises(FmiRefusal) as caught:
                    tuple_variable(variant, value_reference=7, start=0)
                self.assertEqual(caught.exception.reason, token)
        with self.assertRaises(FmiRefusal) as caught:
            tuple_variable(row, value_reference=7, start=65536)
        self.assertEqual(caught.exception.reason, "DATATYPE_RANGE_EXCEEDED")
        with self.assertRaises(FmiRefusal) as caught:
            tuple_variable(row, value_reference=7, start="0")
        self.assertEqual(caught.exception.reason, "VALUE_NOT_INTEGER")
        with self.assertRaises(FmiRefusal) as caught:
            tuple_variable(dict(row, datatype="bool"), value_reference=7, start=1)
        self.assertEqual(caught.exception.reason, "VALUE_NOT_BOOLEAN")
        self.assertEqual(tuple_variable(dict(row, datatype="bool"), value_reference=7,
                                       start=True)["type"]["start"], "true")
        with self.assertRaises(FmiRefusal) as caught:
            tuple_unit_definition(dict(row, unit=""))
        self.assertEqual(caught.exception.reason, "UNIT_UNSPELLABLE")
        with self.assertRaises(FmiRefusal) as caught:
            tuple_unit_definition({key: value for key, value in row.items() if key != "unit"})
        self.assertEqual(caught.exception.reason, "ROW_INCOMPLETE")
        self.assertEqual(tuple_unit_definition(row), {"element": "Unit", "name": row["unit"]})
        # A direction of "in" lands on an input variable, which is the only causality that admits it.
        inbound = tuple_variable(dict(row, direction="in"), value_reference=8, start=0)
        self.assertEqual(inbound["causality"], "input")
        self.assertEqual(inbound["name"], row["selector"])

    def test_container_carries_the_bound_descriptor_and_reports_the_empty_slot(self):
        row = self.row()
        parsed = self.synthetic(row)
        container = build_fmu_container(parsed, platform="win64")
        report = read_fmu_container(container, platform="win64")
        self.assertEqual([item["path"] for item in report["entries"]], [DESCRIPTOR])
        self.assertEqual(report["entry_count"], 1)
        self.assertEqual(report["entries"][0]["sha256"], report["model_description_sha256"])
        self.assertEqual(report["binary_slot"]["path"], "binaries/win64/ZarcE6I15Fmi.dll")
        self.assertFalse(report["binary_slot"]["present"])
        self.assertEqual(report["descriptor"]["implementations"], ["CoSimulation"])
        self.assertNotEqual(report["model_description_sha256"], PINNED_SHA256)
        with zipfile.ZipFile(io.BytesIO(container)) as archive:
            stored = archive.read(DESCRIPTOR)
        bound = verify_tuple_projection(row, parse_model_description(stored),
                                       variable_name=row["selector"],
                                       acknowledged_losses=["signedness"])
        self.assertEqual(bound["unit"], row["unit"])
        self.assertEqual(bound["variable"]["value_reference"], "7")
        self.assertEqual(bound["variable"]["causality"], "output")
