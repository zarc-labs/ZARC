# SPDX-License-Identifier: Apache-2.0
"""Consolidated local offline artifact round-trip evidence for a fictional lab.

No platform execution or independent peer validation is performed. Results are
observations of this library, not acceptance decisions.
"""
from __future__ import annotations

import importlib.util
import json

from ..local_exchange.serialization import canonical_bytes, sha256_bytes
from .virtual_engineering_project import ProjectError, _require
from .virtual_engineering_lab import (reference_lab, export_lab_bundle, import_lab_bundle,
                                      export_measurement_table, import_measurement_table)
from .virtual_engineering_analysis import export_flat_measurement, import_flat_measurement, assess_reference_cohort
from .virtual_engineering_mat import export_mat_measurement, import_mat_measurement
from .virtual_engineering_openlabel import import_openlabel_static_boxes, export_openlabel_static_boxes
from .virtual_engineering_planview import import_planview_fragment, export_planview_fragment
from .virtual_engineering_ros_schema import import_msg_schema, export_msg_schema
from .virtual_engineering_image_manifest import import_image_manifest, export_image_manifest
from .virtual_engineering_protobuf import import_protobuf_measurement, export_protobuf_measurement
from .virtual_engineering_openlabel_generic import import_openlabel_static_object_data, export_openlabel_static_object_data
from .virtual_engineering_openscenario_metadata import import_openscenario_catalog_metadata, export_openscenario_catalog_metadata
from .virtual_engineering_static_geometry import import_static_geometry, export_static_geometry
from .virtual_engineering_ros_references import import_msg_reference_schema, export_msg_reference_schema
from .virtual_engineering_arxml_inventory import inventory_arxml_names
from .virtual_engineering_fmi_metadata import import_fmi_scalar_metadata, export_fmi_scalar_metadata
from .virtual_engineering_buildhistory import import_buildhistory, export_buildhistory, compare_buildhistory_with_provenance
from .virtual_engineering_vss_descriptions import (import_vss_descriptions, export_vss_descriptions,
                                                   derive_oaif_semantics, derive_versioned_oaif_semantics)
from .virtual_engineering_ssv_parameters import import_ssv_parameters, export_ssv_parameters
from .virtual_engineering_ssd import import_ssd_description, export_ssd_description
from .virtual_engineering_ssm import import_ssm_mapping, export_ssm_mapping, preview_ssm_mapping
from .oaif_measurement_document import export_measurement_document, import_measurement_document

FORMAT = "zarc.offline-exchange-campaign/1"


