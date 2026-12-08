"""Offline XML Schema validation against explicitly pinned local schema bytes."""
import hashlib
import re

MAX_BYTES = 16 * 1024 * 1024
NS = "http://autosar.org/schema/r4.0"
XSD = "{http://www.w3.org/2001/XMLSchema}"


def _parse(raw, maximum):
    from lxml import etree
    if not isinstance(raw, bytes) or not 1 <= len(raw) <= maximum:
        raise ValueError("invalid XML size")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeError as error:
        raise ValueError("expected UTF-8 XML") from error
    if re.search(r"<!\s*(DOCTYPE|ENTITY)", text, re.IGNORECASE):
        raise ValueError("DTD and entity declarations refused")
    parser = etree.XMLParser(resolve_entities=False, load_dtd=False, no_network=True, huge_tree=False)
    try:
        root = etree.fromstring(raw, parser=parser)
    except etree.XMLSyntaxError as error:
        raise ValueError("invalid XML") from error
    if root.getroottree().docinfo.doctype:
        raise ValueError("DTD refused")
    if sum(1 for _ in root.iter()) > 100000:
        raise ValueError("XML element budget exceeded")
    return root


def validate_arxml(raw, schema, *, expected_schema_sha256):
    """Check one ARXML document against a trusted, self-contained XSD."""
    from lxml import etree
    if not isinstance(schema, bytes) or not 1 <= len(schema) <= MAX_BYTES:
        raise ValueError("invalid schema size")
    if not isinstance(expected_schema_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_schema_sha256):
        raise ValueError("invalid expected schema fingerprint")
    if hashlib.sha256(schema).hexdigest() != expected_schema_sha256:
        raise ValueError("schema fingerprint mismatch")
    schema_root = _parse(schema, MAX_BYTES)
    if schema_root.tag != XSD + "schema" or schema_root.get("targetNamespace") != NS:
        raise ValueError("unsupported schema namespace")
    if any(node.tag in {XSD + n for n in ("include", "import", "redefine", "override")} for node in schema_root.iter()):
        raise ValueError("external schema composition unsupported")
    try:
        validator = etree.XMLSchema(schema_root)
    except etree.XMLSchemaParseError as error:
        raise ValueError("invalid or unsupported XSD") from error
    root = _parse(raw, 1024 * 1024)
    if root.tag != "{" + NS + "}AUTOSAR":
        raise ValueError("unsupported AUTOSAR root")
    valid = validator.validate(root)
    errors = [{"line": e.line, "type": e.type_name} for e in list(validator.error_log)[:128]]
    return {"schema": "zarc.arxml-xsd-check.v1", "document_sha256": hashlib.sha256(raw).hexdigest(),
            "xsd_sha256": expected_schema_sha256, "validator": "lxml/libxml2",
            "validator_version": list(etree.LXML_VERSION), "libxml_version": list(etree.LIBXML_VERSION),
            "xsd_check": "PASS" if valid else "FAIL", "diagnostics": errors,
            "diagnostics_truncated": len(validator.error_log) > 128,
            "schema_authority": "caller-pinned", "semantic_conformance": "NOT RUN",
            "native_interoperability": "NOT RUN", "acceptance": "NOT RUN"}
