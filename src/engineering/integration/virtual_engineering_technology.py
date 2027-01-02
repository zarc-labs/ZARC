# SPDX-License-Identifier: Apache-2.0
"""Versioned inventory of the requested offline engineering technology scope.

This is a repository-review catalogue, not a platform availability probe or
an external acceptance register. Unknown versions and absent evidence stay
explicit. The review baseline identifies the inspected candidate before the
plan-view increment; new local test locations are recorded separately.
"""
from __future__ import annotations

from ..local_exchange.serialization import canonical_bytes

CATALOGUE = "zarc.virtual-engineering-technology-coverage/1"
REVIEWED_BASE = "f04a130d0e7d1603c1622de7efdf4079deb76904"

# id, technology, priority, evidence level, version, bounded scope, next evidence
_PLATFORMS = (
    ("aaos", "Android Automotive OS", "P0", "declared", None, "Architecture and illustrative provider entry", "Independent emulator application observation"),
    ("linux", "Embedded Linux", "P0", "source-present", None, "Virtual platform reference source", "Independent application result evidence"),
    ("zephyr", "Zephyr RTOS", "P0", "source-present", None, "Native simulation reference components", "Independent simulation result evidence"),
    ("qemu", "QEMU", "P0", "source-present", None, "Virtual provider source", "Independent virtual guest observation"),
    ("renode", "Renode", "P1", "source-present", None, "Virtual provider reference source", "Independent virtual platform observation"),
    ("agl", "Automotive Grade Linux", "P1", "local-subset", "Yocto 5.1-compatible artifact", "Caller-declared AGL package inventory and image/SDK buildhistory metadata", "Independent AGL exported artifact and peer evidence"),
    ("yocto", "Yocto Project", "P1", "local-subset", "5.1 IMAGE_MANIFEST and buildhistory", "Offline package inventory, image/SDK metadata and installed package names", "Independent exported artifact and peer evidence"),
    ("ubuntu-debian", "Ubuntu / Debian", "P1", "not-established", None, "No current host matrix qualification", "Independent host test results"),
    ("windows", "Windows", "P1", "local-subset", None, "Focused engineering Python tests and fictional media-library reference on Windows 11 / CPython 3.14", "Full host matrix verification"),
    ("freertos", "FreeRTOS", "P2", "source-present", None, "MPS2 reference profile source", "Independent reference specimen result"),
    ("threadx", "Eclipse ThreadX", "P2", "not-established", None, "Dedicated specimen not established", "Authorized offline reference specimen"),
    ("qnx", "QNX", "P2", "external", None, "Vendor qualification outstanding", "Authorized vendor evidence"),
    ("autosar-classic", "AUTOSAR Classic", "P1", "source-present", None, "Selected descriptive ARXML architecture components", "Pinned edition and independent peer evidence"),
    ("autosar-adaptive", "AUTOSAR Adaptive", "P1", "not-established", None, "Full descriptive application subset not established", "Versioned descriptive artifact specimen"),
    ("xen", "Xen and other hypervisors", "P2", "declared", None, "Architectural representation only", "Independent virtual platform evidence"),
    ("commercial-hypervisors", "Commercial hypervisors", "External", "external", None, "Vendor-specific qualification outstanding", "Authorized vendor evidence"),
)