def run_reference_exchange_campaign(source_revision, schemas):
    """Return a report and byte artifacts from actual local, benign round trips."""
    bundle = reference_lab(source_revision, schemas)
    documents = [record["document"] for record in bundle["experiments"] if record["outcome"] == "complete"]
    results, artifacts = [], {}

    def observe(identity, subset, operation, *, unavailable=None):
        if unavailable:
            results.append({"id": identity, "subset": subset, "status": "NOT RUN", "detail": unavailable, "artifacts": []})
            return
        try:
            produced = operation()
            _require(type(produced) is dict and produced and all(type(b) is bytes for b in produced.values()), "campaign artifact set")
            _require(not (produced.keys() & artifacts.keys()), "duplicate campaign artifact")
        except Exception as exc:
            # A failed local observation stays visible. It cannot produce a pass
            # or silently remove earlier successful observations from the report.
            results.append({"id": identity, "subset": subset, "status": "FAIL", "detail": f"{type(exc).__name__}: {exc}", "artifacts": []})
            return
        manifest = [{"name": name, "bytes": len(data), "sha256": sha256_bytes(data)} for name, data in produced.items()]
        artifacts.update(produced)
        results.append({"id": identity, "subset": subset, "status": "PASS", "detail": "Local admitted round trip matched", "artifacts": manifest})

    def exact_documents(exporter, importer, extension, metadata_extension=None):
        output = {}
        for i, document in enumerate(documents):
            encoded = exporter(document, schemas)
            if metadata_extension is None:
                _require(importer(encoded, schemas) == document, "measurement round-trip difference")
                output[f"specimen-{i}.{extension}"] = encoded
            else:
                metadata, payload = encoded
                _require(importer(metadata, payload, schemas) == document, "measurement round-trip difference")
                output[f"specimen-{i}.{metadata_extension}"] = metadata
                output[f"specimen-{i}.{extension}"] = payload
        return output

    def bundle_roundtrip():
        encoded = export_lab_bundle(bundle, schemas)
        imported = import_lab_bundle(encoded, schemas)
        _require(imported == bundle, "lab bundle round-trip difference")
        rows = imported["comparisons"][0]["result"]["comparison"]["rows"]
        _require(len(rows) == 3 and all(r["delta"] == {"numerator": "1", "denominator": "10"} for r in rows), "independent expected difference")
        return {"reference-lab.json": encoded}

    def openlabel():
        raw = {"openlabel": {"metadata": {"schema_version": "1.0.0"}, "objects": {
            "1": {"name": "fictional specimen", "type": "Sample", "object_data": {"bbox": [{"name": "outline", "val": [4, 6, 8, 10]}]}}}}}
        normalized = import_openlabel_static_boxes(canonical_bytes(raw))
        encoded = export_openlabel_static_boxes(normalized)
        _require(json.loads(encoded) == raw, "annotation round-trip difference")
        return {"sample.openlabel.json": encoded}

    def planview():
        raw = b'<planView><geometry s="0" x="1.25" y="-0.5" hdg="0" length="2.75"><line/></geometry></planView>'
        parsed = import_planview_fragment(raw, "1.8.1")
        encoded = export_planview_fragment(parsed)
        _require(import_planview_fragment(encoded, "1.8.1") == parsed and parsed["segments"][0]["length"] == "2.75", "plan-view round-trip difference")
        return {"drawing.planview.xml": encoded}

    def schema():
        raw = b"uint64 specimen_id\nstring<=32 label\nint32[3] samples\n"
        parsed = import_msg_schema(raw)
        encoded = export_msg_schema(parsed)
        _require(encoded == raw and import_msg_schema(encoded) == parsed, "schema round-trip difference")
        return {"sample.msg": encoded}

    def image_manifest():
        raw = b"specimen all 1.0\nfixture all 2.0\n"
        parsed = import_image_manifest(raw, "Yocto Project")
        encoded = export_image_manifest(parsed)
        _require(import_image_manifest(encoded, "Yocto Project") == parsed and encoded == b"fixture all 2.0\nspecimen all 1.0\n", "inventory round-trip difference")
        return {"sample.manifest": encoded}

    def openlabel_object_data():
        raw = {"openlabel": {"metadata": {"schema_version": "1.0.0"}, "objects": {
            "1": {"name": "fictional specimen", "type": "Sample", "object_data": {
                "text": [{"name": "label", "val": "example"}], "num": [{"name": "count", "val": 4}], "point2d": [{"name": "origin", "val": [0, 0]}]}}}}}
        encoded = export_openlabel_static_object_data(import_openlabel_static_object_data(canonical_bytes(raw)))
        _require(json.loads(encoded) == raw, "annotation data round-trip difference")
        return {"labels.openlabel.json": encoded}

    def openscenario_metadata():
        raw = b'<OpenSCENARIO><FileHeader revMajor="1" revMinor="2" date="2026-01-01T00:00:00Z" description="Fictional specimen inventory" author="Example"/><Catalog name="Specimens"/></OpenSCENARIO>'
        parsed = import_openscenario_catalog_metadata(raw)
        encoded = export_openscenario_catalog_metadata(parsed)
        _require(import_openscenario_catalog_metadata(encoded) == parsed and parsed["catalogName"] == "Specimens", "metadata round-trip difference")
        with_license = raw.replace(b'/><Catalog', b'><License name="Fictional">First&#13;Second</License></FileHeader><Catalog', 1)
        licence_doc = import_openscenario_catalog_metadata(with_license)
        licence_artifact = export_openscenario_catalog_metadata(licence_doc)
        _require(licence_doc["header"]["license"]["text"] == "First\rSecond" and
                 import_openscenario_catalog_metadata(licence_artifact) == licence_doc, "license text round-trip difference")
        return {"sample.catalog.xosc": encoded, "sample.license.catalog.xosc": licence_artifact}

    observe("lab", "ZARC virtual lab bundle 1", bundle_roundtrip)
    def cohort():
        reference, candidate = bundle["experiments"][:2]
        mapping = bundle["comparisonRequests"][0]["mapping"]
        incomplete = bundle["experiments"][2:]
        report = assess_reference_cohort(bundle["project"], reference, [candidate, *incomplete],
                                         {candidate["id"]: mapping}, {"numerator": "1", "denominator": "10"}, schemas)
        _require(report["counts"] == {"withinTolerance": 1, "outsideTolerance": 0,
                                      "incompleteComparison": 0, "failed": 0, "notRun": 8}
                 and not report["allWithinTolerance"] and not report["allFullyPaired"],
                 "independent cohort expected outcome")
        return {"reference-cohort.json": canonical_bytes(report)}

    observe("reference-cohort", "ZARC multi-experiment reference cohort 1", cohort)
    observe("json", "OAIF 7 measurement JSON", lambda: exact_documents(export_measurement_document, import_measurement_document, "measurement.json"))
    observe("table", "ZARC measurement table 1", lambda: exact_documents(export_measurement_table, import_measurement_table, "table.csv"))
    observe("flat", "ZARC flat table 1", lambda: exact_documents(export_flat_measurement, import_flat_measurement, "flat.csv", "flat-meta.json"))
    missing = [name for name in ("numpy", "scipy") if importlib.util.find_spec(name) is None]
    observe("mat", "MAT Level 5 exact arrays", lambda: exact_documents(export_mat_measurement, import_mat_measurement, "mat", "mat-meta.json"),
            unavailable="Optional dependencies unavailable: " + ", ".join(missing) if missing else None)
    observe("openlabel", "OpenLABEL 1.0.0 static rectangles", openlabel)
    observe("planview", "OpenDRIVE 1.8.1 static plan-view fragment", planview)
    observe("ros-schema", "ROS 2 legacy primitive declaration subset", schema)
    observe("image-manifest", "Yocto 5.1 IMAGE_MANIFEST package inventory", image_manifest)
    try:
        protobuf_available = importlib.util.find_spec("google.protobuf") is not None
    except ModuleNotFoundError:
        protobuf_available = False
    observe("protobuf", "ZARC Protobuf exact measurement file 1", lambda: exact_documents(export_protobuf_measurement, import_protobuf_measurement, "measurement.pb"),
            unavailable=None if protobuf_available else "Optional Protobuf dependency unavailable")
    observe("openlabel-data", "OpenLABEL 1.0.0 static generic object labels", openlabel_object_data)
    observe("openscenario-metadata", "OpenSCENARIO 1.2.0 empty catalogue metadata", openscenario_metadata)

    def geometry_v2():
        raw = b'<planView><geometry s="0" x="0" y="0" hdg="0" length="2"><arc curvature="0.125"/></geometry></planView>'
        parsed = import_static_geometry(raw, "1.8.1")
        encoded = export_static_geometry(parsed)
        _require(parsed["segments"][0]["parameters"] == {"curvature": "0.125"} and
                 import_static_geometry(encoded, "1.8.1") == parsed, "geometry reference difference")
        return {"drawing-curved.planview.xml": encoded}

    def named_message():
        raw = b"example_pkg/Specimen[<=8] samples\nLocalLabel label\n"
        parsed = import_msg_reference_schema(raw)
        encoded = export_msg_reference_schema(parsed)
        _require(encoded == raw and parsed["fields"][0]["kind"] == "named", "named declaration difference")
        return {"reference.msg": encoded}

    def arxml_names():
        raw = b'<AUTOSAR xmlns="http://autosar.org/schema/r4.0"><AR-PACKAGES><AR-PACKAGE><SHORT-NAME>Demo</SHORT-NAME><ELEMENTS><COMPOSITION-SW-COMPONENT-TYPE><SHORT-NAME>View</SHORT-NAME></COMPOSITION-SW-COMPONENT-TYPE></ELEMENTS></AR-PACKAGE></AR-PACKAGES></AUTOSAR>'
        parsed = inventory_arxml_names(raw, "R23-11")
        _require(parsed["packages"] == ["/Demo"] and parsed["elements"][0]["path"] == "/Demo/View", "ARXML inventory difference")
        return {"sample.arxml": raw, "sample.arxml-inventory.json": canonical_bytes(parsed)}

    def fmi_metadata():
        raw = b'<ModelVariables><ScalarVariable name="specimen" valueReference="1"><Real unit="s" start="1.25"/></ScalarVariable></ModelVariables>'
        parsed = import_fmi_scalar_metadata(raw, "2.0")
        encoded = export_fmi_scalar_metadata(parsed)
        _require(parsed["variables"][0]["typeAttributes"] == {"unit": "s", "start": "1.25"} and
                 import_fmi_scalar_metadata(encoded, "2.0") == parsed, "FMI metadata difference")
        return {"sample.fmi-variables.xml": encoded}

    def buildhistory():
        raw = b"DISTRO = specimen\nIMAGESIZE = 25\n"
        parsed = import_buildhistory(raw, "image-info.txt", "Yocto Project")
        encoded = export_buildhistory(parsed)
        _require(raw == encoded and import_buildhistory(encoded, "image-info.txt", "Yocto Project") == parsed,
                 "buildhistory metadata difference")
        agl = import_buildhistory(raw, "image-info.txt", "Automotive Grade Linux")
        comparison = compare_buildhistory_with_provenance(parsed, agl)
        _require(comparison["sourceFamilyChanged"] and comparison["changed"] == [] and
                 comparison["platformQualification"] == "NOT ASSESSED", "buildhistory source-family difference")
        return {"sample.image-info.txt": encoded,
                "sample.buildhistory-comparison.json": canonical_bytes(comparison)}

    observe("geometry-v2", "OpenDRIVE 1.8.1 static curved metadata", geometry_v2)
    observe("ros-named", "ROS 2 named declaration subset", named_message)
    observe("arxml-inventory", "AUTOSAR R23-11 lossy name inventory", arxml_names)
    observe("fmi-metadata", "FMI 2.0 scalar metadata fragment", fmi_metadata)
    observe("buildhistory", "Yocto 5.1 image metadata", buildhistory)

    def vss_semantics():
        raw = {"Specimen": {"type": "branch", "description": "Fictional specimen"},
               "Specimen.Width": {"type": "sensor", "description": "Fictional specimen width",
                                  "datatype": "uint32", "unit": "mm"}}
        doc = import_vss_descriptions(canonical_bytes(raw), "4.2")
        encoded = export_vss_descriptions(doc)
        result = derive_oaif_semantics(doc)
        _require(json.loads(encoded) == raw and result["semanticLibrary"]["units"][1]["scale"] ==
                 {"numerator": "1", "denominator": "1000"}, "VSS semantic reference difference")
        addressed = {}
        for symbol, ratio in (("mm", (1, 1000)), ("cm", (1, 100)), ("km", (1000, 1))):
            raw["Specimen.Width"]["unit"] = symbol
            candidate = import_vss_descriptions(canonical_bytes(raw), "4.2")
            library = derive_versioned_oaif_semantics(candidate)["semanticLibrary"]
            _require(library["units"][1]["scale"] == {"numerator": str(ratio[0]), "denominator": str(ratio[1])},
                     "VSS metric reference difference")
            addressed[symbol] = library
        _require(len({library["library"] for library in addressed.values()}) == 3, "VSS semantic identities not distinct")
        return {"specimen.vss-descriptions.json": encoded, "specimen.oaif-semantic-library.json":
                 canonical_bytes(result["semanticLibrary"]), "specimen.vss-derivation.json": canonical_bytes(result),
                 "specimen.vss-versioned-libraries.json": canonical_bytes(addressed)}

    def ssv_parameters():
        raw = b'<ParameterSet xmlns="http://ssp-standard.org/SSP1/SystemStructureParameterValues" name="Fictional" version="2.0"><Parameters><Parameter name="count"><UInt64 value="18446744073709551615"/></Parameter><Parameter name="ratio"><Real value="1.25"/></Parameter></Parameters></ParameterSet>'
        doc = import_ssv_parameters(raw)
        encoded = export_ssv_parameters(doc)
        _require(import_ssv_parameters(encoded) == doc and doc["parameters"][0]["value"] == "18446744073709551615",
                 "SSV reference difference")
        return {"specimen.ssv": encoded}

    observe("vss-semantics", "VSS 4.2 flat descriptions and admitted OAIF semantic derivation", vss_semantics)
    observe("ssv-parameters", "SSP 2.0 unitless scalar SSV parameters", ssv_parameters)

    def ssd_description():
        raw = b'''<SystemStructureDescription xmlns="http://ssp-standard.org/SSP1/SystemStructureDescription"
          xmlns:ssc="http://ssp-standard.org/SSP1/SystemStructureCommon" version="2.0" name="Fictional catalogue">
          <System name="Root"><Connectors><Connector name="label" kind="output"><ssc:String/></Connector></Connectors>
          <Elements><System name="Group"><Connectors><Connector name="label" kind="output"><ssc:String/></Connector></Connectors>
          <Elements><Component name="Label"><Connectors><Connector name="text" kind="output"><ssc:String/></Connector></Connectors></Component></Elements>
          <Connections><Connection startElement="Label" startConnector="text" endConnector="label"/></Connections></System></Elements>
          <Connections><Connection startElement="Group" startConnector="label" endConnector="label"/></Connections>
          </System></SystemStructureDescription>'''
        doc = import_ssd_description(raw)
        encoded = export_ssd_description(doc)
        _require(import_ssd_description(encoded) == doc and doc["system"]["elements"][0]["elements"][0]["name"] == "Label"
                 and doc["system"]["connections"] == [{"startElement": "Group", "startConnector": "label", "endElement": None, "endConnector": "label"}]
                 and doc["execution"] == "NOT RUN", "SSD structure reference difference")
        return {"specimen.ssd": encoded, "specimen.ssd-description.json": canonical_bytes(doc)}

    observe("ssd-description", "SSP 2.0 descriptive nested scalar system structure", ssd_description)

    def ssm_mapping():
        raw = b'''<ParameterMapping xmlns="http://ssp-standard.org/SSP1/SystemStructureParameterMapping"
          xmlns:ssc="http://ssp-standard.org/SSP1/SystemStructureCommon" version="2.0">
          <MappingEntry source="ratio" target="drawing.ratio" suppressUnitConversion="true"><ssc:LinearTransformation factor="2" offset="0.25"/></MappingEntry>
          <MappingEntry source="count" target="drawing.count" suppressUnitConversion="true"/>
          </ParameterMapping>'''
        source = b'<ParameterSet xmlns="http://ssp-standard.org/SSP1/SystemStructureParameterValues" version="2.0" name="Fictional"><Parameters><Parameter name="count"><UInt64 value="18446744073709551615"/></Parameter><Parameter name="ratio"><Real value="1.25"/></Parameter></Parameters></ParameterSet>'
        mapping = import_ssm_mapping(raw)
        encoded = export_ssm_mapping(mapping)
        report = preview_ssm_mapping(import_ssv_parameters(source), mapping)
        _require(import_ssm_mapping(encoded) == mapping and report["rows"][0]["exactRational"] == {"numerator": "11", "denominator": "4"}
                 and report["rows"][1]["previewValue"] == "18446744073709551615" and report["binding"] == "NOT RUN", "SSM reference mapping difference")
        return {"specimen.ssm": encoded, "specimen.ssm-preview.json": canonical_bytes(report)}

    observe("ssm-mapping", "SSP 2.0 descriptive parameter mapping and exact offline preview", ssm_mapping)

    counts = {status: sum(row["status"] == status for row in results) for status in ("PASS", "FAIL", "NOT RUN")}
    report = {"format": FORMAT, "sourceRevision": source_revision, "oaifEdition": "7.0.0", "results": results,
              "counts": counts, "externalQualification": "NOT RUN", "physicalQualification": "NOT RUN",
              "consolidatedHostedVerification": "NOT ASSESSED"}
    return report, artifacts
