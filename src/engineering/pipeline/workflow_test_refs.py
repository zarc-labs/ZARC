"""Validate explicit non-unittest evidence selectors without claiming execution."""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import re
from pathlib import Path


_FIELDS = {"job", "test_path", "selector", "scope"}
_JOB = re.compile(r"  ([A-Za-z0-9_-]+):\s*")


def workflow_jobs(text):
    """Recognize the repository's explicit top-level jobs block; fail closed."""
    lines = text.splitlines()
    if lines.count("jobs:") != 1:
        raise ValueError("unsupported workflow jobs layout")
    jobs = set()
    for line in lines[lines.index("jobs:") + 1:]:
        if line and not line.startswith((" ", "#")):
            break
        match = _JOB.fullmatch(line)
        if match:
            job = match.group(1)
            if job in jobs:
                raise ValueError("duplicate workflow job")
            jobs.add(job)
    if not jobs:
        raise ValueError("no explicit workflow jobs")
    return jobs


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
    if not isinstance(current, str) or not current.strip():
        raise ValueError("invalid current workflow path")
    location = Path(current)
    if (location.anchor or ".." in location.parts or "\\" in current
            or location.as_posix() != current or not location.parts):
        raise ValueError("invalid current workflow path")
    if (tracked is not None and current not in tracked) or not (Path(root) / current).is_file():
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
        if not isinstance(workflow, str) or not workflow.strip():
            raise ValueError("invalid workflow path")
        location = Path(workflow)
        # A rooted path ("\\x" on Windows) is not absolute there but still escapes
        # the root when joined, so reject any anchor rather than only absolute paths.
        if (location.anchor or ".." in location.parts or "\\" in workflow
                or location.as_posix() != workflow or not location.parts):
            raise ValueError("invalid workflow path")
        if tracked is not None and workflow not in tracked:
            raise ValueError("workflow reference not tracked")
        if workflow not in jobs_by_workflow:
            jobs_by_workflow[workflow] = workflow_jobs((root / workflow).read_text(encoding="utf-8-sig"))
        if ref["job"] not in jobs_by_workflow[workflow]:
            raise ValueError("unknown workflow job")
        if ref["test_path"] not in link["test_paths"]:
            raise ValueError("workflow reference outside linked test files")
        source = (root / ref["test_path"]).read_text(encoding="utf-8-sig")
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
        if not re.match(r"[^{;]+\)\s*\{", tail):
            raise ValueError("native anchor does not identify a definition")
    return refs
