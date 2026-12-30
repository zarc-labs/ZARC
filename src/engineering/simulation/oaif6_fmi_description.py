# SPDX-License-Identifier: Apache-2.0
"""FMI 2.0 model-description and FMU container surface: parse, validate, re-emit, inspect.

This module reads the descriptor bytes of an FMI 2.0 co-simulation or model-exchange model
description, refuses anything it does not model, writes the same document back out of the parsed
tree, and reads or writes an FMU ZIP container's layout and digest manifest. It is a metadata
surface only. It does not implement, emulate or call FMI's C interface: nothing here instantiates
an FMU, loads a shared library, advances a communication point or evaluates one equation, so every
statement this module makes is a statement about what the descriptor says and never about what a
solver would do. `src/engineering/simulation/fmi_execution.py` is the only in-tree route that
actually runs an FMU; it needs the external FMPy package and OpenModelica, and this module neither
imports it nor reuses its result.

Admitted subset, stated as a closed law rather than a disclaimer. The grammar is the FMI 2.0 model
description: the `fmiModelDescription` attributes, `ModelOptions`, `UnitDefinitions` with its
`Unit`/`DisplayUnit` children, `VendorAnnotations` with its `Tool`/`Data` children, `CoSimulation`,
`ModelExchange`, `DefaultExperiment`, and `ModelVariables` with `ScalarVariable` children typed
`Real`, `Integer`, `Boolean`, `String` or `Enumeration`. Elements outside that subset refuse by name
with the reason, instead of being dropped: `Documentation` and `ModelStructure` carry prose and
equation causality that no consumer in this repository reads, and silently losing them would publish
a descriptor whose constraints we no longer hold. The same applies to a `Unit` decomposed into base
dimensions (`SIUnit` and friends): the dimensional content *is* the constraint, so an unmoulded copy
of it refuses rather than reading back as a bare unit name.

Unknown spellings refuse for the same reason. An attribute or element name this module does not
model is a constraint it would silently discard, so every node's attribute set and child names are
compared against the closed table for that node and the first unaccountable name refuses. Version
law is explicit too: `fmiVersion` outside the 2.x family refuses naming both the observed version
and the 2.x family admitted here, and the FMI 3.0 spellings that moved or were renamed
(`Annotations`, the `microstepParameter` causality) name the observed spelling and the 2.0 form it
replaces.

Two limits that come from FMI 2.0 itself rather than from this module's brevity. FMI 2.0 has no
unsigned integer type, so an Edition 6 unsigned datatype lands on a signed `Integer` whose domain is
carried as `min`/`max` and whose signedness is a declared loss the caller must acknowledge by name.
And FMI 2.0 attaches a unit only to a `Real`: an `Integer`, `Boolean`, `String` or `Enumeration`
variable has no unit attribute at all, so a unit bound to such a variable is preserved as a declared
`Unit` entry in `UnitDefinitions` and is reported with that carrier named, never as a unit the
variable itself states.

This is ZARC's own reader for ZARC-authored descriptors. It is not a conformance checker: no schema
validator from the specification owner participates, the admitted attribute list is the subset
enumerated in the tables below rather than the whole 2.0 schema, and a descriptor this module accepts
has been shown to be readable by this module and nothing more.
"""
from __future__ import annotations

import hashlib
import io
import re
from typing import Any
import xml.etree.ElementTree as ET
import zipfile

from . import oaif6_binding_seam as binding_seam

MAX_XML = 1024 * 1024
MAX_ZIP = 32 * 1024 * 1024
MAX_ENTRY = 8 * 1024 * 1024
MAX_NODES = 8192
DESCRIPTOR = "modelDescription.xml"
BINARY_ROOT = "binaries"
#: FMI 2.0 writes booleans in the schema's own lower-case words; "1", "0" and "True" refuse,
#: because a spelling this module reads as false may read as an error to the next reader.
BOOL_SPELLING = ("true", "false")
#: The 2.x family only: 1.0 and 3.0 descriptors are different documents, not different spellings.
FMI_VERSION = re.compile(r"2\.[0-9]{1,2}(?:\.[0-9]{1,2})?")
FAMILY = "2.0, 2.0.1, 2.0.2, 2.0.3 and 2.0.4"
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_.\[\]]{0,127}")
GUID = re.compile(r"[0-9A-Za-z_{}-]{1,64}")
UNSIGNED = re.compile(r"0|[1-9][0-9]{0,9}")
SIGNED = re.compile(r"-?(?:0|[1-9][0-9]{0,11})")
DECIMAL = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]{1,12})?(?:[eE][-+]?[0-9]{1,3})?")
#: XML normalizes control characters inside an attribute value, which would make the re-emitted
#: bytes disagree with the string held in the parsed tree, so only printable characters pass.
TEXT = re.compile(r"[^\x00-\x1f\x7f-\x9f]{1,512}")
#: FMI 2.0 types a unit name as a plain normalized string, and the Edition 6 placeholder unit is
#: literally "1", so unit names follow a label rule rather than the identifier rule variable names
#: follow. Conflating the two would refuse a unit name the specification itself allows.
LABEL = re.compile(r"[^\x00-\x1f\x7f-\x9f]{1,128}")
KIND_PATTERNS = {"text": TEXT, "ident": IDENTIFIER, "name": NAME, "guid": GUID, "uint": UNSIGNED,
                 "uint32": UNSIGNED, "int": SIGNED, "decimal": DECIMAL, "label": LABEL}
UINT_LIMITS = {"uint": 1_000_000, "uint32": 2**32 - 1}
CAUSALITY = ("structuralParameter", "calculatedParameter", "input", "output", "local")
VARIABILITY = ("constant", "fixed", "tunable", "discrete", "continuous")
#: The causality/variability pairs FMI 2.0 rules out, each with the sentence being held.
VARIABLE_LAW = {
    ("structuralParameter", "tunable"): "a structural parameter is fixed before instantiation, so it cannot be tuned during a run",
    ("structuralParameter", "discrete"): "a structural parameter is fixed before instantiation, so it cannot change value during a run",
    ("structuralParameter", "continuous"): "a structural parameter is fixed before instantiation, so it cannot be a continuous signal",
    ("input", "constant"): "an input whose value can never vary carries nothing through the interface",
    ("output", "constant"): "an output whose value can never vary carries nothing through the interface",
    ("calculatedParameter", "constant"): "a calculated parameter is computed at instantiation, so it is not constant",
}
#: Elements belonging to another FMI major version or outside the subset, refused by name so an
#: accepted document cannot be hiding structure this module never read.
FOREIGN_ELEMENTS = {
    "Annotations": "FMI 3.0 renames VendorAnnotations to Annotations, so this is a 3.0 document read as 2.0",
    "ModelStructure": "FMI 2.0 carries equation causality in ModelStructure, which this metadata surface does not model",
    "Documentation": "FMI 2.0 documentation text is not carried, and dropping prose silently would hide a constraint the author wrote",
    "LogCategories": "not part of the FMI 2.0 subset admitted here",
    "Outputs": "a ModelStructure child, not modelled here",
    "Derivatives": "a ModelStructure child, not modelled here",
    "Sources": "a FMI 2.0.1 source-file list; this module records container entries instead",
    "Implementation": "a FMI 2.0.1 multi-implementation element; this subset admits CoSimulation and ModelExchange only",
    "MicrostepRanges": "an FMI 3.0 element",
    "SimulationInfo": "an FMI 3.0 element",
}
#: Attribute values that are legal in another FMI major version, keyed as "attribute=value".
FOREIGN_ATTRIBUTES = {
    "causality=microstepParameter": "FMI 3.0 adds the microstepParameter causality, which FMI 2.0 does not define",
    "causality=parameter": "FMI 1.0 spelled a tunable constant as causality=parameter; FMI 2.0 replaced it with structuralParameter and calculatedParameter",
    "variability=parameter": "not an FMI 2.0 variability; 2.0 separates causality from variability",
}
#: A Unit whose content is a base-dimension decomposition cannot be flattened to a unit name.
UNIT_DIMENSION_ELEMENTS = frozenset({"SIUnit", "UnitNewton", "UnitPascal", "UnitJoule", "UnitWatt",
                                    "UnitCelsius", "UnitFahrenheit", "UnitOhm"})
