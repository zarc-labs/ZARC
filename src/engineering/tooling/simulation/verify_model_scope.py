"""Compare declared model-layer integration scope with what actually imports it.

The virtual lab keeps two similarly named things: the candidate host model tree
under ``simulation/virtual-lab/models/`` and the genuinely consumed
``src/engineering/simulation/virtual_lab.py`` functional lab. This tool reads
``simulation/virtual-lab/models/model-scope.json`` and reports a finding for every drift
between the declared integration status and the importers found in the repository,
so a stale "candidate only" or "integrated" statement cannot survive a commit.
"""
# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path
import re

SCHEMA = "zarc.vhl-model-scope/1"
SCOPE_MARKER = "behavioural-approximation, not protocol-conformant"
MODELS_DIR = "simulation/virtual-lab/models"
MANIFEST = MODELS_DIR + "/model-scope.json"
# The guard names the paths and strings it checks, so it is excluded from its own scan,
# as are the two scope records whose purpose is to name every subtree.
SELF = "src/engineering/tooling/simulation/verify_model_scope.py"
SCOPE_RECORDS = (MODELS_DIR + "/README.md", MANIFEST)
REFERENCE_KEYS = ("production_importers", "test_importers", "workflow_references",
                  "documentation_references", "in_tree_dependents")
INTEGRATION = ("integrated", "unintegrated", "documentation-only")
SCAN_ROOTS = (".github", "docker", "docs", "native", "simulation", "src", "tests")
CODE_SUFFIXES = {".cmake", ".cpp", ".hpp", ".md", ".ps1", ".py", ".robot", ".sh",
                 ".txt", ".yaml", ".yml"}
# Packaging output enumerates source paths as plain text, so a build performed in the
# same tree would otherwise be counted as an importer of the model layer. Residue is
# excluded from the census, and a scope record that cites it is refused by name.
RESIDUE_MARKERS = ("__pycache__", "node_modules", ".venv", "venv")


def is_residue(rel):
    """True for generated packaging or environment output, never for authored source."""
    parts = rel.split("/")
    return any(part.endswith(".egg-info") or part in ("build", "dist") or part in RESIDUE_MARKERS
               for part in parts[:-1]) or parts[-1].endswith(".egg-info")


MAX_SOURCE_BYTES = 2 * 1024 * 1024  # Generated evidence blobs are not importers.
MODULE_PATTERNS = (
    re.compile(r"from\s+\.virtual_lab\s+import"),
    re.compile(r"from\s+engineering\.simulation\.virtual_lab\s+import"),
    re.compile(r"engineering[./]simulation[./]virtual_lab\.py"),
    re.compile(r"engineering\.simulation\.virtual_lab\b"),
)
REQUIRED_ENTRY_KEYS = ("path", "integration") + REFERENCE_KEYS


def classify(rel):
    """Bucket a referencing file by the kind of claim its presence supports."""
    parts = rel.split("/")
    if "__pycache__" in parts:
        return None
    if parts[-1].endswith(".md"):
        return "documentation_references"
    if parts[-1].startswith("test_") or "tests" in parts:
        return "test_importers"
    if parts[0] == ".github":
        return "workflow_references"
    return "production_importers"


def name_mentioned(text, name):
    """Detect path, dotted-import, os.path.join and pathlib-join references."""
    escaped = re.escape(name)
    return bool(re.search(
        rf"models[/\\.]{escaped}(?![\w-])|['\"]models['\"]\s*[/,]\s*['\"]{escaped}['\"]"
        rf"|MODELS\s*/\s*['\"]{escaped}['\"]", text))


def row_states(row, status):
    """A scope-record row must state the declared status, not merely its opposite."""
    if status == "integrated":
        return re.search(r"(?<!un)integrated", row) is not None
    return status in row


def corpus(root):
    """Each scannable file read once, as repository-relative text."""
    entries, skipped = [], 0
    for base in SCAN_ROOTS:
        directory = root / base
        if not directory.is_dir():
            continue
        for path in sorted(p for p in directory.rglob("*")
                           if p.is_file() and p.suffix.lower() in CODE_SUFFIXES
                           and "__pycache__" not in p.parts):
            rel = path.relative_to(root).as_posix()
            if rel in SCOPE_RECORDS or rel == SELF or is_residue(rel):
                continue
            if path.stat().st_size > MAX_SOURCE_BYTES:
                skipped += 1
                continue
            entries.append((rel, path.read_text(encoding="utf-8", errors="ignore")))
    return entries, skipped


def collect(entries, name):
    """Every referencing file for one model subtree, split inside and outside."""
    prefix = MODELS_DIR + "/"
    buckets = {key: [] for key in REFERENCE_KEYS}
    for rel, text in entries:
        if not name_mentioned(text, name):
            continue
        if rel.startswith(prefix):
            # A subtree's own files are not dependents of that subtree.
            if rel == prefix + name or rel.startswith(prefix + name + "/"):
                continue
            buckets["in_tree_dependents"].append(rel)
            continue
        kind = classify(rel)
        if kind:
            buckets[kind].append(rel)
    return {key: sorted(values) for key, values in buckets.items()}


