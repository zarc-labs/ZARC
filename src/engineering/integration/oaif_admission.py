# SPDX-License-Identifier: Apache-2.0
"""Native byte-to-admission boundary with a digest-verified local schema distribution."""
from hashlib import sha256
from pathlib import Path
from .oaif_schema_bundle import SCHEMA_BYTES
from .oaif_native import OAIF_RELEASE, ContractValueError, decode_document
from .oaif_semantics import admit_semantic_library
from .oaif_timing import admit_timing_document
from .oaif_value_document import admit_value_document
from .oaif_measurement_document import admit_measurement_document
from .oaif_composition import admit_composition
from .oaif_representations import admit_representations
from .oaif_interactions import admit_interactions
from .oaif_domain_catalog import admit_domain_catalog
from .oaif_module_set import admit_module_set
from .oaif_engineering_package import admit_engineering_package

# SHA-256 of exact schema blobs from OAIF_RELEASE.commit; no alternative release or network.
SCHEMA_DIGESTS = {
    "semantic-library": "47315c4fdf6b216a9538387b1f13c8c4a1a108fff4016a121d90f83016fb61cf",
    "timing": "13d6901fc6481dc136df235bf3c891ada88806f57a46c37b04a117cc96d56b71",
    "composition": "2daeb941293387b88c3e7ed9b63449ce3ee177ee77e919ffcb09c8fc03118770",
    "interaction": "7ffb03d0a484e7f12bd22e7c8972df87b3466122f631ce54ea638f234e89a73d",
    "representations": "11cc34810ccfad77b8a4efeb3eac0e7732a2679a4181c3cf4f0ec52bbd188647",
    "value-document": "fd97a5ffdf1adc243b89309e6d54ac32778002f45d56f89a83725bb88fa899ad",
    "measurement-document": "f0d5c4026ccffbd09cc08660f310ceaa2a311e7bbe75f2da48a8597af45d7212",
    "domain-catalog": "16e9147d30b4de8f56a2fe129f76f09cf9bac99eefc60d3d8123726949aad725",
    "module-set": "07a8e369a94123c3ad93488154b19d543c14583f5d16373d9c839373ad1aad11",
    "engineering-package": "889a8145354e0bf27c77a1cb94bc2141c678e7b3b8fa3b503fe06c9e750a963a",
}


def load_pinned_schemas(contract_directory=None):
    schemas = {}
    for name, digest in SCHEMA_DIGESTS.items():
        raw = (SCHEMA_BYTES[name] if contract_directory is None else
               (Path(contract_directory) / f"{name}.schema.json").read_bytes())
        if sha256(raw).hexdigest() != digest:
            raise ContractValueError("SCHEMA_AUTHORITY", f"Frozen schema bytes differ: {name}")
        schemas[name] = decode_document(raw)
    return schemas


def admit_bytes(raw, contract_directory=None, *, library_bytes=None, timing_bytes=None):
    """Refuse malformed bytes, unsupported formats, and missing explicit contexts.

    Context/authority errors are host boundary codes, not portable contract refusal codes.
    """
    schemas = load_pinned_schemas(contract_directory)
    try:
        document = decode_document(raw)
        kind = next((name for name, schema in schemas.items()
                     if schema["properties"]["format"]["const"] == document.get("format")), None)
        if kind is None:
            return "SCHEMA"
        if kind in ("composition", "interaction", "representations"):
            if library_bytes is None:
                return "CONTEXT_REQUIRED"
            library = decode_document(library_bytes)
            status = admit_semantic_library(library, schemas["semantic-library"])
            if status != "ADMIT":
                return status
            timing = None
            if timing_bytes is not None:
                if kind != "interaction":
                    return "CONTEXT_UNEXPECTED"
                timing = decode_document(timing_bytes)
                status = admit_timing_document(timing, schemas["timing"])
                if status != "ADMIT":
                    return status
            if kind == "composition":
                return admit_composition(document, library, schemas)
            if kind == "interaction":
                return admit_interactions(document, library, schemas, timing)
            return admit_representations(document, library, schemas)
        if library_bytes is not None or timing_bytes is not None:
            return "CONTEXT_UNEXPECTED"
        if kind == "semantic-library":
            return admit_semantic_library(document, schemas[kind])
        if kind == "timing":
            return admit_timing_document(document, schemas[kind])
        admit = {
            "value-document": admit_value_document,
            "measurement-document": admit_measurement_document,
            "domain-catalog": admit_domain_catalog,
            "module-set": admit_module_set,
            "engineering-package": admit_engineering_package,
        }
        return admit[kind](document, schemas)
    except ContractValueError as exc:
        return exc.code