#: Element attribute tables. Each row is (internal key, XML name, value kind, required).
ATTRIBUTES = {
    "fmiModelDescription": (
        ("fmi_version", "fmiVersion", "text", True),
        ("model_name", "modelName", "text", True),
        ("guid", "guid", "guid", True),
        ("description", "description", "text", False),
        ("author", "author", "text", False),
        ("revision", "version", "text", False),
        ("copyright", "copyright", "text", False),
        ("license", "license", "text", False),
        ("generation_tool", "generationTool", "text", False),
        ("generation_date_and_time", "generationDateAndTime", "text", False),
        ("variable_naming_convention", "variableNamingConvention", "text", False),
        ("number_of_event_indicators", "numberOfEventIndicators", "uint", False),
    ),
    "ModelOptions": (
        ("model_identifier", "modelIdentifier", "ident", False),
        ("needs_execution_tool", "needsExecutionTool", "bool", False),
        ("can_handle_variable_communication_step_size", "canHandleVariableCommunicationStepSize", "bool", False),
        ("can_interpolate_inputs", "canInterpolateInputs", "uint", False),
        ("max_output_derivative_order", "maxOutputDerivativeOrder", "uint", False),
        ("can_run_as_dummy_component", "canRunAsDummyComponent", "bool", False),
        ("provides_intermediate_update", "providesIntermediateUpdate", "bool", False),
        ("might_return_early_from_do_step", "mightReturnEarlyFromDoStep", "bool", False),
        ("can_get_and_set_fmu_state", "canGetAndSetFMUstate", "bool", False),
        ("can_serialize_fmu_state", "canSerializeFMUstate", "bool", False),
    ),
    "CoSimulation": (
        ("model_identifier", "modelIdentifier", "ident", True),
        ("needs_execution_tool", "needsExecutionTool", "bool", False),
        ("can_not_use_communication_point", "canNotUseCommunicationPoint", "bool", False),
        ("can_handle_variable_communication_step_size", "canHandleVariableCommunicationStepSize", "bool", False),
        ("can_interpolate_inputs", "canInterpolateInputs", "uint", False),
        ("max_output_derivative_order", "maxOutputDerivativeOrder", "uint", False),
        ("can_run_as_dummy_component", "canRunAsDummyComponent", "bool", False),
        ("provides_intermediate_update", "providesIntermediateUpdate", "bool", False),
        ("might_return_early_from_do_step", "mightReturnEarlyFromDoStep", "bool", False),
        ("can_get_and_set_fmu_state", "canGetAndSetFMUstate", "bool", False),
        ("can_serialize_fmu_state", "canSerializeFMUstate", "bool", False),
        ("externally_scheduled", "externallyScheduled", "bool", False),
    ),
    "ModelExchange": (
        ("model_identifier", "modelIdentifier", "ident", True),
        ("provides_composition", "providesComposition", "bool", False),
        ("can_get_and_set_fmu_state", "canGetAndSetFMUstate", "bool", False),
        ("can_serialize_fmu_state", "canSerializeFMUstate", "bool", False),
        ("completed_integration_step", "completedIntegrationStep", "bool", False),
        ("called_get_end_of_value", "calledGetEndOfValue", "bool", False),
    ),
    "DefaultExperiment": (
        ("start_time", "startTime", "decimal", False),
        ("stop_time", "stopTime", "decimal", False),
        ("tolerance", "tolerance", "decimal", False),
        ("step_size", "stepSize", "decimal", False),
    ),
    "UnitDefinitions": (),
    "Unit": (("name", "name", "label", True), ("display_unit", "displayUnit", "label", False)),
    "DisplayUnit": (("name", "name", "label", True), ("display_label", "displayLabel", "text", False)),
    "VendorAnnotations": (),
    "Tool": (("name", "name", "text", True), ("tool_version", "version", "text", False)),
    "Data": (("name", "name", "text", True),),
    "ModelVariables": (),
    "ScalarVariable": (
        ("name", "name", "name", True),
        ("value_reference", "valueReference", "uint32", True),
        ("causality", "causality", "text", False),
        ("variability", "variability", "text", False),
        ("description", "description", "text", False),
        ("can_handle_multiple_set_per_time_instant", "canHandleMultipleSetPerTimeInstant", "bool", False),
    ),
    "Real": (("start", "start", "decimal", False), ("min", "min", "decimal", False),
             ("max", "max", "decimal", False), ("nominal", "nominal", "decimal", False),
             ("unbounded", "unbounded", "bool", False), ("unit", "unit", "label", False),
             ("display_unit", "displayUnit", "label", False), ("quantity", "quantity", "text", False)),
    "Integer": (("start", "start", "int", False), ("min", "min", "int", False),
                ("max", "max", "int", False)),
    "Boolean": (("start", "start", "bool", False),),
    "String": (("start", "start", "text", False),),
    "Enumeration": (("start", "start", "int", False), ("min", "min", "int", False),
                    ("max", "max", "int", False)),
    "Value": (("name", "name", "name", True), ("value", "value", "int", True)),
}
#: Child grammar per element: name -> (minimum, maximum or None). `emit` fixes the written order.
ELEMENTS = {
    "fmiModelDescription": {
        "children": {"ModelOptions": (0, 1), "UnitDefinitions": (0, 1), "VendorAnnotations": (0, 1),
                     "CoSimulation": (0, 1), "ModelExchange": (0, 1), "DefaultExperiment": (0, 1),
                     "ModelVariables": (1, 1)},
        "emit": ("ModelOptions", "UnitDefinitions", "VendorAnnotations", "CoSimulation",
                 "ModelExchange", "DefaultExperiment", "ModelVariables")},
    "ModelOptions": {"children": {}, "emit": ()},
    "CoSimulation": {"children": {}, "emit": ()},
    "ModelExchange": {"children": {}, "emit": ()},
    "DefaultExperiment": {"children": {}, "emit": ()},
    "UnitDefinitions": {"children": {"Unit": (1, None)}, "emit": ("Unit",)},
    "Unit": {"children": {"DisplayUnit": (0, None)}, "emit": ("DisplayUnit",)},
    "DisplayUnit": {"children": {}, "emit": ()},
    "VendorAnnotations": {"children": {"Tool": (0, None)}, "emit": ("Tool",)},
    "Tool": {"children": {"Data": (0, None)}, "emit": ("Data",)},
    "Data": {"children": {}, "emit": (), "text": True},
    "ModelVariables": {"children": {"ScalarVariable": (1, None)}, "emit": ("ScalarVariable",)},
    "ScalarVariable": {"children": {}, "emit": (),
                       "choice": ("Real", "Integer", "Boolean", "String", "Enumeration")},
    "Real": {"children": {}, "emit": ()},
    "Integer": {"children": {}, "emit": ()},
    "Boolean": {"children": {}, "emit": ()},
    "String": {"children": {}, "emit": ()},
    "Enumeration": {"children": {"Value": (1, None)}, "emit": ("Value",)},
    "Value": {"children": {}, "emit": ()},
}
TYPED_CHILDREN = ELEMENTS["ScalarVariable"]["choice"]
#: The unique-name children this module stores as a list, and so must refuse to key twice. A
#: duplicated ScalarVariable name is checked later instead, where the refusal can name the value
#: reference the second copy collides with.
NAMED_CHILDREN = ("Unit", "DisplayUnit", "Tool", "Value")
#: ModelOptions attributes that repeat an implementation attribute and must therefore agree with it.
OPTION_OVERLAP = ("model_identifier", "needs_execution_tool",
                  "can_handle_variable_communication_step_size", "can_interpolate_inputs",
                  "max_output_derivative_order", "can_run_as_dummy_component",
                  "provides_intermediate_update", "might_return_early_from_do_step",
                  "can_get_and_set_fmu_state", "can_serialize_fmu_state")
