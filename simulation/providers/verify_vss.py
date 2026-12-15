"""Validate the one candidate standard projection against the official VSS export."""
# SPDX-License-Identifier: Apache-2.0
import json
import sys
from pathlib import Path

from engineering.simulation.vss import (
    SIGNAL,
    VSS_5_MAPPING,
    project_signal,
    verify_catalog_mapping,
)

catalog = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
node = catalog
for part in SIGNAL.split("."):
    node = node[part] if part in node else node["children"][part]
if node["type"] != "actuator" or node["datatype"] != "boolean":
    raise ValueError("standard signal type or datatype changed")
verify_catalog_mapping(VSS_5_MAPPING, catalog)
for value in (False, True):
    p = project_signal({"role": "body", "button": value, "device_uptime_ms": 1},
                       (VSS_5_MAPPING,), VSS_5_MAPPING.stable_id,
                       catalog_version=VSS_5_MAPPING.catalog_version,
                       mapping_version=VSS_5_MAPPING.mapping_version)
    if p["value"] is not value or p["reverse_authority"] or p["identifier"] != SIGNAL:
        raise ValueError("invalid projection")
print("Standard catalog path and datatype match; projection is simulated command only.")
