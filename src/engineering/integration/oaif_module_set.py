# SPDX-License-Identifier: Apache-2.0
"""Admission of an OAIF module set using only its explicitly selected contexts."""
from .oaif_native import ContractValueError, canonical_artifact_bytes
from .oaif_semantics import admit_semantic_library
from .oaif_composition import admit_composition
from .oaif_timing import admit_timing_document
from .oaif_interactions import admit_interactions
from .oaif_representations import admit_representations
from .oaif_value_document import admit_value_document
from .oaif_measurement_document import admit_measurement_document
from .oaif_domain_catalog import admit_domain_catalog


def matches_schema(document, name, schemas):
    from jsonschema import Draft202012Validator
    from referencing import Registry, Resource
    registry = Registry().with_resources(
        (schema["$id"], Resource.from_contents(schema)) for schema in schemas.values()
    )
    return Draft202012Validator(schemas[name], registry=registry).is_valid(document)


def admit_module_set(document, schemas):
    """Admit an entire declared profile assembly, never a partial set."""
    if not matches_schema(document, "module-set", schemas):
        return "SCHEMA"
    library = document["semanticLibrary"]
    timing = document.get("timing")
    outcome = admit_semantic_library(library, schemas["semantic-library"])
    if outcome != "ADMIT":
        return outcome
    for member, admit in (
        ("composition", lambda d: admit_composition(d, library, schemas)),
        ("timing", lambda d: admit_timing_document(d, schemas["timing"])),
        ("interaction", lambda d: admit_interactions(d, library, schemas, timing)),
        ("representations", lambda d: admit_representations(d, library, schemas)),
    ):
        if member in document:
            outcome = admit(document[member])
            if outcome != "ADMIT":
                return outcome
    context = {"semanticLibrary": library}
    if timing is not None:
        context["timing"] = timing
    if "values" in document:
        outcome = admit_value_document({
            "format": schemas["value-document"]["properties"]["format"]["const"], **context, "entries": document["values"],
        }, schemas)
        if outcome != "ADMIT":
            return outcome
    if "measurements" in document:
        outcome = admit_measurement_document({
            "format": schemas["measurement-document"]["properties"]["format"]["const"], **context,
            "measurements": document["measurements"],
        }, schemas)
        if outcome != "ADMIT":
            return outcome
    if "domainCatalog" in document:
        catalog = document["domainCatalog"]
        outcome = admit_domain_catalog(catalog, schemas)
        if outcome != "ADMIT":
            return outcome
        matches = [item["document"] for item in catalog["libraries"]
                   if (item["document"]["library"], item["document"]["version"])
                   == (library["library"], library["version"])]
        try:
            if len(matches) != 1 or canonical_artifact_bytes(matches[0]) != canonical_artifact_bytes(library):
                return "MODULE_CATALOG_LIBRARY"
        except ContractValueError:
            return "MODULE_CATALOG_LIBRARY"
    return "ADMIT"
