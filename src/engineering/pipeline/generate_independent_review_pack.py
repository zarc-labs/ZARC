"""Generate the exact-revision inputs an independent review package needs."""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REQ = Path("docs/requirements/5.0.0")
ARC = Path("docs/architecture/5.0.0")
REQUIREMENTS = 380
CLAUSES = 46
DELIVERABLES = 30
REGISTERS = (
    ("risks", "23-risks.md", "RISK", 23),
    ("change_requests", "24-change-requests.md", "CR", 17),
    ("self_review_findings", "review-record.md", "RF", 20),
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checkout_state(root):
    """The exact revision and its tracked modifications, so identity is not assumed."""
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("invalid revision identity")
    changes = subprocess.check_output(["git", "status", "--porcelain",
                                       "--untracked-files=no"], cwd=root, text=True)
    return revision, changes


def tracked_tree(root):
    """The pinned tracked tree; filesystem traversal would admit untracked files."""
    output = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    files = [path for path in output.decode("utf-8").split("\0") if path]
    if not files or len(set(files)) != len(files):
        raise ValueError("invalid tracked tree inventory")
    return files


def read(root, rel, key):
    """Controlled table: one header, exact row width and unique identifiers."""
    with (root / rel).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream)
        header = next(reader, None)
        if (not header or len(set(header)) != len(header)
                or any(not name.strip() for name in header)):
            raise ValueError(f"invalid table header: {rel}")
        if key not in header:
            raise ValueError(f"missing identifier column: {rel}")
        result = {}
        for row in reader:
            if len(row) != len(header):
                raise ValueError(f"row width differs from the header: {rel}")
            if any("\n" in value or "\r" in value or "\0" in value for value in row):
                raise ValueError(f"embedded control character: {rel}")
            record = dict(zip(header, row))
            if not record[key].strip() or record[key] in result:
                raise ValueError(f"duplicate or empty identifier: {rel}")
            result[record[key]] = record
    if not result:
        raise ValueError(f"empty controlled table: {rel}")
    return result


def contiguous(ids, label):
    """Numbered identities must be unique and gapless from one."""
    numbers = sorted(int(identity) for identity in ids)
    if numbers != list(range(1, len(numbers) + 1)):
        raise ValueError(f"incomplete {label} inventory")


def deliverables(root):
    """Declared deliverable rows, with the maturity each row states for itself."""
    docs = []
    for line in (root / ARC / "README.md").read_text(encoding="utf-8").splitlines():
        cells = [cell.strip() for cell in line.split("|")[1:-1]]
        if len(cells) != 4 or not re.fullmatch(r"ARC-[0-9]{3}", cells[0]):
            continue
        identifier, title, links, maturity = cells
        if not links or not maturity:
            raise ValueError(f"incomplete architecture deliverable: {identifier}")
        docs.append({"id": identifier, "title": title, "artifact_links": links,
                     "formal_maturity": maturity, "state": "NOT REVIEWED",
                     "reviewer": "", "finding_id": "", "rationale": ""})
    if [doc["id"] for doc in docs] != [f"ARC-{index:03d}" for index in range(1, DELIVERABLES + 1)]:
        raise ValueError("deliverable register incomplete")
    return docs


def architecture_baseline(root):
    """The declared architecture baseline identity, read from its own record."""
    baseline = json.loads((root / ARC / "baseline.json").read_text(encoding="utf-8"))
    identity = baseline.get("architecture_baseline")
    if baseline.get("schema") != 1 or not isinstance(identity, str) or not identity.strip():
        raise ValueError("invalid architecture baseline identity")
    return identity


def inventories(root):
    """Declared decision and view inventories: gapless, numbered and diagrammed."""
    decisions = sorted((root / ARC / "adr").glob("ADR-*.md"))
    for path in decisions:
        if not re.fullmatch(r"ADR-[0-9]{4}-.+\.md", path.name):
            raise ValueError(f"unsupported architecture decision name: {path.name}")
    contiguous([path.name.split("-")[1] for path in decisions], "architecture decision")
    views = sorted((root / ARC / "views").glob("VIEW-*.mmd"))
    for path in views:
        if not re.fullmatch(r"VIEW-[0-9]{3}-.+\.mmd", path.name):
            raise ValueError(f"unsupported architecture view name: {path.name}")
        if not path.read_text(encoding="utf-8").strip():
            raise ValueError(f"empty architecture view: {path.name}")
        if not path.with_suffix(".svg").is_file():
            raise ValueError(f"architecture view without a diagram: {path.name}")
    contiguous([path.name.split("-")[1] for path in views], "architecture view")
    return decisions, views


def register_records(root, rel, prefix):
    """Defined register rows; a textual mention elsewhere is not a record."""
    ids = []
    for number, line in enumerate((root / ARC / rel).read_text(encoding="utf-8").splitlines(), 1):
        if not re.match(r"\| " + re.escape(prefix) + r"-[0-9]{3} \|", line):
            continue
        identifier = line.split("|")[1].strip()
        if not line.split("|")[2].strip():
            raise ValueError(f"empty {prefix} register record: {rel}:{number}")
        ids.append(identifier)
    if len(set(ids)) != len(ids):
        raise ValueError(f"duplicate {prefix} register record: {rel}")
    return ids


