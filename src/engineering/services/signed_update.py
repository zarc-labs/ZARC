"""Admit signed candidate update metadata without granting actual flash authority."""
# SPDX-License-Identifier: Apache-2.0
import json
from engineering.local_exchange.serialization import sha256_bytes
from .composition import validate_exact_fields,is_bounded_integer,is_valid_identifier
from .deployment import stage,valid_digest
from .trust import verify_detached

def _strict_json(raw):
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
        return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid_constant)
    except (UnicodeError, RecursionError) as exc:
        raise ValueError("invalid JSON") from exc

def admit(state,metadata_bytes,signature,public_key_bytes,trusted_key_digest,artifact_bytes,
          *,expected_target,expected_configuration,compatible,maintenance_authorized):
    if len(artifact_bytes)>32*1024*1024 or not artifact_bytes:
        raise ValueError("invalid update artifact")
    trust=verify_detached(metadata_bytes,signature,public_key_bytes,trusted_key_digest)
    m=_strict_json(metadata_bytes)
    validate_exact_fields(m,("schema","target","configuration_sha256","artifact_sha256","counter"))
    if (m["schema"]!="zarc.signed-update/1" or not is_valid_identifier(m["target"]) or m["target"]!=expected_target or
        not valid_digest(m["configuration_sha256"]) or m["configuration_sha256"]!=expected_configuration or
        not is_bounded_integer(m["counter"]) or m["artifact_sha256"]!=sha256_bytes(artifact_bytes)):
        raise ValueError("update metadata identity or scope mismatch")
    next_state=stage(state,m["artifact_sha256"],m["counter"],signature_verified=True,
                     compatible=compatible,maintenance_authorized=maintenance_authorized)
    return next_state,{**trust,"target":expected_target,"configuration_sha256":expected_configuration,
                       "artifact_sha256":m["artifact_sha256"],"physical_activation_authority":False}