#: FMI 2.0 platform tokens and the shared-library suffix each one names.
PLATFORMS = {"win64": "dll", "linux64": "so", "darwin64": "dylib"}
#: Edition 6 primitive -> (FMI 2.0 type, domain low, domain high) for the variables it can land on.
EDITION6_FMI_TYPES = {"uint8": ("Integer", 0, 255), "uint16": ("Integer", 0, 65535),
                      "uint32": ("Integer", 0, 4294967295), "int8": ("Integer", -128, 127),
                      "int16": ("Integer", -32768, 32767),
                      "int32": ("Integer", -2147483648, 2147483647),
                      "bool": ("Boolean", None, None), "string": ("String", None, None),
                      "float": ("Real", None, None), "float32": ("Real", None, None),
                      "float64": ("Real", None, None)}
#: Losses this projection declares about FMI's own type system, separate from the ledger's list.
PROJECTION_LOSSES = {"Integer": ("signedness",), "Real": (), "Boolean": (), "String": ()}
#: Which document node can hold a unit for each FMI 2.0 variable type.
UNIT_CARRIERS = {"Real": "ScalarVariable/@unit", "Integer": "UnitDefinitions/Unit/@name",
                 "Boolean": "UnitDefinitions/Unit/@name", "String": "UnitDefinitions/Unit/@name",
                 "Enumeration": "UnitDefinitions/Unit/@name"}


class FmiRefusal(ValueError):
    """Every rejection this module makes, carrying the machine-readable refusal token."""

    def __init__(self, reason: str, detail: str) -> None:
        self.reason = reason
        super().__init__(f"{reason}: {detail}")


def require(condition: bool, reason: str, detail: str) -> None:
    if not condition:
        raise FmiRefusal(reason, detail)