def pack(root, require_clean=False):
    """Assemble the review inputs; nothing generated here records a decision."""
    state = checkout_state(root)
    if require_clean and state[1]:
        raise ValueError("a review package requires a clean tracked checkout")
    requirements = read(root, REQ / "requirements.csv", "ID")
    clauses = read(root, REQ / "clauses.csv", "Clause_ID")
    trace = read(root, ARC / "traceability/requirements-traceability.csv", "Requirement_ID")
    clause_trace = read(root, ARC / "traceability/clause-traceability.csv", "Clause_ID")
    if (len(requirements) != REQUIREMENTS or len(clauses) != CLAUSES
            or set(requirements) != set(trace) or set(clauses) != set(clause_trace)):
        raise ValueError("review coverage is incomplete")
    items = []
    for req, row in requirements.items():
        alloc = trace[req]
        if (row["Scope"], row["Gate"], row["Profile"]) != (alloc["Scope"], alloc["Gate"], alloc["Profile"]):
            raise ValueError(f"allocation metadata drift {req}")
        items.append({"id": req, "kind": "requirement", "source": row, "allocation": alloc,
                      "review": {"state": "NOT REVIEWED", "reviewer": "", "rationale": "",
                                 "finding_id": "", "evidence_reference": ""}})
    for cid, row in clauses.items():
        alloc = clause_trace[cid]
        if (row["Parent_ID"] not in requirements or row["Parent_ID"] != alloc["Parent_ID"]
                or row["Scope"] != alloc["Scope"]):
            raise ValueError(f"clause metadata drift {cid}")
        items.append({"id": cid, "kind": "clause", "source": row, "allocation": alloc,
                      "review": {"state": "NOT REVIEWED", "reviewer": "", "rationale": "",
                                 "finding_id": "", "evidence_reference": ""}})
    docs = deliverables(root)
    decisions, views = inventories(root)
    registers = {"ADR": [{"path": path.relative_to(root).as_posix(), "sha256": sha(path),
                          "state": "NOT REVIEWED"} for path in decisions],
                 "views": [{"path": path.relative_to(root).as_posix(), "sha256": sha(path),
                            "state": "NOT REVIEWED"} for path in views]}
    for name, rel, prefix, expected in REGISTERS:
        ids = register_records(root, rel, prefix)
        if len(ids) != expected:
            raise ValueError(f"unexpected {name} register coverage: {len(ids)}")
        registers[name] = [{"id": identifier, "source": (ARC / rel).as_posix(),
                            "state": "NOT REVIEWED", "disposition": ""} for identifier in ids]
    sources = {}
    for rel in tracked_tree(root):
        if not rel.startswith((REQ.as_posix() + "/", ARC.as_posix() + "/")):
            continue
        if not (root / rel).is_file():
            raise ValueError("tracked review source is absent: " + rel)
        sources[rel] = sha(root / rel)
    if not sources:
        raise ValueError("empty review source inventory")
    baseline = architecture_baseline(root)
    record = {"schema": "zarc.independent-review-input/1",
              "source_commit": state[0],
              "requirements_revision": json.loads((root / REQ / "manifest.json").read_text(encoding="utf-8"))["baseline"],
              "requirements_manifest_sha256": sha(root / REQ / "manifest.json"),
              "previous_requirements_tag": subprocess.check_output(["git", "rev-parse", "requirements-v5.0.0^{commit}"], cwd=root, text=True).strip(),
              "architecture": baseline,
              "acceptance": "NOT RUN", "approval": "NOT RECORDED",
              "reviewer": {"name": "", "organization": "", "competence": "", "independence_declaration": "",
                           "conflicts": "", "date": "", "decision": "NOT RECORDED"},
              "source_sha256": sources, "requirements_and_clauses": items, "deliverables": docs,
              "registers": registers,
              "note": "Generated inputs only. No human judgement or independent approval is implied."}
    if require_clean and checkout_state(root) != state:
        raise ValueError("checkout changed while the review package was generated")
    return record


def publish(out, files):
    """Render every payload, then rename the complete package into place."""
    staging = out.with_name(out.name + ".staging")
    if out.exists() or staging.exists():
        raise FileExistsError(f"{out}: review package already exists")
    staging.mkdir(parents=True)
    try:
        for name, payload, encoding in files:
            (staging / name).write_text(payload, encoding=encoding)
        os.replace(staging, out)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    record = pack(ROOT, require_clean=True)
    fields = ["id", "kind", "requirement", "acceptance_criteria", "scope", "gate", "component",
              "interfaces", "adrs", "allocation_rationale", "evidence_plan", "review_state",
              "reviewer", "finding_id", "rationale", "evidence_reference"]
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for item in record["requirements_and_clauses"]:
        source, allocation = item["source"], item["allocation"]
        writer.writerow({"id": item["id"], "kind": item["kind"], "requirement": source["Requirement"],
                         "acceptance_criteria": source["Acceptance"], "scope": source["Scope"],
                         "gate": source.get("Gate", ""), "component": allocation["Component_ID"],
                         "interfaces": allocation["Interface_IDs"], "adrs": allocation["ADR_IDs"],
                         "allocation_rationale": allocation["Review_Note"],
                         "evidence_plan": allocation["Evidence_Plan"],
                         "review_state": "NOT REVIEWED"})
    publish(args.out, [
        ("review-input.json",
         json.dumps(record, indent=2, ensure_ascii=False, sort_keys=True) + "\n", "utf-8"),
        ("review-input.csv", buffer.getvalue(), "utf-8-sig")])
    print(f"{len(record['requirements_and_clauses'])} requirement/clause inputs; "
          f"{len(record['deliverables'])} architecture deliverables; all decisions NOT RECORDED")


if __name__ == "__main__":
    main()