def module_consumers(entries, declared_module):
    """Code files other than the module itself that reference the consumed lab module."""
    found = []
    for rel, text in entries:
        if rel == declared_module:
            continue
        if any(pattern.search(text) for pattern in MODULE_PATTERNS):
            kind = classify(rel)
            if kind and kind != "documentation_references":
                found.append(rel)
    return sorted(found)


def residue_cited(values, label):
    """Refuse a record that cites generated output, so a dirty tree cannot launder itself."""
    if not isinstance(values, list):
        return []
    cited = [str(rel) for rel in values if is_residue(str(rel))]
    if not cited:
        return []
    return [f"{label} cites generated packaging output {cited}; a build artifact cannot "
            "evidence an integration claim"]


def constant(text, name):
    match = re.search(rf"^{re.escape(name)}\s*=\s*([0-9]+)", text, re.MULTILINE)
    if not match:
        raise ValueError(f"constant {name} absent")
    return int(match.group(1))


def check_entry(entries, root, entry):
    """One declared subtree: status, reference sets and documentation-only shape."""
    name = entry.get("path")
    missing = [key for key in REQUIRED_ENTRY_KEYS if key not in entry]
    if missing or not isinstance(name, str):
        return [f"{name or entry}: declaration missing keys {missing}"]
    status = entry["integration"]
    if status not in INTEGRATION:
        return [f"{name}: unknown integration status {status!r}"]
    target = root / MODELS_DIR / name
    if not target.exists():
        return [f"{name}: declared path absent from the model tree"]
    errors = []
    actual = collect(entries, name)
    for key in REFERENCE_KEYS:
        errors.extend(residue_cited(entry[key], f"{name}: declared {key}"))
        if entry[key] != actual[key]:
            errors.append(f"{name}: declared {key} {entry[key]} != observed {actual[key]}")
    if status == "integrated" and not actual["production_importers"]:
        errors.append(f"{name}: declared integrated but no production importer exists")
    if status == "unintegrated" and actual["production_importers"]:
        errors.append(f"{name}: declared unintegrated while production importers exist "
                      f"{actual['production_importers']}")
    if status == "unintegrated" and entry.get("candidate_only") is not True:
        errors.append(f"{name}: unintegrated entry must declare candidate_only true")
    if status == "documentation-only":
        if actual["production_importers"]:
            errors.append(f"{name}: declared documentation-only but imported by production")
        if entry.get("readme") is not True:
            errors.append(f"{name}: documentation-only entry must declare readme true")
        if not entry.get("limitation_text"):
            errors.append(f"{name}: documentation-only entry lacks limitation text")
        if not (target / "README.md").is_file():
            errors.append(f"{name}: documentation-only entry has no README.md")
        python = sorted(p.name for p in target.glob("*.py"))
        if python:
            errors.append(f"{name}: declared documentation-only but carries {python}")
    return errors


def check_ecu_inventory(root, declared):
    """Pin the instance count the audit record and the reading disagreed about."""
    path = root / declared["path"]
    if not path.is_file():
        return [f"ecu_inventory: {declared['path']} absent"]
    data = json.loads(path.read_text(encoding="utf-8"))
    instances = data.get("instances")
    if not isinstance(instances, list):
        return ["ecu_inventory: instances is not a list"]
    errors = []
    if len(instances) != declared["instances"]:
        errors.append(f"ecu_inventory: {declared['instances']} declared, "
                      f"{len(instances)} present")
    total = data.get("counts", {}).get("total")
    if total != len(instances):
        errors.append(f"ecu_inventory: counts.total {total} != {len(instances)} instances")
    if len(data) != declared["top_level_keys"]:
        errors.append(f"ecu_inventory: {declared['top_level_keys']} declared top-level keys, "
                      f"{len(data)} present")
    if declared["top_level_keys"] == declared["instances"]:
        errors.append("ecu_inventory: key count and instance count must not be conflated")
    return errors


def check_can_model(root, declared):
    """Keep the CAN stand-in thresholds and their recorded divergence in sync."""
    path = root / declared["source"]
    if not path.is_file():
        return [f"can_model: {declared['source']} absent"]
    text = path.read_text(encoding="utf-8", errors="ignore")
    errors = []
    thresholds = ("model_error_passive_above", "model_bus_off_above",
                  "standard_error_passive_above", "standard_bus_off_above")
    if any(key not in declared for key in thresholds):
        return [f"can_model: declaration missing thresholds "
                f"{[key for key in thresholds if key not in declared]}"]
    if SCOPE_MARKER not in text:
        errors.append(f"can_model: {declared['source']} lost the MODEL_SCOPE designation")
    observed = {}
    for key, name in (("model_error_passive_above", "MODEL_ERROR_PASSIVE_ABOVE"),
                      ("model_bus_off_above", "MODEL_BUS_OFF_ABOVE"),
                      ("standard_error_passive_above", "STANDARD_ERROR_PASSIVE_ABOVE"),
                      ("standard_bus_off_above", "STANDARD_BUS_OFF_ABOVE")):
        try:
            observed[key] = constant(text, name)
        except ValueError:
            errors.append(f"can_model: {name} absent from {declared['source']}")
            continue
        if observed[key] != declared[key]:
            errors.append(f"can_model: {name} declared {declared[key]}, source {observed[key]}")
    for name in ("MODEL_ERROR_PASSIVE_ABOVE", "MODEL_BUS_OFF_ABOVE"):
        if not re.search(rf"self\.error_count > {name}\b", text):
            errors.append(f"can_model: inject_error no longer evaluates {name}")
    diverged = (declared["model_error_passive_above"] != declared["standard_error_passive_above"]
                and declared["model_bus_off_above"] != declared["standard_bus_off_above"])
    if not diverged:
        errors.append("can_model: no divergence from the standard thresholds is recorded")
    return errors


