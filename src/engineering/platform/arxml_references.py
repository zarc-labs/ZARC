"""Selected package-level ARXML reference inventory across local documents."""
import re
import xml.etree.ElementTree as ET

from .arxml_inventory import NS, inspect_arxml

DOC_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
PATH = re.compile(r"(?:/[A-Za-z][A-Za-z0-9_]{0,127}){1,17}")


def inspect_references(documents):
    """Check literal absolute paths and exact DEST tags, not AUTOSAR metamodel conformance."""
    if not isinstance(documents, dict) or not 1 <= len(documents) <= 16:
        raise ValueError("invalid document count")
    if any(not isinstance(key, str) or not DOC_ID.fullmatch(key) for key in documents):
        raise ValueError("invalid document identifier")
    sources, targets, references = {}, {}, []
    for key in sorted(documents):
        raw = documents[key]
        # Reuse the bounded parser and reject declarations before scanning references.
        inventory = inspect_arxml(raw)
        sources[key] = inventory["source_sha256"]
        for selected, items in ((True, inventory["records"]), (False, inventory["unsupported_elements"])):
            for item in items:
                path, kind = item["path"], item["kind"]
                if path in targets:
                    if kind != "AR-PACKAGE" or targets[path]["kind"] != kind:
                        raise ValueError(f"duplicate target: {path}")
                    targets[path]["documents"].append(key)
                else:
                    targets[path] = {"kind": kind, "selected": selected, "documents": [key]}
        root = ET.fromstring(raw.decode("utf-8-sig"))
        for ordinal, node in enumerate(root.iter(), 1):
            if not node.tag.startswith(NS) or not node.tag.endswith(("-REF", "-TREF")):
                continue
            if len(references) >= 4096:
                raise ValueError("reference budget exceeded")
            value = (node.text or "").strip()
            dest = node.get("DEST")
            record = {"document": key, "element_ordinal": ordinal, "tag": node.tag[len(NS):],
                      "path": value[:2193], "dest": dest[:128] if dest is not None else None}
            if len(node) or not PATH.fullmatch(value) or not dest or len(dest) > 128:
                record["status"] = "UNSUPPORTED_REFERENCE"
            else:
                record["status"] = "PENDING"
            references.append(record)
    for record in references:
        if record["status"] != "PENDING":
            continue
        target = targets.get(record["path"])
        if target is None:
            record["status"] = "UNRESOLVED"
        elif not target["selected"]:
            record["status"] = "UNSUPPORTED_TARGET"
        elif target["kind"] != record["dest"]:
            record["status"] = "DEST_MISMATCH_OR_UNSUPPORTED"
        else:
            record["status"] = "MATCH"
    return {"schema": "zarc.arxml-reference-inventory.v1", "sources": sources,
            "targets": dict(sorted(targets.items())), "references": references,
            "literal_reference_check": ("NOT RUN" if not references else
                                        "HOLD" if any(r["status"] != "MATCH" for r in references) else "PASS"),
            "schema_conformance": "NOT RUN", "native_interoperability": "NOT RUN", "acceptance": "NOT RUN"}
