"""Validate explicit non-unittest evidence selectors without claiming execution."""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import re
from pathlib import Path, PurePosixPath

_FIELDS = {"job", "test_path", "selector", "scope"}
_JOB_NAME = re.compile(r"[A-Za-z0-9_-]+")


def _uncommented(line):
    """Drop a YAML comment; a '#' inside a value is content, not a comment."""
    for index, character in enumerate(line):
        if character == "#" and (index == 0 or line[index - 1] in " \t"):
            return line[:index].rstrip()
    return line.rstrip()


def _jobs(text):
    """Top-level jobs mapping: its key indent and each job name with its line index."""
    lines = text.splitlines()
    starts = [index for index, line in enumerate(lines) if _uncommented(line) == "jobs:"]
    if len(starts) != 1:
        raise ValueError("unsupported workflow jobs layout")
    block = []
    for index in range(starts[0] + 1, len(lines)):
        content = _uncommented(lines[index])
        if not content:
            continue
        if content.startswith("\t"):
            # A tab is not YAML indentation, so the mapping shape would be a guess.
            raise ValueError("unsupported workflow jobs layout")
        if not content.startswith(" "):
            break
        block.append((index, len(content) - len(content.lstrip(" ")), content))
    if not block:
        raise ValueError("no explicit workflow jobs")
    # The key indent is discovered from the document instead of assumed to be two.
    base = min(indent for _, indent, _ in block)
    jobs = []
    for index, indent, content in block:
        if indent != base:
            continue
        name, separator, value = content.strip().partition(":")
        if (not separator or not _JOB_NAME.fullmatch(name)
                or (value and not value.startswith(" "))):
            raise ValueError("unsupported workflow jobs layout")
        jobs.append((name, index))
    if len({name for name, _ in jobs}) != len(jobs):
        raise ValueError("duplicate workflow job")
    return base, jobs


def job_body(text, job):
    """Lines of one job block, so a reference must be named by the job that runs it."""
    base, jobs = _jobs(text)
    lines = text.splitlines()
    for name, index in jobs:
        if name != job:
            continue
        body = []
        for line in lines[index + 1:]:
            content = _uncommented(line)
            if content and len(content) - len(content.lstrip(" ")) <= base:
                break
            body.append(content)
        return "\n".join(body)
    raise ValueError("unknown workflow job")


def workflow_jobs(text):
    """Recognize the top-level jobs mapping; an unsupported layout fails closed."""
    return {name for name, _ in _jobs(text)[1]}


def validate_workflow_test_refs(root, link, tracked=None, withdrawn=()):
    """Require exact job and source anchors; a reference is not a test result."""
    refs = link.get("workflow_test_refs", [])
    if type(refs) is not list:
        raise ValueError("invalid workflow test reference list")
    if not refs:
        return []
    root = Path(root)
    withdrawn = set(withdrawn)
    jobs_by_workflow = {}
    seen = set()
    for ref in refs:
        if (type(ref) is not dict or set(ref) not in (_FIELDS, _FIELDS | {"workflow"})
                or any(type(v) is not str or not v.strip() for v in ref.values())):
            raise ValueError("invalid workflow test reference")
        workflow = ref.get("workflow", link["workflow"])
        # Validate the controlled path form as POSIX on every host: a Windows host
        # would otherwise accept "/workflow.yml" because it has no drive letter.
        location = PurePosixPath(workflow)
        if (location.is_absolute() or ".." in location.parts or "\\" in workflow
                or location.as_posix() != workflow or not location.parts):
            raise ValueError("invalid workflow path")
        # A workflow declared withdrawn is absent from this revision, so its job and
        # step identities cannot be resolved; an undeclared absence is still an error.
        absent = tracked is not None and workflow not in tracked
        if absent and workflow not in withdrawn:
            raise ValueError("workflow reference not tracked or not declared withdrawn")
        if not absent:
            if workflow not in jobs_by_workflow:
                text = (root / workflow).read_text(encoding="utf-8-sig")
                jobs_by_workflow[workflow] = (text, workflow_jobs(text))
            text, jobs = jobs_by_workflow[workflow]
            if ref["job"] not in jobs:
                raise ValueError("unknown workflow job")
        # The anchored text lives in a linked test file, or in the workflow itself
        # when the selector names a job step rather than a test source line.
        anchor = ref["test_path"]
        if anchor != workflow and anchor not in link["test_paths"]:
            raise ValueError("workflow reference outside linked test files")
        if not absent:
            # The job must name the evidence it is said to exercise; naming is not
            # execution, so this remains a static anchor rather than an outcome.
            evidence = ref["selector"] if anchor == workflow else anchor
            if evidence not in job_body(text, ref["job"]):
                raise ValueError("workflow job does not invoke the referenced evidence")
        if not (absent and anchor == workflow):
            source = (root / anchor).read_text(encoding="utf-8-sig")
            if source.count(ref["selector"]) != 1:
                raise ValueError("workflow test selector missing or ambiguous")
        identity = (workflow, ref["job"], ref["test_path"], ref["selector"])
        if identity in seen:
            raise ValueError("duplicate workflow test reference")
        seen.add(identity)
    return refs