_ARTIFACTS = (
    ("arxml", "AUTOSAR ARXML", "P1", "local-subset", "R23-11", "Lossy package and named element inventory", "Pinned edition and independent peer"),
    ("vss", "COVESA VSS", "P1", "local-subset", "4.2", "Flat descriptive entries and OAIF 7 admitted semantic derivation for m/mm/cm/km and unitless scalar types", "Broader OAIF 7 subset, pinned VSS catalogue and independent peer"),
    ("eclipse-sdv", "Eclipse SDV", "P1", "not-established", None, "Dedicated compatibility not established", "Versioned component metadata specimen"),
    ("kuksa", "Eclipse Kuksa", "P1", "not-established", None, "Offline artifact compatibility not established", "Offline data specimen"),
    ("ankaios", "Eclipse Ankaios", "P1", "not-established", None, "Descriptive artifact subset not established", "Authorized application description specimen"),
    ("soafee", "SOAFEE", "P1", "not-established", None, "Dedicated artifact compatibility not established", "Versioned architecture specimen"),
    ("opendrive", "ASAM OpenDRIVE", "P1", "local-subset", "1.8.1", "Static line, arc and spiral plan-view XML fragments", "Broader document and independent peer qualification"),
    ("openscenario", "ASAM OpenSCENARIO", "P1", "local-subset", "1.2.0", "Empty catalogue and descriptive file header metadata", "Broader metadata and independent peer verification"),
    ("mdf", "ASAM MDF", "P1", "source-present", "4.10", "Selected measurement export and reader verification source", "Current candidate and independent peer verification"),
    ("fmi", "FMI / FMU", "P1", "local-subset", "2.0", "Scalar-variable metadata fragment and selected result components", "Pinned edition and independent peer"),
    ("ssp", "SSP", "P1", "local-subset", "2.0", "Unitless scalar SSV, descriptive nested SSD and SSM name/linear mapping descriptions with exact offline preview", "Broader structure, units, arrays, remaining transformation kinds, parameter binding and independent peer"),
    ("modelica", "Modelica", "P1", "source-present", None, "Analytic reference fixture source", "Independent result evidence"),
    ("openmodelica", "OpenModelica", "P1", "source-present", None, "Reference model artifact source", "Independent result evidence"),
    ("mat", "MATLAB MAT", "P1", "local-subset", "Level 5", "Exact rational integer arrays and OAIF companion metadata", "Dependency lock and independent MATLAB reader"),
    ("simulink", "Simulink", "P1", "not-established", None, "Model export compatibility not established", "Authorized exported benign data specimen"),
    ("ros2", "ROS 2", "P2", "local-subset", "legacy .msg design 2021-02", "Offline primitive and named field declarations; descriptive comparison for primitives", "Broader schema and independent peer verification"),
    ("protobuf", "Protobuf", "P1", "local-subset", "ZARC file 1 (Proto2)", "Exact offline OAIF 7 measurement document artifact", "Independent artifact peer and dependency qualification"),
    ("json", "JSON", "P0", "local-subset", "OAIF 7.0.0", "Admitted measurement and ZARC project/history interchange", "Consolidated release verification"),
    ("csv", "CSV", "P0", "local-subset", "ZARC table versions 1", "Lossless and flat measurement dialects", "Independent engineering tool import"),
    ("xml", "XML", "P1", "local-subset", "OpenDRIVE 1.8.1 fragment", "Static plan-view subset; other selected XML sources exist", "Additional format-specific qualification"),
    ("arrow", "Apache Arrow", "P1", "not-established", None, "PyArrow unavailable on tested host", "Dependency and exact exchange evidence"),
    ("parquet", "Apache Parquet", "P1", "not-established", None, "PyArrow unavailable on tested host", "Dependency and exact exchange evidence"),
    ("openlabel", "OpenLABEL", "P1", "local-subset", "1.0.0", "Static named integer rectangles, 2D/3D points and generic object annotations", "Broader annotation and independent peer qualification"),
)


def platform_technology_labels():
    """Return catalogue platform labels for authored provider descriptions."""
    return tuple(row[1] for row in _PLATFORMS)


def technology_coverage():
    entries = []
    for group, rows in (("platform", _PLATFORMS), ("artifact", _ARTIFACTS)):
        for identity, name, priority, level, version, scope, next_evidence in rows:
            entries.append({"id": identity, "group": group, "technology": name, "priority": priority,
                            "evidenceLevel": level, "version": version, "scope": scope,
                            "nextEvidence": next_evidence, "independentQualification": "NOT RUN"})
    return {"format": CATALOGUE, "reviewedBase": REVIEWED_BASE, "entries": entries,
            "consolidatedVerification": "NOT ESTABLISHED", "productionQualification": "NOT RUN"}


def export_technology_coverage():
    return canonical_bytes(technology_coverage())
