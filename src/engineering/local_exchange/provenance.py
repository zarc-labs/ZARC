"""Candidate accountable fact provenance for the local engineering workspace."""
# SPDX-License-Identifier: Apache-2.0
from collections import Counter, defaultdict, deque


def assess_provenance(manifest, inventories):
    """Resolve declared origin and derivation; never authenticate source claims."""
    errors = []

    def issue(code, location):
        errors.append({"code": code, "location": location})

    def nonempty(value):
        return type(value) is str and bool(value.strip())

    sources = {}
    ambiguous = set()
    for source in manifest.get("sources", []):
        sid = source.get("source_id")
        if not nonempty(sid):
            issue("SOURCE_ID_INVALID", "workspace.json")
            continue
        if sid in sources:
            ambiguous.add(sid)
            issue("SOURCE_AUTHORITY_DUPLICATE", sid)
        else:
            sources[sid] = source
        if not all(nonempty(source.get(field)) for field in ("organization", "owner", "revision")):
            ambiguous.add(sid)
            issue("SOURCE_AUTHORITY_INCOMPLETE", sid)

    def resolved(sid):
        return nonempty(sid) and sid in sources and sid not in ambiguous

    if not resolved(manifest.get("source_authority")):
        issue("WORKSPACE_AUTHORITY_UNRESOLVED", "workspace.json")
    revisions = set(manifest.get("revisions", []))
    facts = {}
    duplicate_facts = set()
    inventory_ids = set()
    for path, inventory in inventories:
        iid = inventory.get("inventory_id")
        if not nonempty(iid) or iid in inventory_ids:
            issue("INVENTORY_ID_INVALID_OR_DUPLICATE", path)
        else:
            inventory_ids.add(iid)
        if not resolved(inventory.get("authority")):
            issue("INVENTORY_AUTHORITY_UNRESOLVED", path)
        for fact in inventory.get("facts", []):
            fid = fact.get("fact_id")
            if not nonempty(fid):
                issue("FACT_ID_INVALID", path)
                continue
            if fid in facts:
                duplicate_facts.add(fid)
                issue("FACT_ID_DUPLICATE", fid)
                continue
            facts[fid] = (path, iid, inventory.get("revision"), fact)

    records = []
    dependencies = {}
    for fid, (path, iid, revision, fact) in sorted(facts.items()):
        sid = fact.get("authority")
        kind = fact.get("authority_kind")
        refs = fact.get("derived_from", [])
        if not resolved(sid):
            issue("FACT_AUTHORITY_UNRESOLVED", fid)
        if not nonempty(revision) or revision not in revisions or fact.get("revision") != revision:
            issue("FACT_PROVENANCE_REVISION_INVALID", fid)
        if (type(refs) is not list or any(not nonempty(ref) for ref in refs)
                or (type(refs) is list and all(nonempty(ref) for ref in refs) and len(set(refs)) != len(refs))):
            issue("PROVENANCE_REFERENCES_INVALID", fid)
            refs = []
        if kind not in ("source", "derived") or (kind == "source" and refs) or (kind == "derived" and not refs):
            issue("PROVENANCE_KIND_INVALID", fid)
        for ref in refs:
            if ref not in facts or ref in duplicate_facts:
                issue("PROVENANCE_REFERENCE_UNRESOLVED", fid)
        dependencies[fid] = {ref for ref in refs if ref in facts}
        if resolved(sid) and fid not in duplicate_facts:
            source = sources[sid]
            records.append({"fact_id": fid, "inventory_id": iid, "source_file": path,
                            "fact_revision": revision, "authority": sid,
                            "organization": source["organization"], "owner": source["owner"],
                            "source_revision": source["revision"], "authority_kind": kind,
                            "derived_from": sorted(refs)})

    # Iterative graph traversal avoids recursion limits for long derivation chains.
    remaining = Counter({fid: len(refs) for fid, refs in dependencies.items()})
    dependents = defaultdict(list)
    for fid, refs in dependencies.items():
        for ref in refs:
            dependents[ref].append(fid)
    queue = deque(sorted(fid for fid, count in remaining.items() if count == 0))
    while queue:
        fid = queue.popleft()
        for child in dependents[fid]:
            remaining[child] -= 1
            if remaining[child] == 0:
                queue.append(child)
    for fid in sorted(fid for fid, count in remaining.items() if count):
        issue("PROVENANCE_CYCLE_OR_DEPENDENCY", fid)

    return {"verdict": "FAIL" if errors else "PASS", "errors": errors,
            "records": records if not errors else [], "source_authenticity": "NOT VERIFIED",
            "acceptance": "NOT RUN"}
