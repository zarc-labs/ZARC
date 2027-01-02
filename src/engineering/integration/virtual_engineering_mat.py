# SPDX-License-Identifier: Apache-2.0
"""Offline MATLAB Level 5 measurement-array interchange for the admitted subset.

Uses optional NumPy/SciPy. No MATLAB installation, Simulink model execution or
platform configuration is implied. Text/semantic metadata is a companion JSON
document. Numeric values remain exact signed/unsigned integer rational parts.
"""
from __future__ import annotations

from io import BytesIO

from ..local_exchange.serialization import canonical_bytes
from .virtual_engineering_project import MAX_BYTES, ProjectError, _decode, _fields, _require
from .oaif_measurement_document import export_measurement_document, import_measurement_document

FORMAT = "zarc.mat-measurement/1"
PARTS = (("value", "value_n", "value_d", "int64"),
         ("absoluteUncertainty", "uncertainty_n", "uncertainty_d", "uint64"),
         ("canonicalValue", "canonical_n", "canonical_d", "int64"),
         ("canonicalUncertainty", "canonical_unc_n", "canonical_unc_d", "uint64"))


def _libraries():
    try:
        import numpy as np
        import scipy.io as sio
    except ImportError as exc:
        raise ProjectError("MAT interchange requires optional NumPy and SciPy") from exc
    return np, sio


def export_mat_measurement(document, schemas):
    """Return companion UTF-8 metadata JSON and an ordinary MATLAB v5 MAT file."""
    np, sio = _libraries()
    admitted = import_measurement_document(export_measurement_document(document, schemas), schemas)
    rows = admitted.pop("measurements")
    metadata_rows = []
    available = [row["quality"] != "unavailable" for row in rows]
    arrays = {"layout_version": np.array([[1]], dtype="uint8"),
              "present": np.asarray(available, dtype="uint8").reshape(-1, 1)}
    for key, n, d, dtype in PARTS:
        arrays[n] = np.asarray([int(row[key]["numerator"]) if present else 0
                                for row, present in zip(rows, available)], dtype=dtype).reshape(-1, 1)
        arrays[d] = np.asarray([int(row[key]["denominator"]) if present else 0
                                for row, present in zip(rows, available)], dtype="uint64").reshape(-1, 1)
    for row in rows:
        metadata_rows.append({k: v for k, v in row.items() if k not in {part[0] for part in PARTS}})
    meta = canonical_bytes({"format": FORMAT, "document": admitted, "rows": metadata_rows})
    stream = BytesIO()
    sio.savemat(stream, arrays, format="5", do_compression=False, oned_as="column")
    binary = stream.getvalue()
    _require(len(meta) <= MAX_BYTES and len(binary) <= MAX_BYTES, "MAT artifact size")
    return meta, binary


def import_mat_measurement(metadata, binary, schemas):
    """Import only the documented exact integer column-vector layout."""
    np, sio = _libraries()
    meta = _decode(metadata)
    _fields(meta, "format document rows", "MAT metadata")
    _require(meta["format"] == FORMAT, "MAT interchange version")
    doc = meta["document"]
    _fields(doc, "format semanticLibrary timing", "MAT document header")
    rows = meta["rows"]
    _require(type(rows) is list and len(rows) <= 4096, "MAT row count")
    _require(type(binary) is bytes and 128 <= len(binary) <= MAX_BYTES, "MAT artifact bytes")
    try:
        arrays = sio.loadmat(BytesIO(binary), squeeze_me=False, mat_dtype=True)
    except (ValueError, TypeError, OSError, IndexError) as exc:
        raise ProjectError("invalid or unsupported MAT artifact") from exc
    required = {"layout_version", "present", *(name for _, n, d, _ in PARTS for name in (n, d))}
    _require(set(arrays) - {"__header__", "__version__", "__globals__"} == required, "MAT variable set")
    _require(arrays.get("__version__") == "1.0", "MAT version must be Level 5")

    def array(name, dtype, length):
        data = arrays[name]
        _require(isinstance(data, np.ndarray) and data.shape == (length, 1)
                 and data.dtype.kind == np.dtype(dtype).kind and data.dtype.itemsize == np.dtype(dtype).itemsize,
                 "MAT column shape or type: " + name)
        return data[:, 0]

    _require(int(array("layout_version", "uint8", 1)[0]) == 1, "MAT layout version")
    present = array("present", "uint8", len(rows))
    columns = [(key, array(n, dtype, len(rows)), array(d, "uint64", len(rows))) for key, n, d, dtype in PARTS]
    numeric = {part[0] for part in PARTS}
    result = []
    for i, row in enumerate(rows):
        _require(type(row) is dict and not (set(row) & numeric), "MAT row metadata fields")
        item = dict(row)
        flag = int(present[i])
        _require(flag in (0, 1) and bool(flag) == (item.get("quality") != "unavailable"), "MAT availability disagreement")
        for key, n, d in columns:
            numerator, denominator = int(n[i]), int(d[i])
            if flag:
                _require(denominator != 0, "MAT missing rational denominator")
                item[key] = {"numerator": str(numerator), "denominator": str(denominator)}
            else:
                _require(numerator == denominator == 0, "MAT unavailable sample contains numeric data")
        result.append(item)
    doc["measurements"] = result
    return import_measurement_document(canonical_bytes(doc), schemas)
