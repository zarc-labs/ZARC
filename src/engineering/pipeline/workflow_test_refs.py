"""Validate explicit non-unittest evidence selectors without claiming execution."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import re
from pathlib import Path, PurePosixPath, PureWindowsPath


_FIELDS = {"job", "test_path", "selector", "scope"}
_JOBS_HEADER = re.compile(r"jobs:[ ]*(?:#.*)?")
_JOB = re.compile(r"([A-Za-z0-9_-]+):[ ]*(?:#.*)?")

def workflow_jobs(text):
    """Recognize the repository's explicit top-level jobs block."""
    lines = text.splitlines()
    headers = [i for i, line in enumerate(lines) if _JOBS_HEADER.fullmatch(line)]
    if len(headers) != 1:
        raise ValueError("unsupported workflow jobs layout")
    jobs = set()
    depth = None
    for line in lines[headers[0]+1:]:
        stripped = line.lstrip()
        if not stripped or stripped.startswith("#"):
            continue
        if not line[0].isspace():
            break
        if "\t" in line[:len(line)-len(stripped)]:
            raise ValueError("unsupported workflow jobs layout")
        indent = len(line)-len(stripped)
        if depth is None:
            depth = indent
        if indent > depth:
            continue
        match = _JOB.fullmatch(stripped)
        if indent != depth or not match:
            raise ValueError("unsupported workflow jobs layout")
        job = match.group(1)
        if job in jobs:
            raise ValueError("duplicate workflow job")
        jobs.add(job)
    if not jobs:
        raise ValueError("no explicit workflow jobs")
    return jobs


def _relative_location(root, path, kind):
    if not isinstance(path, str) or not path.strip() or any(ord(char) < 32 for char in path):
        raise ValueError(f"invalid {kind} path")
    location = PurePosixPath(path)
    if (location.anchor or PureWindowsPath(path).drive or ".." in location.parts or "\\" in path
            or location.as_posix() != path or not location.parts):
        raise ValueError(f"invalid {kind} path")
    destination = Path(root) / path
    if not destination.resolve().is_relative_to(Path(root).resolve()):
        raise ValueError(f"invalid {kind} path")
    return destination


def validate_candidate_workflow(root, link, tracked=None):
    """Allow an explicit open workflow only with retained historical provenance."""
    current = link.get("workflow")
    retired = link.get("retired_workflow")
    if retired is not None:
        if (not isinstance(retired, str)
                or re.fullmatch(r"\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml", retired) is None):
            raise ValueError("invalid retired workflow path")
    if current is None:
        if retired is None or link.get("workflow_test_refs"):
            raise ValueError("unassigned workflow requires historical provenance and no current refs")
        return
    location = _relative_location(root, current, "current workflow")
    if (tracked is not None and current not in tracked) or not location.is_file():
        raise ValueError("candidate workflow not tracked: " + current)


def validate_workflow_test_refs(root, link, tracked=None):
    """Require exact job and source anchors; a reference is not a test result."""
    refs = link.get("workflow_test_refs", [])
    if type(refs) is not list:
        raise ValueError("invalid workflow test reference list")
    if not refs:
        return []
    root = Path(root)
    jobs_by_workflow = {}
    seen = set()
    for ref in refs:
        if (type(ref) is not dict or set(ref) not in (_FIELDS, _FIELDS | {"workflow"})
                or any(type(v) is not str or not v.strip() for v in ref.values())):
            raise ValueError("invalid workflow test reference")
        workflow = ref.get("workflow", link["workflow"])
        location = _relative_location(root, workflow, "workflow")
        if tracked is not None and workflow not in tracked:
            raise ValueError("workflow reference not tracked")
        if workflow not in jobs_by_workflow:
            jobs_by_workflow[workflow] = workflow_jobs(location.read_text(encoding="utf-8-sig"))
        if ref["job"] not in jobs_by_workflow[workflow]:
            raise ValueError("unknown workflow job")
        if ref["test_path"] not in link["test_paths"]:
            raise ValueError("workflow reference outside linked test files")
        test_path = ref["test_path"]
        source_path = _relative_location(root, test_path, "test")
        if tracked is not None and test_path not in tracked:
            raise ValueError("workflow test path not tracked")
        source = source_path.read_text(encoding="utf-8-sig")
        if source.count(ref["selector"]) != 1:
            raise ValueError("workflow test selector missing or ambiguous")
        identity = (workflow, ref["job"], ref["test_path"], ref["selector"])
        if identity in seen:
            raise ValueError("duplicate workflow test reference")
        seen.add(identity)
    return refs


NATIVE_SUFFIXES = {".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".hh", ".hxx"}


def validate_native_source_anchors(root, link):
    """Check selected simple C/C++ definition signatures, not arbitrary C++ syntax.

    This deliberately supports only explicit signatures followed by a function
    body. It is not a compiler, call graph, or semantic implementation review.
    """
    refs = link.get("native_source_anchors", [])
    if not isinstance(refs, list):
        raise ValueError("invalid native anchor list")
    seen = set()
    for ref in refs:
        if (not isinstance(ref, dict) or set(ref) != {"path", "symbol", "anchor", "scope"}
                or any(not isinstance(value, str) or not value.strip() for value in ref.values())):
            raise ValueError("invalid native anchor")
        path, symbol, anchor = ref["path"], ref["symbol"], ref["anchor"]
        if (path not in link["source_paths"] or Path(path).suffix not in NATIVE_SUFFIXES
                or not path.startswith("src/runtime/")):
            raise ValueError("native anchor outside linked runtime sources")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", symbol):
            raise ValueError("invalid native symbol")
        key = (path, symbol)
        if key in seen:
            raise ValueError("duplicate native symbol anchor")
        seen.add(key)
        source = (Path(root) / path).read_text(encoding="utf-8-sig")
        if source.count(anchor) != 1 or "\n" in anchor:
            raise ValueError("missing or ambiguous native anchor: " + symbol)
        start = source.index(anchor)
        if start and source[start - 1] != "\n":
            raise ValueError("native anchor must start at a source line")
        if not re.match(r"[A-Za-z_][A-Za-z0-9_ *]*\b" + re.escape(symbol) + r"\s*\(", anchor):
            raise ValueError("native anchor does not identify a function signature")
        tail = source[start:]
        if not re.match(r"[^\{;]+\)\s*\{", tail):
            raise ValueError("native anchor does not identify a definition")
    return refs
