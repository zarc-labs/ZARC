"""Binary twin asset export and optional upstream OpenUSD parse."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import base64
from copy import deepcopy
import hashlib
import json
import struct

from ._utilities import DATA_URI_PREFIX as PREFIX
from .interchange import inspect_gltf, MAX_BYTES
from .twin_workbench import functional_scene


def to_glb(scene):
    """Pack a generated single-buffer, self-contained glTF scene into GLB 2.0."""
    if type(scene) is not dict:
        raise ValueError("scene object required")
    document = deepcopy(scene)
    buffers = document.get("buffers")
    if type(buffers) is not list or len(buffers) != 1 or type(buffers[0]) is not dict:
        raise ValueError("single embedded buffer required")
    uri = buffers[0].get("uri")
    if type(uri) is not str or not uri.startswith(PREFIX) or len(uri) > MAX_BYTES * 2:
        raise ValueError("bounded self-contained buffer required")
    if document.get("images") or document.get("extensionsRequired"):
        raise ValueError("image and extension profiles not admitted")
    try:
        binary = base64.b64decode(uri[len(PREFIX):], validate=True)
    except ValueError as exc:
        raise ValueError("invalid embedded buffer encoding") from exc
    if type(buffers[0].get("byteLength")) is not int or len(binary) != buffers[0]["byteLength"]:
        raise ValueError("embedded buffer length mismatch")
    for view in document.get("bufferViews", []):
        offset, length = view.get("byteOffset", 0), view.get("byteLength")
        if (type(view.get("buffer")) is not int or view["buffer"] != 0
                or type(offset) is not int or type(length) is not int
                or offset < 0 or length < 1 or offset + length > len(binary)):
            raise ValueError("buffer view outside embedded payload")
    del buffers[0]["uri"]
    encoded = json.dumps(document, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    encoded += b" " * (-len(encoded) % 4)
    binary += b"\x00" * (-len(binary) % 4)
    size = 12 + 8 + len(encoded) + 8 + len(binary)
    if size > MAX_BYTES:
        raise ValueError("binary scene outside size bound")
    blob = (struct.pack("<4sII", b"glTF", 2, size) +
            struct.pack("<I4s", len(encoded), b"JSON") + encoded +
            struct.pack("<I4s", len(binary), b"BIN\x00") + binary)
    inspect_gltf(blob)
    return blob


def build_binary_twin(scenario, checks):
    scene, campaign = functional_scene(scenario, checks)
    binary = to_glb(scene)
    return binary, campaign, {"schema": "zarc.binary-twin-export/1",
                             "glb_sha256": hashlib.sha256(binary).hexdigest(),
                             "campaign_sha256": campaign["record_sha256"],
                             "acceptance": "NOT RUN"}


def validate_usda(asset, expected_digest):
    """Optional independent parse of an internally generated, reference-free USDA."""
    if type(asset) is not str or len(asset.encode("utf-8")) > 1024*1024:
        raise ValueError("bounded USDA text required")
    if hashlib.sha256(asset.encode("utf-8")).hexdigest() != expected_digest:
        raise ValueError("USDA digest mismatch")
    # Only the reference-free generated profile is admitted; no asset resolving.
    if not asset.startswith("#usda 1.0\n") or "@" in asset:
        raise ValueError("unsupported USDA profile")
    try:
        from pxr import Sdf, Usd
    except ImportError as exc:
        raise RuntimeError("OpenUSD Python bindings unavailable") from exc
    layer = Sdf.Layer.CreateAnonymous("fixture.usda")
    if not layer.ImportFromString(asset):
        raise ValueError("OpenUSD could not parse generated asset")
    stage = Usd.Stage.Open(layer, load=Usd.Stage.LoadNone)
    prim = stage.GetDefaultPrim()
    if not prim or prim.GetPath().pathString != "/Vehicle":
        raise ValueError("unexpected default prim")
    attribute = prim.GetAttribute("xformOp:translate")
    if not attribute:
        raise ValueError("missing translation")
    times = attribute.GetTimeSamples()
    if not times:
        raise ValueError("missing time samples")
    return {"schema": "zarc.openusd-parse/1", "asset_sha256": expected_digest,
            "samples": len(times), "first_time_code": times[0], "last_time_code": times[-1],
            "scope": "UPSTREAM_PARSER_ONLY", "acceptance": "NOT RUN"}