def check(root):
    """Report every mismatch between the declared scope record and the repository."""
    root = Path(root).resolve()
    manifest_path = root / MANIFEST
    if not manifest_path.is_file():
        raise ValueError("model scope manifest absent")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != SCHEMA:
        raise ValueError("unsupported model scope manifest schema")
    if manifest.get("model_scope") != SCOPE_MARKER:
        raise ValueError("model scope designation missing from the manifest")
    entries, skipped = corpus(root)
    errors = []
    declared_paths = [entry.get("path") for entry in manifest["entries"]]
    if len(declared_paths) != len(set(declared_paths)):
        errors.append("duplicate subtree declaration")
    models = root / MODELS_DIR
    if not models.is_dir():
        raise ValueError("model tree absent")
    present = sorted([p.name for p in models.iterdir()
                      if p.is_dir() and p.name != "__pycache__"]
                     + [p.name for p in models.iterdir()
                        if p.suffix == ".py" and p.name != "__init__.py"])
    if sorted(path for path in declared_paths if isinstance(path, str)) != present:
        errors.append(f"declared subtree set {sorted(declared_paths)} != present {present}")
    for entry in manifest["entries"]:
        errors.extend(check_entry(entries, root, entry))
    for rel in manifest["scope_marker_files"]:
        path = root / rel
        if not path.is_file():
            errors.append(f"scope marker file {rel} absent")
        elif SCOPE_MARKER not in path.read_text(encoding="utf-8", errors="ignore"):
            errors.append(f"scope marker text lost from {rel}")
    errors.extend(check_ecu_inventory(root, manifest["ecu_inventory"]))
    errors.extend(check_can_model(root, manifest["can_model"]))
    disambiguation = manifest["disambiguation"]
    module = disambiguation["consumed_module"]
    if not (root / module).is_file():
        errors.append(f"disambiguation: consumed module {module} absent")
    if module == MODELS_DIR or module.startswith(MODELS_DIR + "/"):
        errors.append("disambiguation: the model tree cannot disambiguate itself")
    observed = module_consumers(entries, module)
    errors.extend(residue_cited(disambiguation["consumers"], "disambiguation: declared consumers"))
    if observed != disambiguation["consumers"]:
        errors.append(f"disambiguation: declared consumers {disambiguation['consumers']} "
                      f"!= observed {observed}")
    if not observed:
        errors.append("disambiguation: consumed module has no consumers to distinguish")
    for claim in disambiguation["documented_in"]:
        path = root / claim
        if not path.is_file():
            errors.append(f"disambiguation document {claim} absent")
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if "virtual_lab.py" not in text or "models/" not in text:
            errors.append(f"disambiguation document {claim} no longer names both concepts")
    readme = models / "README.md"
    if not readme.is_file():
        errors.append("model tree README.md absent")
    else:
        text = readme.read_text(encoding="utf-8", errors="ignore")
        if SCOPE_MARKER not in text:
            errors.append("model tree README.md lost the scope designation")
        for entry in manifest["entries"]:
            name = entry["path"]
            row = next((line for line in text.splitlines()
                        if f"`{name}" in line and "|" in line), None)
            if row is None:
                errors.append(f"model tree README.md does not list {name}")
            elif not row_states(row, entry["integration"]):
                errors.append(f"model tree README.md row for {name} does not state "
                              f"{entry['integration']!r}")
    return {
        "schema": SCHEMA,
        "verdict": "RECORDS_COMPLETE" if not errors else "HOLD",
        "acceptance": "NOT RUN",
        "approval_authenticity": "NOT VERIFIED",
        "findings": errors,
        "subtrees": {entry["path"]: entry["integration"] for entry in manifest["entries"]},
        "declared_ecu_instances": manifest["ecu_inventory"]["instances"],
        "files_scanned": len(entries),
        "files_skipped_oversized": skipped,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[4])
    args = parser.parse_args()
    result = check(args.root)
    print(json.dumps(result, indent=2, sort_keys=True))
    print(f"Model scope gate: {result['verdict']}, {len(result['findings'])} findings; "
          "acceptance NOT RUN.")
    return 0 if result["verdict"] == "RECORDS_COMPLETE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