def sha256_hex(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _validate_value(kind: str, value: str, element: str, xml_name: str) -> str:
    if kind == "bool":
        require(value in BOOL_SPELLING, "BOOLEAN_SPELLING",
                f"{element}/@{xml_name} is {value!r}; FMI 2.0 writes booleans as {list(BOOL_SPELLING)},"
                " and admitting another spelling would let bytes this module reads as false reach a"
                " reader that refuses them")
        return value
    pattern = KIND_PATTERNS[kind]
    if kind == "ident":
        require(pattern.fullmatch(value) is not None, "MODEL_IDENTIFIER_INVALID",
                f"{element}/@{xml_name} is {value!r}; FMI 2.0 requires a plain C identifier here because"
                " the value names a shared library, and this module checks that shape only - it never"
                " loads the library it names")
        return value
    require(pattern.fullmatch(value) is not None, "ATTRIBUTE_VALUE_INVALID",
            f"{element}/@{xml_name} is {value!r}, which does not match the {kind} form admitted here")
    if kind in UINT_LIMITS:
        require(int(value) <= UINT_LIMITS[kind], "ATTRIBUTE_RANGE",
                f"{element}/@{xml_name} is {value!r}, above the bound {UINT_LIMITS[kind]}")
    return value


def _child_where(where: str, name: str, index: int, count: int) -> str:
    return f"{where}/{name}" if count == 1 else f"{where}/{name}[{index}]"


def _parse_node(node: ET.Element, element: str, where: str, notes: list[str]) -> dict[str, Any]:
    spec = ELEMENTS[element]
    decls = ATTRIBUTES[element]
    declared = {xml for _key, xml, _kind, _required in decls}
    stray = sorted(name for name in node.attrib if name not in declared)
    require(not stray, "ATTRIBUTE_UNKNOWN",
            f"{where} carries {['@' + name for name in stray]} which the admitted FMI 2.0 subset does not"
            f" define; admitted are {sorted('@' + name for name in declared)} - an ignored attribute is a"
            " lost constraint, so this refuses")
    out: dict[str, Any] = {"element": element}
    for key, xml_name, kind, needed in decls:
        raw = node.attrib.get(xml_name)
        if raw is None:
            require(not needed, "ATTRIBUTE_MISSING",
                    f"{where} declares no required @{xml_name}, which FMI 2.0 requires to be present")
            continue
        out[key] = _validate_value(kind, raw, element, xml_name)
    if element == "ScalarVariable":
        for key, allowed in (("causality", CAUSALITY), ("variability", VARIABILITY)):
            value = out.get(key)
            if value is not None and value not in allowed:
                hint = FOREIGN_ATTRIBUTES.get(f"{key}={value}")
                require(False, "ENUM_VALUE_UNKNOWN",
                        f"{where} @{key} is {value!r}, outside the FMI 2.0 vocabulary {list(allowed)}"
                        + (f"; {hint}" if hint else ""))
    if spec.get("text"):
        require(not len(node), "TEXT_CHILD_FORBIDDEN", f"{where} mixes text and child elements")
        out["text"] = (node.text or "").strip()
    else:
        require(not (node.text or "").strip(), "TEXT_UNEXPECTED",
                f"{where} carries element text, which no element of the admitted FMI 2.0 subset may hold")
    allowed = spec["children"]
    choice = spec.get("choice")
    admitted = set(allowed) | set(choice or ())
    seen: dict[str, list[ET.Element]] = {}
    for child in node:
        require(not (child.tail or "").strip(), "TEXT_UNEXPECTED",
                f"{where} carries the text {(child.tail or '').strip()[:80]!r} after a child element;"
                " no element of the admitted FMI 2.0 subset mixes content and children, so text here"
                " would be structure the tree cannot hold")
        require("}" not in child.tag, "NAMESPACE_UNSUPPORTED",
                f"{where} has a namespaced child {child.tag!r}; the FMI 2.0 model description is written"
                " without an XML namespace")
        name = child.tag
        if element == "Unit" and name in UNIT_DIMENSION_ELEMENTS:
            require(False, "UNIT_BASE_DIMENSIONS_UNMODELED",
                    f"{where} decomposes its unit into <{name}> base dimensions; the dimensional content is"
                    " the constraint the unit carries, so flattening it to a bare name would publish a unit"
                    " whose meaning this module no longer holds")
        require(name in admitted, "ELEMENT_OUT_OF_SUBSET",
                f"{where} has a child <{name}> that the admitted FMI 2.0 subset does not carry; "
                + (FOREIGN_ELEMENTS.get(name) or
                   f"admitted children are {sorted(admitted)}"))
        seen.setdefault(name, []).append(child)
    if choice:
        picked = [name for name in choice if name in seen]
        require(len(picked) == 1, "TYPED_CHILD_MISSING" if not picked else "TYPED_CHILD_AMBIGUOUS",
                f"{where} carries {len(picked)} type elements {picked}; a ScalarVariable names exactly one"
                f" of {list(choice)}")
        require(len(seen[picked[0]]) == 1, "TYPED_CHILD_AMBIGUOUS",
                f"{where} repeats <{picked[0]}> {len(seen[picked[0]])} times; one variable carries one"
                " value constraint, so keeping the first copy would drop the bounds the later ones state")
        typed = _parse_node(seen[picked[0]][0], picked[0], f"{where}/{picked[0]}", notes)
        out["type"] = typed
        return out
    for name, (low, high) in allowed.items():
        found = seen.get(name, [])
        upper = MAX_NODES if high is None else high
        require(low <= len(found) <= upper, "CHILD_CARDINALITY",
                f"{where} has {len(found)} <{name}> children; the admitted grammar allows at least {low}"
                + (" and up to the node budget" if high is None else f" and at most {high}"))
        keyed = [item.attrib.get("name") for item in found] if name in NAMED_CHILDREN else []
        if keyed:
            duplicates = sorted({repr(value) for value in keyed if keyed.count(value) > 1})
            require(len(set(keyed)) == len(keyed), "DUPLICATE_CHILD_NAME",
                    f"{where} declares <{name}> more than once under the name(s) {duplicates}; the second"
                    " copy would be indistinguishable from the first to any reader")
        order = found
        if name != "ScalarVariable" and len(found) > 1:
            order = sorted(found, key=lambda item: item.attrib.get("name") or "")
            notes.append(f"{where}/{name}: {len(found)} children re-ordered canonically by @name")
        if order:
            count = len(order)
            out[name] = [_parse_node(item, name, _child_where(where, name, index, count), notes)
                         for index, item in enumerate(order, 1)]
    return out


def parse_model_description(raw: bytes) -> dict[str, Any]:
    """Read FMI 2.0 descriptor bytes into a validated model tree, refusing what is not modelled."""
    require(isinstance(raw, bytes) and 1 <= len(raw) <= MAX_XML, "XML_SIZE",
            f"descriptor is {len(raw) if isinstance(raw, bytes) else type(raw).__name__} bytes;"
            f" expected 1..{MAX_XML} bytes of XML")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeError as error:
        raise FmiRefusal("XML_NOT_UTF8", f"descriptor bytes are not UTF-8: {error}") from error
    require(re.search(r"<!\s*(DOCTYPE|ENTITY)", text, re.IGNORECASE) is None, "DTD_REFUSED",
            "the descriptor declares a DOCTYPE or ENTITY, which would let content outside these bytes"
            " decide what the model is")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as error:
        raise FmiRefusal("XML_INVALID", f"the descriptor is not well-formed XML: {error}") from error
    require("}" not in root.tag, "NAMESPACE_UNSUPPORTED",
            f"root element {root.tag!r} carries a namespace; the FMI 2.0 model description is written"
            " without one")
    require(root.tag == "fmiModelDescription", "ROOT_ELEMENT",
            f"root element is <{root.tag}>; expected <fmiModelDescription>")
    require(sum(1 for _ in root.iter()) <= MAX_NODES, "XML_ELEMENT_BUDGET",
            f"the descriptor exceeds the {MAX_NODES}-element budget")
    notes: list[str] = []
    model = _parse_node(root, "fmiModelDescription", "fmiModelDescription", notes)
    _check_model(model, notes)
    units = _unit_entries(model)
    return {"schema": "zarc.fmi2.model-description/1", "document_sha256": sha256_hex(raw),
            "model": model, "normalizations": notes,
            "counts": {"model_variables": len(_variables(model)),
                       "units_declared": len(units),
                       "implementations": sum(1 for name in ("CoSimulation", "ModelExchange")
                                              if name in model)},
            "fmi_version": model["fmi_version"],
            "scope": "DESCRIPTOR_METADATA_ONLY_NO_C_INTERFACE", "instantiation": "NOT RUN",
            "solver_execution": "NOT RUN", "schema_validation": "NOT RUN", "acceptance": "NOT RUN"}


def _compare(kind: str, value: str) -> Any:
    return float(value) if kind == "Real" else int(value)


def _variables(model: dict[str, Any]) -> list[dict[str, Any]]:
    """The declared ScalarVariable nodes, below the single `ModelVariables` container."""
    containers = model.get("ModelVariables", [])
    return list(containers[0].get("ScalarVariable", [])) if containers else []


def _unit_entries(model: dict[str, Any]) -> list[dict[str, Any]]:
    """Every declared `Unit` node, from the single optional `UnitDefinitions` container."""
    containers = model.get("UnitDefinitions", [])
    return list(containers[0].get("Unit", [])) if containers else []


def _unit_map(model: dict[str, Any]) -> dict[str, set[str]]:
    return {unit["name"]: {item["name"] for item in unit.get("DisplayUnit", [])}
            for unit in _unit_entries(model)}


def _check_model(model: dict[str, Any], notes: list[str]) -> None:
    version = model["fmi_version"]
    require(FMI_VERSION.fullmatch(version) is not None, "FMI_VERSION_UNSUPPORTED",
            f"observed fmiVersion {version!r}; this surface reads the FMI 2.x model description family"
            f" ({FAMILY}). A 3.0 descriptor is a different document: it moves the capability elements"
            " under <SimulationInfo>, renames VendorAnnotations to <Annotations> and re-types variables"
            " as <Float>/<UInt16>, so reading 3.0 bytes as 2.x would silently misattribute their"
            " constraints")
    convention = model.get("variable_naming_convention")
    if convention is not None:
        require(convention in ("flat", "structured"), "ENUM_VALUE_UNKNOWN",
                "fmiModelDescription/@variableNamingConvention is "
                f"{convention!r}, outside the FMI 2.0 pair ['flat', 'structured']")
    implementations = {name: model[name][0] for name in ("CoSimulation", "ModelExchange") if name in model}
    require(bool(implementations), "IMPLEMENTATION_ABSENT",
            "the descriptor declares neither <CoSimulation> nor <ModelExchange>, so it names no"
            " interface that any part of it could be used with")
    options = model.get("ModelOptions", [None])[0]
    if options is not None:
        for key in OPTION_OVERLAP:
            if key not in options:
                continue
            for name, implementation in implementations.items():
                if key not in implementation:
                    continue
                require(implementation[key] == options[key], "OPTION_CONFLICT",
                        f"@{_xml_name(key)} is {options[key]!r} on ModelOptions but"
                        f" {implementation[key]!r} on {name}: one capability stated twice with two"
                        " values has no defensible answer, so neither is taken")
    units = _unit_map(model)
    co_simulation = "CoSimulation" in model
    names: dict[str, str] = {}
    references: dict[str, str] = {}
    for where_index, variable in enumerate(_variables(model), 1):
        identity = variable["name"]
        where = f"ScalarVariable[{where_index}] {identity!r}"
        require(identity not in names, "DUPLICATE_VARIABLE_NAME",
                f"{where} repeats a name already used by valueReference {names.get(identity)}; FMI 2.0"
                " addresses a variable by name, so a second copy of the name is an unresolvable reference")
        reference = variable["value_reference"]
        require(reference not in references, "DUPLICATE_VALUE_REFERENCE",
                f"{where} repeats valueReference {reference}, already declared by variable"
                f" {references.get(reference)!r}; FMI 2.0 requires value references to be unique within"
                " the model")
        names[identity] = reference
        references[reference] = identity
        had_causality, had_variability = "causality" in variable, "variability" in variable
        causality = variable.setdefault("causality", "local")
        variability = variable.setdefault("variability", "continuous")
        if not (had_causality and had_variability):
            missing = [name for name, held in (("causality", had_causality),
                                               ("variability", had_variability)) if not held]
            notes.append(f"{where}: {' and '.join(missing)} written as the FMI 2.0 default "
                         + ", ".join(f"{name}={variable[name]}" for name in missing))
        forbidden = VARIABLE_LAW.get((causality, variability))
        require(forbidden is None, "CAUSALITY_VARIABILITY_FORBIDDEN",
                f"{where} pairs causality={causality!r} with variability={variability!r}, which FMI 2.0"
                f" forbids: {forbidden}")
        if "can_handle_multiple_set_per_time_instant" in variable:
            require(co_simulation, "CS_ONLY_ATTRIBUTE",
                    f"{where} declares canHandleMultipleSetPerTimeInstant, which FMI 2.0 defines for"
                    " co-execution only; this descriptor names no <CoSimulation> implementation")
        if variability == "fixed" and "start" not in variable["type"]:
            require(False, "START_REQUIRED_FOR_FIXED",
                    f"{where} is variability=fixed and declares no start value; a fixed variable takes its"
                    " only value from the descriptor, so without a start the document leaves it undefined")
        _check_typed(variable, where, units)
    if "DefaultExperiment" in model:
        experiment = model["DefaultExperiment"][0]
        if "start_time" in experiment and "stop_time" in experiment:
            require(float(experiment["start_time"]) < float(experiment["stop_time"]),
                    "EXPERIMENT_INTERVAL_EMPTY",
                    f"DefaultExperiment startTime {experiment['start_time']} is not below stopTime"
                    f" {experiment['stop_time']}; the descriptor states an interval no experiment could run")


def _xml_name(key: str) -> str:
    for name, xml, _kind, _required in ATTRIBUTES["ModelOptions"]:
        if name == key:
            return xml
    return key


def _check_typed(variable: dict[str, Any], where: str, units: dict[str, set[str]]) -> None:
    typed = variable["type"]
    kind = typed["element"]
    if kind == "Boolean":
        return
    low, high = typed.get("min"), typed.get("max")
    if low is not None and high is not None:
        require(_compare(kind, low) <= _compare(kind, high), "BOUNDS_INVERTED",
                f"{where}/{kind} declares min={low} above max={high}; an inverted interval admits no value")
    start = typed.get("start")
    if start is not None and kind != "Enumeration":
        for bound, token in ((low, "min"), (high, "max")):
            if bound is None:
                continue
            inside = (_compare(kind, start) >= _compare(kind, bound) if token == "min"
                      else _compare(kind, start) <= _compare(kind, bound))
            require(inside, "START_OUTSIDE_BOUNDS",
                    f"{where}/{kind} declares start={start} outside the [{low}, {high}] interval the"
                    " descriptor itself states; an out-of-range start is a lost constraint, not a default")
    if kind == "Enumeration":
        values = [item["value"] for item in typed.get("Value", [])]
        repeats = sorted({value for value in values if values.count(value) > 1})
        require(not repeats, "ENUMERATION_VALUE_DUPLICATE",
                f"{where}/Enumeration declares the numeric value(s) {repeats} under more than one name; the"
                " descriptor would state an ambiguous set of admitted states, so no start value can be"
                " checked against it")
    if kind == "Enumeration" and start is not None:
        admitted = sorted(item["value"] for item in typed.get("Value", []))
        require(start in admitted, "ENUMERATION_START_UNDECLARED",
                f"{where}/Enumeration start={start} is not one of the declared enumeration values"
                f" {admitted}")
    if kind != "Real":
        return
    unit, display = typed.get("unit"), typed.get("display_unit")
    if unit is None:
        require(display is None, "DISPLAY_UNIT_WITHOUT_UNIT",
                f"{where}/Real declares displayUnit={display!r} with no unit; FMI 2.0 attaches a display"
                " unit to a declared Unit, so a lone display unit resolves to nothing")
        return
    require(unit in units, "UNIT_UNDEFINED",
            f"{where}/Real references unit {unit!r}, which UnitDefinitions does not define; the declared"
            f" units are {sorted(units)}. Dropping the reference would silently re-type the variable as"
            " unitless, so this refuses rather than dropping it")
    if display is not None:
        require(display in units[unit], "DISPLAY_UNIT_UNDEFINED",
                f"{where}/Real references displayUnit {display!r}, which Unit {unit!r} does not declare;"
                f" that unit carries display units {sorted(units[unit])}")


def _escape(value: str, attribute: bool) -> str:
    text = (value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
    return text.replace('"', "&quot;") if attribute else text


def _emit_node(node: dict[str, Any], depth: int, lines: list[str]) -> None:
    element = node["element"]
    indent = "  " * depth
    opened = [indent + "<" + element]
    for key, xml_name, _kind, _required in ATTRIBUTES[element]:
        if key in node:
            opened.append(f' {xml_name}="{_escape(str(node[key]), True)}"')
    if "type" in node:
        children = [node["type"]]
    else:
        children = [child for name in ELEMENTS[element]["emit"] for child in node.get(name, [])]
    body = node.get("text")
    if not children and not body:
        lines.append("".join(opened) + "/>")
        return
    lines.append("".join(opened) + ">")
    if body:
        lines.append("  " * (depth + 1) + _escape(body, False))
    for child in children:
        _emit_node(child, depth + 1, lines)
    lines.append(f"{indent}</{element}>")


def _root_of(model: Any) -> dict[str, Any]:
    root = model["model"] if isinstance(model, dict) and model.get("schema") else model
    require(isinstance(root, dict) and root.get("element") == "fmiModelDescription", "MODEL_SHAPE",
            f"expected a parsed fmiModelDescription tree, got {type(model).__name__}"
            + (f" rooted at {root.get('element')!r}" if isinstance(root, dict) else ""))
    return root


def serialize_model_description(model: Any) -> bytes:
    """Write the parsed tree back out as an FMI 2.0 descriptor, in this module's canonical order.

    Element order and attribute order are fixed by the tables above, so the same tree always yields
    the same bytes; that is what makes the pinned vector below a pin rather than a tautology.
    """
    lines = ['<?xml version="1.0" encoding="UTF-8"?>']
    _emit_node(_root_of(model), 0, lines)
    return ("\n".join(lines) + "\n").encode("utf-8")


def model_signature(model: Any) -> dict[str, Any]:
    """The two things a round-trip must hold: every node's attribute set, and the variable list."""
    root = _root_of(model)
    attribute_sets: dict[str, set[str]] = {}
    variables: list[tuple[Any, ...]] = []

    def walk(node: dict[str, Any], path: str) -> None:
        spec = ELEMENTS[node["element"]]
        held = set(spec["children"]) | set(spec.get("choice") or ()) | {"element", "text", "type"}
        keys = {key for key in node if key not in held}
        attribute_sets.setdefault(path, set()).update(keys)
        if node["element"] == "ScalarVariable":
            typed = node["type"]
            variables.append((node["name"], node["value_reference"], node["causality"],
                              node["variability"], typed["element"],
                              tuple(typed.get(key) for key in
                                    ("start", "min", "max", "nominal", "unit", "display_unit", "quantity"))))
        children = [node["type"]] if "type" in node else [
            child for name in ELEMENTS[node["element"]]["emit"] for child in node.get(name, [])]
        for child in children:
            step = child["element"] if child["element"] != "ScalarVariable" else "ScalarVariable[]"
            walk(child, f"{path}/{step}")

    walk(root, "fmiModelDescription")
    return {"attribute_sets": {path: sorted(keys) for path, keys in sorted(attribute_sets.items())},
            "variables": variables, "variable_count": len(variables)}


def _entry_refusal(name: str) -> None:
    require(bool(name), "ENTRY_NAME_EMPTY", "the archive carries a member with an empty name")
    require(not (name.startswith("/") or re.match(r"^[A-Za-z]:", name) or name.startswith("\\\\")),
            "ENTRY_ABSOLUTE_PATH",
            f"archive member {name!r} names an absolute path or a drive letter, so it would be written"
            " beside the extraction root instead of inside it")
    require("\\" not in name, "ENTRY_BACKSLASH",
            f"archive member {name!r} separates path components with a backslash; FMU layout uses forward"
            " slashes, so a backslash name lands as one stray file on POSIX and as an escape on Windows")
    require(".." not in name.split("/"), "ENTRY_ZIP_SLIP",
            f"archive member {name!r} traverses above the extraction root with a '..' component;"
            " extracting it would write outside the FMU")
    require(not name.endswith("/"), "ENTRY_NOT_A_FILE",
            f"archive member {name!r} is a directory entry, not a stored file")
    require(all(name.split("/")), "ENTRY_NAME_EMPTY",
            f"archive member {name!r} carries an empty path component; a doubled slash lands at a"
            " different place on every platform, so no extraction target can be stated for it")


def _checked_entries(names: list[str]) -> None:
    seen: set[str] = set()
    for name in names:
        _entry_refusal(name)
        require(name not in seen, "DUPLICATE_ENTRY",
                f"archive member {name!r} appears more than once; the later copy would silently replace"
                " the earlier one at extraction time, and the reader could not tell which it got")
        seen.add(name)
    require(DESCRIPTOR in seen, "MISSING_MODEL_DESCRIPTION",
            f"the container holds no {DESCRIPTOR} at its root, so nothing in it says which model it is")


def build_fmu_container(model: Any, *, platform: str = "linux64",
                        sources: tuple[tuple[str, str], ...] = ()) -> bytes:
    """Write an FMU-shaped ZIP: the descriptor at the root plus named source text, and no native entry.

    Deterministic by construction - members are stored sorted by path with a fixed timestamp - so the
    same tree and sources give the same archive bytes and the same digest manifest. The platform binary
    slot is deliberately not filled: no native build participates in this wave, and a stand-in file
    would read as a real shared library to the next consumer.
    """
    require(platform in PLATFORMS, "PLATFORM_UNKNOWN",
            f"platform {platform!r} is not one of the FMI 2.0 64-bit platform tokens"
            f" {sorted(PLATFORMS)}")
    require(isinstance(sources, tuple) and all(isinstance(item, tuple) and len(item) == 2
                                             and isinstance(item[0], str) and isinstance(item[1], str)
                                             for item in sources), "SOURCE_SHAPE",
            "sources must be a tuple of (path, text) pairs")
    members: dict[str, bytes] = {DESCRIPTOR: serialize_model_description(model)}
    for path, body in sources:
        _entry_refusal(path)
        require(path != DESCRIPTOR, "DUPLICATE_ENTRY",
                f"source path {path!r} would overwrite {DESCRIPTOR} in the container")
        encoded = body.encode("utf-8")
        require(len(encoded) <= MAX_ENTRY, "ENTRY_SIZE",
                f"source {path!r} is {len(encoded)} bytes, above the bound {MAX_ENTRY}")
        members[path] = encoded
    _checked_entries(sorted(members))
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(members):
            info = zipfile.ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            info.create_system = 3
            archive.writestr(info, members[path])
    return stream.getvalue()


def read_fmu_container(raw: bytes, *, platform: str = "linux64",
                       pinned_descriptor_sha256: str | None = None) -> dict[str, Any]:
    """Read an FMU ZIP's layout and digest manifest, and name the native entry that is absent.

    ``pinned_descriptor_sha256`` is the digest the caller vouched for elsewhere. When it is given,
    the descriptor the archive actually holds has to digest to it, so a member substituted after the
    container was written refuses by name instead of being reported as the pinned model.
    """
    require(isinstance(raw, bytes) and 1 <= len(raw) <= MAX_ZIP, "ZIP_SIZE",
            f"container is {len(raw) if isinstance(raw, bytes) else type(raw).__name__} bytes;"
            f" expected 1..{MAX_ZIP} bytes")
    require(platform in PLATFORMS, "PLATFORM_UNKNOWN",
            f"platform {platform!r} is not one of the FMI 2.0 64-bit platform tokens"
            f" {sorted(PLATFORMS)}")
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except (zipfile.BadZipFile, OSError) as error:
        raise FmiRefusal("ZIP_UNREADABLE", f"the container is not a readable ZIP archive: {error}") from error
    entries: list[dict[str, Any]] = []
    descriptor_bytes = b""
    with archive:
        _checked_entries([info.filename for info in archive.infolist()])
        for info in sorted(archive.infolist(), key=lambda item: item.filename):
            _entry_refusal(info.filename)
            require(not info.flag_bits & 0x1, "ENTRY_ENCRYPTED",
                    f"archive member {info.filename!r} is encrypted, so its bytes cannot be digested")
            require(info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED), "ENTRY_COMPRESSION",
                    f"archive member {info.filename!r} uses compression method {info.compress_type},"
                    " outside the stored/deflate pair an FMU container is read with")
            require(info.file_size <= MAX_ENTRY, "ENTRY_SIZE",
                    f"archive member {info.filename!r} declares {info.file_size} bytes, above the bound"
                    f" {MAX_ENTRY}")
            body = archive.read(info)
            require(len(body) == info.file_size, "ENTRY_SIZE_MISMATCH",
                    f"archive member {info.filename!r} declared {info.file_size} bytes and yielded"
                    f" {len(body)}")
            entries.append({"path": info.filename, "bytes": len(body), "sha256": sha256_hex(body)})
            if info.filename == DESCRIPTOR:
                descriptor_bytes = body
    parsed = parse_model_description(descriptor_bytes)
    root = parsed["model"]
    descriptor_digest = sha256_hex(descriptor_bytes)
    require(descriptor_digest == entries[[item["path"] for item in entries].index(DESCRIPTOR)]["sha256"],
            "DESCRIPTOR_DIGEST", "the descriptor digest recorded in the manifest disagrees with its own"
            " bytes. Both sides come from the same read, so this arm is an invariant self-check on"
            " sha256_hex and the member reader, kept to catch a future codec change, not an input law")
    require(pinned_descriptor_sha256 is None or descriptor_digest == pinned_descriptor_sha256,
            "DESCRIPTOR_DIGEST", f"the archive's {DESCRIPTOR} digests to {descriptor_digest}, not the"
            f" {pinned_descriptor_sha256!r} the caller pinned: the member was substituted after the"
            " container was written, and a descriptor that reproduces cleanly from its own tree is still"
            " not the descriptor the caller vouched for")
    require(descriptor_bytes == serialize_model_description(root), "DESCRIPTOR_CANONICAL",
            f"the container's {DESCRIPTOR} does not reproduce byte-for-byte from the tree read out of it,"
            " so the archive carries structure this reader did not account for")
    implementations = root.get("CoSimulation", root.get("ModelExchange"))
    identifier = implementations[0]["model_identifier"]
    expected = f"{BINARY_ROOT}/{platform}/{identifier}.{PLATFORMS[platform]}"
    present = [item for item in entries if item["path"] == expected]
    return {"schema": "zarc.fmi2.fmu-container/1", "container_sha256": sha256_hex(raw),
            "entry_count": len(entries), "entries": entries,
            "model_description_sha256": descriptor_digest,
            "descriptor": {"fmi_version": root["fmi_version"], "model_name": root["model_name"],
                           "guid": root["guid"], "model_identifier": identifier, "platform": platform,
                           "implementations": [name for name in ("CoSimulation", "ModelExchange")
                                               if name in root]},
            "binary_slot": {"path": expected, "present": bool(present),
                            "status": "PRESENT_READ_NOT_LOADED" if present else "ABSENT_NOT_BUILT",
                            "reason": ("the container does carry a file at this path; this reader records"
                                       " its name, byte count and digest only, never loads it and calls no"
                                       " FMI C function, so its contents say nothing about behavior"
                                       if present else
                                       "no native build participates in this wave, so a container produced"
                                       " here carries a descriptor and source text but no shared library;"
                                       " the slot is named rather than filled with a stand-in file")},
            "layout": "FMI 2.0 container layout: " + DESCRIPTOR + " at the archive root"
                      + (", binary slot named and empty" if not present else ", binary entry present"),
            "scope": "CONTAINER_LAYOUT_AND_DIGESTS_ONLY", "instantiation": "NOT RUN",
            "c_interface": "NOT_IMPLEMENTED",
            "native_library": "PRESENT_READ_NOT_LOADED" if present else "ABSENT_NOT_BUILT",
            "acceptance": "NOT RUN"}


def tuple_unit_definition(row: dict[str, Any]) -> dict[str, Any]:
    """The `Unit` entry an Edition 6 row's unit needs, read from the row rather than restated."""
    for field in ("unit", "datatype", "direction", "selector"):
        require(field in row, "ROW_INCOMPLETE", f"the Edition 6 row carries no {field!r} field")
    unit = row["unit"]
    require(isinstance(unit, str) and LABEL.fullmatch(unit) is not None, "UNIT_UNSPELLABLE",
            f"Edition 6 unit {unit!r} is not a string an FMI 2.0 Unit element can carry; FMI 2.0 names a"
            " unit with a normalized string and writes its dimensions in child elements instead")
    return {"element": "Unit", "name": unit}


def tuple_variable(row: dict[str, Any], *, value_reference: int, start: Any,
                   unit: str | None = None) -> dict[str, Any]:
    """Declare the ScalarVariable an Edition 6 tuple projects onto, from the row's own fields.

    Nothing here is inferred from memory: `datatype` picks the FMI type and its domain, `direction`
    picks the causality, `selector` is the variable name and `meaning` the description. The synthetic
    label the caller must read is that this variable names an Edition 6 tuple that no FMI toolchain
    was asked about - it is a declaration authored in ZARC, not a descriptor a tool produced.
    """
    for field in ("target", "edition", "selector", "member", "datatype", "unit", "direction", "meaning"):
        require(field in row, "ROW_INCOMPLETE", f"the Edition 6 row carries no {field!r} field")
    require(isinstance(row["meaning"], str) and TEXT.fullmatch(row["meaning"]) is not None,
            "MEANING_UNSPELLABLE",
            f"Edition 6 meaning {row['meaning']!r} is not a string an FMI 2.0 ScalarVariable/@description"
            " can hold, and meaning is the obligation this projection must preserve")
    require(row["member"] == "property", "MEMBER_UNSUPPORTED",
            f"Edition 6 member kind {row['member']!r}: only a property projects onto a model variable, in"
            " FMI 2.0 an event or an operation has no scalar-variable spelling")
    require(row["direction"] in ("in", "out", "both"), "DIRECTION_INVALID",
            f"row direction {row['direction']!r} is not in, out or both")
    mapped = EDITION6_FMI_TYPES.get(row["datatype"])
    require(mapped is not None, "DATATYPE_UNSUPPORTED",
            f"Edition 6 datatype {row['datatype']!r} has no FMI 2.0 scalar type here; admitted are"
            f" {sorted(EDITION6_FMI_TYPES)}")
    kind, low, high = mapped
    require(LABEL.fullmatch(row["unit"]) is not None, "UNIT_UNSPELLABLE",
            f"Edition 6 unit {row['unit']!r} is not a string an FMI 2.0 Unit element can name, so the"
            " tuple's unit has no spelling in this document type")
    typed: dict[str, Any] = {"element": kind}
    if kind == "Boolean":
        require(isinstance(start, bool), "VALUE_NOT_BOOLEAN",
                f"start {start!r} for a {row['datatype']} variable is not a bool")
        typed["start"] = "true" if start else "false"
    elif kind == "Real":
        require(isinstance(start, (int, float)) and not isinstance(start, bool), "VALUE_NOT_REAL",
                f"start {start!r} for a {row['datatype']} variable is not a number")
        typed["start"] = repr(float(start))
        typed["unit"] = row["unit"] if unit is None else unit
    else:
        require(isinstance(start, int) and not isinstance(start, bool), "VALUE_NOT_INTEGER",
                f"start {start!r} for a {row['datatype']} variable is not an int")
        typed["start"], typed["min"], typed["max"] = str(start), str(low), str(high)
        require(low <= start <= high, "DATATYPE_RANGE_EXCEEDED",
                f"start {start} is outside the [{low}, {high}] domain Edition 6 datatype"
                f" {row['datatype']!r} states")
    require(NAME.fullmatch(row["selector"]) is not None, "SELECTOR_UNSPELLABLE",
            f"Edition 6 selector {row['selector']!r} is not a name an FMI 2.0 ScalarVariable can carry")
    variable = {"element": "ScalarVariable", "name": row["selector"],
                "value_reference": str(value_reference),
                "causality": "output" if row["direction"] == "out" else "input",
                "variability": {"Integer": "discrete", "Real": "continuous"}.get(kind, "tunable"),
                "description": row["meaning"], "type": typed}
    return variable


def verify_tuple_projection(row: dict[str, Any], parsed: Any, *, variable_name: str,
                            acknowledged_losses: list[str]) -> dict[str, Any]:
    """Check a parsed descriptor against an Edition 6 tuple and report what survived the trip.

    The unit is checked where FMI 2.0 can actually carry it: as the variable's own `unit` reference
    for a `Real`, and for every other type as a declared `Unit` entry in the document. Both paths
    compare against the row's unit string, so a descriptor that names a different unit refuses instead
    of reconciling it -- the row's own `unit_convention` says the placeholder admits no conversion.
    """
    model = parsed["model"] if isinstance(parsed, dict) and "model" in parsed else parsed
    require(isinstance(row.get("unit"), str) and isinstance(row.get("datatype"), str), "ROW_INCOMPLETE",
            "the Edition 6 row carries no usable unit or datatype field")
    matches = [item for item in _variables(model) if item["name"] == variable_name]
    require(len(matches) == 1, "VARIABLE_NOT_DECLARED",
            f"the descriptor declares {len(matches)} variables named {variable_name!r}; the tuple projects"
            " onto exactly one")
    variable = matches[0]
    typed = variable["type"]
    require(variable["name"] == row["selector"], "SELECTOR_NOT_PRESERVED",
            f"variable name {variable['name']!r} vs row selector {row['selector']!r}: the tuple is keyed by"
            " its selector, so a renamed variable answers a different question")
    declared = _unit_map(model)
    carrier = UNIT_CARRIERS.get(typed["element"], "none")
    observed = typed.get("unit") if typed["element"] == "Real" else None
    if typed["element"] == "Real":
        require(observed is not None, "UNIT_NOT_PRESERVED",
                f"the {typed['element']} variable carries no unit attribute, so the Edition 6 unit"
                f" {row['unit']!r} has no place in the document")
    else:
        require(row["unit"] in declared, "UNIT_NOT_PRESERVED",
                f"FMI unit strings in the document are {sorted(declared)}, which do not include the"
                f" Edition 6 row unit {row['unit']!r}; FMI 2.0 gives a {typed['element']} variable no unit"
                " attribute, so the declared Unit entries are the only place that unit can survive, and a"
                " descriptor that does not name it does not carry it")
    if observed is not None:
        require(observed == row["unit"], "UNIT_NOT_PRESERVED",
                f"FMI unit string {observed!r} on variable {variable_name!r} disagrees with the Edition 6"
                f" row unit {row['unit']!r}; README.md:19 requires preserving unit exactly and the row's"
                f" unit_convention states {row.get('unit_convention', 'no conversion')!r}, so the two"
                " strings must be equal rather than reconciled")
    else:
        require(typed.get("display_unit") is None, "UNIT_NOT_PRESERVED",
                f"FMI 2.0 gives a {typed['element']} variable no unit, so a displayUnit on it cannot be"
                " tied to the Edition 6 row unit and refuses rather than being read as unitless")
    mapped = EDITION6_FMI_TYPES.get(row["datatype"])
    require(mapped is not None, "DATATYPE_UNSUPPORTED",
            f"Edition 6 datatype {row['datatype']!r} has no FMI 2.0 scalar type to be checked against;"
            f" admitted are {sorted(EDITION6_FMI_TYPES)}")
    expected_type, low, high = mapped
    require(typed["element"] == expected_type, "DATATYPE_NOT_PRESERVED",
            f"FMI type {typed['element']!r} vs Edition 6 datatype {row['datatype']!r}, which maps to"
            f" {expected_type!r}")
    if expected_type == "Integer":
        require("min" in typed and "max" in typed, "DATATYPE_RANGE_UNDECLARED",
                f"the {row['datatype']} variable declares no min/max, so the datatype's domain is not in"
                " the document at all")
        require(int(typed["min"]) >= low and int(typed["max"]) <= high, "DATATYPE_RANGE_EXCEEDED",
                f"variable interval [{typed['min']}, {typed['max']}] is wider than the [{low}, {high}]"
                f" domain Edition 6 datatype {row['datatype']!r} states")
    wanted = "output" if row["direction"] == "out" else "input"
    require(variable["causality"] == wanted, "DIRECTION_CAUSALITY_CONFLICT",
            f"variable causality {variable['causality']!r} vs row direction {row['direction']!r}: a"
            f" projection in that direction has to land on a {wanted!r} variable")
    obligations = list(row.get("required_preservation", []))
    checked: dict[str, bool] = {}
    for obligation in obligations:
        require(obligation in ("meaning", "unit"), "OBLIGATION_UNMODELED",
                f"the row requires {obligation!r}, which this projection cannot carry in an FMI 2.0"
                " descriptor; inventing a home for it would report an obligation as met")
        if obligation == "meaning":
            require(variable.get("description") == row["meaning"], "MEANING_NOT_PRESERVED",
                    f"variable description {variable.get('description')!r} vs row meaning"
                    f" {row['meaning']!r}; required_preservation names meaning")
        checked[obligation] = True
    losses = sorted(PROJECTION_LOSSES.get(typed["element"], ()))
    require(sorted(acknowledged_losses) == losses, "LOSS_NOT_ACKNOWLEDGED",
            f"acknowledged_losses {sorted(acknowledged_losses)} vs the losses this projection declares"
            f" {losses}: FMI 2.0 has no unsigned integer type, so an Edition 6 unsigned datatype lands on a"
            " signed Integer and the signedness has to be acknowledged by name rather than absorbed")
    return {"schema": "zarc.oaif6-fmi-tuple-projection/1", "row_id": row.get("id"),
            "target": row["target"], "edition": row["edition"], "selector": row["selector"],
            "member": row["member"], "datatype": row["datatype"], "unit": row["unit"],
            "meaning": row["meaning"], "direction": row["direction"],
            "variable": {"name": variable["name"], "value_reference": variable["value_reference"],
                         "causality": variable["causality"], "variability": variable["variability"],
                         "description": variable.get("description"), "fmi_type": typed["element"],
                         "start": typed.get("start"), "declared_domain": [typed.get("min"), typed.get("max")],
                         "unit_attribute": typed.get("unit"), "display_unit": typed.get("display_unit")},
            "unit_preserved": True, "unit_carrier": carrier, "declared_units": sorted(declared),
            "meaning_preserved": checked.get("meaning", False),
            "obligations_checked": checked, "projection_losses": losses,
            "edition6_permitted_loss": list(row.get("permitted_loss", [])),
            "clock": "ABSENT_FMI_2_0_DESCRIPTOR_CARRIES_NO_CLOCK_CONTRACT",
            "edition6_conversion_admissible": row.get("unit_convention", ""),
            "scope": "DESCRIPTOR_METADATA_BINDING_ONLY", "instantiation": "NOT RUN",
            "solver_execution": "NOT RUN", "native_protocol_support": "NOT_CONFERRED",
            "acceptance": "NOT RUN"}


def edition6_projection_for_tuple(target: str, edition: str, selector: str, *,
                                  value_reference: int = 7, start: Any = 0) -> dict[str, Any]:
    """Project a tuple the register states onto an FMI 2.0 descriptor, or refuse before the tree forms.

    The row is not an argument: :func:`.oaif6_binding_seam.fmi_row_for` resolves it through the pinned
    register and the interoperability ledger, so an unregistered tuple refuses ``MAPPING_ROW_ABSENT`` rather
    than binding to a remembered copy. The checked obligations and losses are the register's own.
    """
    resolved = binding_seam.fmi_row_for(target, edition, selector)
    row = resolved["row"]
    model = "ZarcE6TupleProjection"
    tree = {"element": "fmiModelDescription", "fmi_version": "2.0", "model_name": model,
            "guid": row["id"].lower(),
            "UnitDefinitions": [{"element": "UnitDefinitions", "Unit": [tuple_unit_definition(row)]}],
            "CoSimulation": [{"element": "CoSimulation", "model_identifier": model}],
            "ModelVariables": [{"element": "ModelVariables", "ScalarVariable": [
                tuple_variable(row, value_reference=value_reference, start=start)]}]}
    losses = list(PROJECTION_LOSSES[EDITION6_FMI_TYPES[row["datatype"]][0]])
    parsed = parse_model_description(serialize_model_description(tree))
    report = verify_tuple_projection(row, parsed, variable_name=row["selector"], acknowledged_losses=losses)
    return {**report, "tuple_resolved_through": "oaif6_binding_seam.fmi_row_for",
            "register_mandatory": resolved["mandatory"], "declared_loss": resolved["declared_loss"],
            "admission": resolved["admission"], "tuple_acceptance": resolved["acceptance"]}


__all__ = ["FmiRefusal", "DESCRIPTOR", "CAUSALITY", "VARIABILITY", "EDITION6_FMI_TYPES",
           "parse_model_description", "serialize_model_description", "model_signature",
           "build_fmu_container", "read_fmu_container", "tuple_variable", "tuple_unit_definition",
           "verify_tuple_projection", "sha256_hex", "edition6_projection_for_tuple"]
