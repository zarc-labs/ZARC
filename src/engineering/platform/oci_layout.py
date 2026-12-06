"""Read-only inspection of a bounded OCI image-layout subset; never execute images."""
import hashlib
import json
from pathlib import Path
import re

MAX_BYTES = 16 * 1024 * 1024
MAX_ITEMS = 128
MANIFEST = "application/vnd.oci.image.manifest.v1+json"
CONFIG = "application/vnd.oci.image.config.v1+json"
LAYERS = {"application/vnd.oci.image.layer.v1.tar",
          "application/vnd.oci.image.layer.v1.tar+gzip",
          "application/vnd.oci.image.layer.v1.tar+zstd"}


def read_local(root, relative):
    root = Path(root).resolve(strict=True)
    path = root
    for part in Path(relative).parts:
        if part in ("..", ".", "/"):
            raise ValueError("invalid local path")
        path = path / part
        if path.is_symlink():
            raise ValueError("symbolic links not supported")
    if not path.is_file():
        raise ValueError("required local file missing")
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("file exceeds inspection limit")
    return raw


def json_object(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    def invalid_constant(value):
        raise ValueError("nonfinite JSON value")

    try:
        result = json.loads(raw, object_pairs_hook=unique, parse_constant=invalid_constant)
    except (UnicodeError, RecursionError) as error:
        raise ValueError("invalid JSON") from error
    if not isinstance(result, dict):
        raise ValueError("expected JSON object")
    return result


def inspect_layout(root):
    header = json_object(read_local(root, "oci-layout"))
    if header.get("imageLayoutVersion") != "1.0.0":
        raise ValueError("unsupported layout version")
    index_raw = read_local(root, "index.json")
    index = json_object(index_raw)
    descriptors = index.get("manifests")
    if type(index.get("schemaVersion")) is not int or index["schemaVersion"] != 2:
        raise ValueError("unsupported index schema")
    if not isinstance(descriptors, list) or not 1 <= len(descriptors) <= MAX_ITEMS:
        raise ValueError("unsupported index size")
    checked = {}
    total_bytes = 0

    def blob(descriptor, allowed):
        nonlocal total_bytes
        if (not isinstance(descriptor, dict) or not isinstance(descriptor.get("mediaType"), str)
                or descriptor["mediaType"] not in allowed):
            raise ValueError("unsupported descriptor media type")
        digest, size = descriptor.get("digest"), descriptor.get("size")
        if not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            raise ValueError("unsupported digest")
        if type(size) is not int or not 0 <= size <= MAX_BYTES:
            raise ValueError("invalid descriptor size")
        if digest not in checked:
            if len(checked) >= MAX_ITEMS or total_bytes + size > MAX_BYTES:
                raise ValueError("layout exceeds inspection budget")
            raw = read_local(root, "blobs/sha256/" + digest[7:])
            if len(raw) != size or hashlib.sha256(raw).hexdigest() != digest[7:]:
                raise ValueError("descriptor content mismatch")
            checked[digest] = raw
            total_bytes += size
        if len(checked[digest]) != size:
            raise ValueError("inconsistent descriptor size")
        return checked[digest]

    images = []
    for descriptor in descriptors:
        manifest = json_object(blob(descriptor, {MANIFEST}))
        if type(manifest.get("schemaVersion")) is not int or manifest["schemaVersion"] != 2:
            raise ValueError("unsupported manifest schema")
        config = json_object(blob(manifest.get("config"), {CONFIG}))
        architecture, os_name = config.get("architecture"), config.get("os")
        if not all(isinstance(value, str) and 0 < len(value) <= 64 for value in (architecture, os_name)):
            raise ValueError("invalid image platform")
        platform = descriptor.get("platform", {"architecture": architecture, "os": os_name})
        if not isinstance(platform, dict) or (platform.get("architecture"), platform.get("os")) != (architecture, os_name):
            raise ValueError("platform mismatch")
        layers = manifest.get("layers")
        if not isinstance(layers, list) or len(layers) > MAX_ITEMS:
            raise ValueError("unsupported layer count")
        for layer in layers:
            blob(layer, LAYERS)
        images.append({"manifest_digest": descriptor["digest"], "architecture": architecture,
                       "os": os_name, "layer_count": len(layers)})
    return {"format": "OCI image layout 1.0.0", "index_sha256": hashlib.sha256(index_raw).hexdigest(),
            "images": images, "verified_blob_count": len(checked), "content_integrity": "PASS",
            "runtime": "NOT RUN", "authenticity": "NOT RUN", "acceptance": "NOT RUN"}
