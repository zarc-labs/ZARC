"""Negative-stimulus mutation harness for H0-02."""

from __future__ import annotations

import shutil
import stat
import tempfile
from pathlib import Path

from .serialization import load_json, sha256_file, write_json
from .json_schema import validate
from .model import WorkspaceError, _safe_relative, load_workspace
from .registry import SchemaError, SchemaRegistry
from .validate import validate_workspace


class CaseError(ValueError):
    pass


def _rmtree_force(path: Path) -> None:
    # Directory traversal and removal require owner search permission on POSIX.
    # Do not follow symlinks or change permissions on objects outside this tree.
    path = Path(path)
    if path.is_symlink():
        path.unlink()
        return
    if not path.exists():
        return
    path.chmod(stat.S_IRWXU)
    for item in path.rglob("*"):
        if not item.is_symlink():
            item.chmod(stat.S_IRWXU if item.is_dir() else stat.S_IRUSR | stat.S_IWUSR)
    shutil.rmtree(path)


def make_read_only_copy(source: Path, target: Path) -> Path:
    """Copy the workspace and remove write permission from every entry.

    Every entry is protected or none is: a copy that still admits writes would
    make the read-only case it serves unmeasurable, so a refused permission
    change is reported instead of skipped.
    """
    target = Path(target)
    if target.exists():
        _rmtree_force(target)
    shutil.copytree(source, target)
    refused = []
    for item in sorted(target.rglob("*")):
        try:
            item.chmod(stat.S_IREAD if not item.is_dir() else stat.S_IREAD | stat.S_IXUSR)
        except OSError as exc:
            refused.append(f"{item.relative_to(target)}: {exc.strerror or exc}")
    if refused:
        _rmtree_force(target)
        raise CaseError(
            f"could not make {len(refused)} copied entries read-only: "
            + "; ".join(refused[:5])
        )
    return target


def load_case(path: Path, registry: SchemaRegistry | None = None) -> dict:
    registry = registry or SchemaRegistry()
    case = load_json(Path(path))
    try:
        resolved = registry.resolve("zarc.case/1.0.0")
    except SchemaError as exc:
        raise CaseError(str(exc)) from exc
    messages = validate(case, resolved.schema)
    if messages:
        raise CaseError("invalid case manifest: " + "; ".join(messages))
    return case


def _pointer_parts(pointer: str) -> list[str]:
    if not pointer.startswith("/") or pointer == "/":
        raise CaseError(f"unsupported JSON pointer: {pointer}")
    return [part.replace("~1", "/").replace("~0", "~") for part in pointer[1:].split("/")]


def _resolve_parent(data, pointer: str):
    parts = _pointer_parts(pointer)
    node = data
    for part in parts[:-1]:
        if isinstance(node, list):
            node = node[int(part)]
        else:
            node = node[part]
    return node, parts[-1]


def _apply_pointer_mutation(data, mutation: dict) -> None:
    parent, key = _resolve_parent(data, mutation.get("pointer", ""))
    op = mutation["op"]
    if op == "set_pointer":
        if isinstance(parent, list):
            parent[int(key)] = mutation.get("value")
        elif key in parent:
            parent[key] = mutation.get("value")
        else:
            raise CaseError(f"pointer key not found: {key}")
    elif op == "delete_pointer":
        if isinstance(parent, list):
            del parent[int(key)]
        elif key in parent:
            del parent[key]
        else:
            raise CaseError(f"pointer key not found: {key}")
    elif op == "append_pointer":
        target = parent[key] if isinstance(parent, dict) else parent[int(key)]
        if not isinstance(target, list):
            raise CaseError(f"append target is not an array: {mutation.get('pointer')}")
        target.append(mutation.get("value"))
    else:
        raise CaseError(f"unsupported mutation op: {op}")


def _refresh_digest(root: Path, relative: str) -> None:
    """Repoint the declared digest at the mutated file.

    Without this the workspace would fail on the identity mismatch alone and the
    stimulus would exercise the digest gate rather than the semantic rule it
    names. Byte corruption has no parseable content to declare, so it is not
    refreshed.
    """
    manifest_path = root / "workspace.json"
    manifest = load_json(manifest_path)
    digest = sha256_file(root / relative)
    found = False
    for entry in manifest.get("files", []):
        if entry.get("path") == relative:
            entry["sha256"] = digest
            found = True
    if not found:
        raise CaseError(f"mutation target is not declared in the workspace: {relative}")
    write_json(manifest_path, manifest)


def apply_mutation(workspace: Path, mutation: dict) -> None:
    relative = mutation.get("path", "")
    try:
        target = _safe_relative(workspace, relative)
    except WorkspaceError as exc:
        raise CaseError(str(exc)) from exc
    if mutation["op"] == "corrupt_bytes":
        with target.open("ab") as handle:
            handle.write(b"\n")
        return
    data = load_json(target)
    _apply_pointer_mutation(data, mutation)
    write_json(target, data)
    _refresh_digest(workspace, relative)


def run_negative_stimuli(base_workspace: Path, case: dict, workdir: Path) -> dict:
    workdir = Path(workdir).resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    results = []
    for stimulus in case.get("stimuli", []):
        stimulus_id = stimulus["stimulus_id"]
        if "/" in stimulus_id or "\\" in stimulus_id or ".." in stimulus_id:
            raise CaseError(f"invalid stimulus_id: {stimulus_id}")
        scratch = Path(tempfile.mkdtemp(prefix="stimulus-", dir=workdir))
        target = scratch / "workspace"
        try:
            try:
                shutil.copytree(base_workspace, target)
                apply_mutation(target, stimulus["mutation"])
                workspace = load_workspace(target)
                validation = validate_workspace(workspace)
            except (CaseError, WorkspaceError, OSError, ValueError) as exc:
                results.append(
                    {
                        "stimulus_id": stimulus_id,
                        "description": stimulus["description"],
                        "matched": False,
                        "verdict": "ERROR",
                        "error": str(exc),
                        "expected": stimulus["expected"],
                    }
                )
                continue
            error_codes = sorted({item["code"] for item in validation.errors})
            warning_codes = sorted({item["code"] for item in validation.warnings})
            expected = stimulus["expected"]
            matched = validation.verdict == expected["verdict"]
            matched = matched and set(expected.get("required_codes", [])) <= set(error_codes)
            matched = matched and set(expected.get("required_warnings", [])) <= set(warning_codes)
            matched = matched and not (set(expected.get("forbidden_codes", [])) & set(error_codes))
            results.append(
                {
                    "stimulus_id": stimulus_id,
                    "description": stimulus["description"],
                    "matched": matched,
                    "verdict": validation.verdict,
                    "error_codes": error_codes,
                    "warning_codes": warning_codes,
                    "expected": expected,
                }
            )
        finally:
            _rmtree_force(scratch)
    return {
        "case_id": case.get("case_id"),
        "total": len(results),
        "passed": sum(1 for item in results if item["matched"]),
        "verdict": "PASS" if results and all(item["matched"] for item in results) else "FAIL",
        "results": results,
    }


def run_case_file(case_path: Path, workspace: Path, workdir: Path) -> dict:
    case = load_case(case_path)
    return run_negative_stimuli(workspace, case, workdir)
