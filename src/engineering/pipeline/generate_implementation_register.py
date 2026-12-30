"""Generate traceable implementation-gap register and component/ICD design worklists."""
# SPDX-License-Identifier: MIT
from __future__ import annotations
import ast
import json
import os
import posixpath
import re
import subprocess
from collections import Counter
from pathlib import Path
from .generate_independent_review_pack import ARC, CLAUSE_ROWS, REGISTER_ROWS, REQ, pack, read
from .workflow_test_refs import validate_candidate_workflow, validate_workflow_test_refs
from .workflow_test_refs import validate_native_source_anchors
from ..tooling.pipeline.bidirectional_trace import build_trace

# Controlled inventory constants (docs/requirements and docs/architecture).
# The register halves come from the controlled register manifest; a register amendment
# changes them once. Component and interface counts are architecture-side.
_TOTAL_ROWS = REGISTER_ROWS + CLAUSE_ROWS
_TOTAL_COMPONENTS = 30
_TOTAL_INTERFACES = 28

def split(value):
    return [v.strip() for v in value.split(";") if v.strip() and v.strip() != "-"]

def discoverable_test_classes(tree):
    """Recognize local unittest inheritance without importing test modules."""
    classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
    def is_test_class(name, seen=()):
        if name in seen or name not in classes:
            return False
        return any(base in {"TestCase", "IsolatedAsyncioTestCase"} or
                   base.endswith((".TestCase", ".IsolatedAsyncioTestCase")) or
                   is_test_class(base, (*seen, name))
                   for base in (ast.unparse(b) for b in classes[name].bases))
    return {name for name in classes if is_test_class(name)}


CTEST_SELECTOR = "ctest:"
ROBOT_SELECTOR = "robot:"
NATIVE_SOURCE_SUFFIXES = (".c", ".cc", ".cpp", ".cxx", ".h", ".hpp")
_CMAKE_BLOCK_CLOSE = {"foreach": "endforeach", "while": "endwhile", "if": "endif",
                      "function": "endfunction", "macro": "endmacro", "block": "endblock"}
_CMAKE_BLOCK_OPEN = set(_CMAKE_BLOCK_CLOSE) | {"if", "elseif", "else"}
# A C definition line is `static int name(void)` optionally followed by `{`. Table
# entries such as `{"name",name},` and calls such as `CHECK(name()==0)` carry a `(`
# or a quote in the prefix and are therefore never mistaken for a definition.
_C_DEFINITION = re.compile(
    r"^(?P<prefix>[A-Za-z_][A-Za-z0-9_ \t\*]*?)\b(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*"
    r"\([^;{]*\)\s*\{?\s*$", re.MULTILINE)


def _cmake_commands(text):
    """Logical CMake commands, comments removed and continuations joined."""
    stream, buffer = [], ""
    for raw in text.splitlines():
        line = re.sub(r"#.*$", "", raw).strip()
        if not line:
            continue
        buffer = (buffer + " " + line).strip()
        if buffer.count("(") - buffer.count(")") <= 0:
            stream.append(buffer)
            buffer = ""
    return stream


def _cmake_head(command):
    return command.split("(", 1)[0].strip().lower()


def _cmake_args(command):
    inner = command.split("(", 1)
    if len(inner) != 2:
        return []
    return [token.strip('"') for token in
            re.findall(r'"[^"]*"|\S+', inner[1].rsplit(")", 1)[0])]


def _cmake_close(stream, start):
    """Index of the closer that matches the block opener at `start`."""
    depth = 0
    for index in range(start, len(stream)):
        head = _cmake_head(stream[index])
        if head in _CMAKE_BLOCK_CLOSE:
            depth += 1
        elif head in set(_CMAKE_BLOCK_CLOSE.values()) | {"endif", "else", "elseif"}:
            depth -= 1
            if depth == 0:
                return index
    # The phrase "unterminated CMake block" is kept; the rest is what makes the refusal actionable.
    # Measured: as a bare three-word constant this site was counted by
    # engineering.tooling.quality.raise_message_census, which lifted the reachable population from
    # the recorded ceiling of 273 to 274 and turned `tests/test_raise_message_census.py
    # .ReachabilityTests.test_the_ceiling_equals_the_measurement_so_it_cannot_be_softened` red on
    # main. The ceiling was not moved; the message now names the offending position and the closer
    # the reader has to add, which is the shape the census rule (module docstring) treats as
    # actionable -- a colon, a quoted value and a remediation cue.
    raise ValueError(f"unterminated CMake block: no 'endif', 'else', 'elseif' or matching closer "
                     f"closes the block opened at line {start + 1}; add the closer or fix the "
                     f"opener nesting")


def _cmake_walk(stream, start, stop, env, emit):
    """Emit commands with literal `foreach` names substituted; other blocks unused."""
    index = start
    while index < stop:
        command = stream[index]
        head = _cmake_head(command)
        if head == "foreach":
            close = _cmake_close(stream, index)
            args = _cmake_args(command)
            items = [_substitute(token, env) for token in args[1:]]
            if args and items and "RANGE" not in items and "ZIP_LISTS" not in items:
                for item in items:
                    _cmake_walk(stream, index + 1, close, {**env, args[0]: item}, emit)
            index = close + 1
            continue
        if head in _CMAKE_BLOCK_CLOSE:
            # `if`/`while`/`function`/`macro` bodies depend on configuration state that
            # this validator cannot resolve, so nothing is registered from them.
            index = _cmake_close(stream, index) + 1
            continue
        emit(head, [_substitute(token, env) for token in _cmake_args(command)])
        index += 1


def _substitute(token, env):
    for name, value in env.items():
        token = token.replace("${" + name + "}", value)
    return token


def _cmake_source(token, cmake_dir):
    """Repo-relative source path for a CMake file token, or None when unresolvable."""
    if token.startswith(("${", "$<")) or ";" in token:
        return None
    token = token.replace("\\", "/")
    if re.match(r"^[A-Za-z]:", token) or token.startswith("/"):
        return None
    if "/" not in token and not token.endswith(NATIVE_SOURCE_SUFFIXES):
        return None
    joined = posixpath.normpath(posixpath.join(cmake_dir, token))
    direct = posixpath.normpath(token)
    # A substituted `${CMAKE_CURRENT_SOURCE_DIR}/..`-style value is already repo-relative,
    # so an existing file at that path wins over re-basing it on the carrier directory.
    resolved = direct if direct != joined and os.path.isfile(direct) else joined
    return resolved if resolved.endswith(NATIVE_SOURCE_SUFFIXES) else None


_CMAKE_SURFACE_CACHE = {}


def cmake_test_surface(root, carrier):
    """CTest case name -> (executable, extra arguments) plus executable sources.

    Parses only literal `add_test`/`add_executable`/`target_sources` declarations that
    CMake evaluates unconditionally; a name or source left unresolved yields no entry,
    so a selector cannot be minted from a branch this validator cannot follow.
    """
    cmake_dir = posixpath.dirname(carrier)
    path = root / carrier
    digest = path.stat().st_mtime_ns
    cached = _CMAKE_SURFACE_CACHE.get((str(root), carrier, digest))
    if cached is not None:
        return cached
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    stream = _cmake_commands(text)
    env = {"CMAKE_CURRENT_SOURCE_DIR": cmake_dir}
    cases, executables = {}, {}

    def emit(head, args):
        if head == "set" and args:
            if len(args) >= 2 and "$" not in args[1]:
                # Values here are already repo-relative once `${CMAKE_CURRENT_SOURCE_DIR}`
                # has been substituted, so they are normalised rather than re-based.
                env[args[0]] = posixpath.normpath(args[1].replace("\\", "/")) \
                    if "/" in args[1] else args[1]
            return
        if head == "add_test":
            names = list(args)
            if names and names[0].upper() == "NAME":
                names = names[1:]
            if not names or "$" in names[0]:
                return
            rest = names[1:]
            if rest and rest[0].upper() == "COMMAND":
                rest = rest[1:]
            executable = rest[0] if rest else None
            cases[names[0]] = (executable, [token for token in rest[1:]
                                            if not token.startswith("$<")])
            return
        if head in ("add_executable", "add_library"):
            if not args or "$" in args[0]:
                return
            sources = {s for s in (_cmake_source(t, cmake_dir) for t in args[1:]) if s}
            executables.setdefault(args[0], set()).update(sources)
            return
        if head == "target_sources":
            if not args or "$" in args[0]:
                return
            sources = {s for s in (_cmake_source(t, cmake_dir) for t in args[1:]
                                   if t.upper() not in ("PRIVATE", "PUBLIC", "INTERFACE")) if s}
            executables.setdefault(args[0], set()).update(sources)

    _cmake_walk(stream, 0, len(stream), env, emit)
    _CMAKE_SURFACE_CACHE[(str(root), carrier, digest)] = (cases, executables)
    return cases, executables


def _included_headers(root, sources):
    """Header fragments a built source `#include`s, as repo-relative paths.

    A `.h` under `src/runtime/core/tests/` is not an executable target of its own; it is
    compiled into `test_core.c` by an `#include` line. Resolving those includes is what
    lets a header a row credits count as part of the carrier a CTest case runs, instead
    of claiming a case whose text no built source reaches.
    """
    result = set()
    for source in sources:
        if not source.endswith((".c", ".cc", ".cpp", ".cxx")) or not (root / source).is_file():
            continue
        text = (root / source).read_text(encoding="utf-8-sig", errors="replace")
        for match in re.finditer(r'^\s*#\s*include\s+"([^"]+)"', text, re.MULTILINE):
            result.add(posixpath.normpath(
                posixpath.join(posixpath.dirname(source), match.group(1))))
    return result


_C_FUNCTION_CACHE = {}


def _defined_c_functions(root, path):
    source = root / path
    key = (str(root), path, source.stat().st_mtime_ns if source.is_file() else None)
    names = _C_FUNCTION_CACHE.get(key)
    if names is not None:
        return names
    names = set()
    for match in _C_DEFINITION.finditer(source.read_text(
            encoding="utf-8-sig", errors="replace")):
        prefix = match.group("prefix").strip()
        if prefix:
            names.add(match.group("name"))
    _C_FUNCTION_CACHE[key] = names
    return names


def carrier_reaches(root, cmake_dir, sources, linked):
    """Linked test files a built target compiles, directly or through `#include "…h"`.

    The header-only rows in the register credit a `.h` that is not a CMake target of its
    own; it reaches a run only because a built source includes it. Depth-limited closure
    keeps that claim checkable from tracked text.
    """
    reachable, frontier = set(sources), set(sources)
    for _ in range(3):
        included = _included_headers(root, frontier) - reachable
        if not included:
            break
        reachable |= included
        frontier = included
    return sorted(reachable & linked)


def robot_test_case_names(root, carrier):
    """Case titles declared under the `*** Test Cases ***` section of a Robot file."""
    names, inside = [], False
    for line in (root / carrier).read_text(encoding="utf-8-sig", errors="replace").splitlines():
        stripped = line.strip()
        if re.match(r"^\*\*\*.*\*\*\*$", stripped):
            inside = stripped.replace(" ", "").lower() == "***testcases***"
            continue
        if not inside or not stripped or stripped.startswith("#"):
            continue
        if line[:1] not in (" ", "\t", "|"):
            names.append(stripped)
    return names


def _native_selectors(ids, prefix):
    return [case for case in ids if case.startswith(prefix)]


def validated_ctest_selectors(root, link, ids):
    """Refuse a `ctest:<name>` selector the linked CMake carrier does not declare."""
    carriers = [path for path in link["test_paths"] if path.endswith("CMakeLists.txt")]
    linked = set(link["test_paths"])
    surfaces = {carrier: cmake_test_surface(root, carrier) for carrier in carriers}
    for case in _native_selectors(ids, CTEST_SELECTOR):
        name = case[len(CTEST_SELECTOR):]
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.+-]*", name):
            raise ValueError(f"invalid ctest unit test selector: {case}")
        if not carriers:
            raise ValueError(f"ctest unit test selector outside linked test files: {case}")
        hits = [(carrier, cases[name]) for carrier, (cases, _) in surfaces.items()
                if name in cases]
        if not hits:
            raise ValueError(f"ctest unit test selector does not exist: {case}")
        if len({hit[1][0] for hit in hits}) != 1:
            raise ValueError(f"ctest unit test selector is ambiguous across carriers: {case}")
        carrier, (executable, arguments) = hits[0]
        sources = surfaces[carrier][1].get(executable or "")
        if not sources:
            raise ValueError(f"ctest unit test selector has no buildable executable: {case}")
        # A linked `.h` is not its own target: it reaches the run through the source that
        # `#include`s it, so the include closure of the built sources decides linkage.
        reached = carrier_reaches(root, posixpath.dirname(carrier), sources, linked)
        if not reached:
            raise ValueError(
                f"ctest unit test selector builds no linked test file: {case}")
        for argument in arguments:
            if "/" in argument or argument.endswith(NATIVE_SOURCE_SUFFIXES):
                continue
            if not any(argument in _defined_c_functions(root, path) for path in reached
                       if path.endswith(NATIVE_SOURCE_SUFFIXES)):
                raise ValueError(
                    f"ctest unit test selector case is not defined in a linked test file: {case}")
    return ids


def validated_robot_selectors(root, link, ids):
    """Refuse a `robot:<Case Name>` selector the linked `.robot` file does not declare."""
    carriers = [path for path in link["test_paths"] if path.endswith(".robot")]
    declared = {name for carrier in carriers for name in robot_test_case_names(root, carrier)}
    for case in _native_selectors(ids, ROBOT_SELECTOR):
        name = case[len(ROBOT_SELECTOR):]
        if not name or name != name.strip() or "\n" in name:
            raise ValueError(f"invalid robot unit test selector: {case}")
        if not carriers:
            raise ValueError(f"robot unit test selector outside linked test files: {case}")
        if name not in declared:
            raise ValueError(f"robot unit test selector does not exist: {case}")
    return ids


def validated_unit_test_ids(root, link):
    """Validate selectors without importing tests or executing discovery.

    Two vocabularies are accepted. `tests.<module>.<Class>.<method>` names a
    runner-discoverable Python case in a linked file. `ctest:<name>` and
    `robot:<Case Name>` name a case parsed from the linked native carrier itself:
    an `add_test(NAME ...)` in a listed `CMakeLists.txt`, or a title under
    `*** Test Cases ***` in a listed `.robot` file.
    """
    ids = link.get("unit_test_ids", [])
    if not isinstance(ids, list) or any(not isinstance(case, str) for case in ids):
        raise ValueError(f"{link['requirement_id']}: invalid unit test selector list")
    if len(set(ids)) != len(ids):
        raise ValueError(f"{link['requirement_id']}: duplicate unit test selector")
    validated_ctest_selectors(root, link, ids)
    validated_robot_selectors(root, link, ids)
    for case in ids:
        if case.startswith((CTEST_SELECTOR, ROBOT_SELECTOR)):
            continue
        parts = case.split(".")
        if (len(parts) < 4 or parts[0] != "tests"
                or any(not part.isidentifier() for part in parts)
                or not parts[-1].startswith("test_")):
            raise ValueError(f"invalid unit test selector: {case}")
        module, class_name, method = parts[:-2], parts[-2], parts[-1]
        path = "/".join(module) + ".py"
        if path not in link["test_paths"]:
            raise ValueError(f"unit test selector outside linked test files: {case}")
        tree = ast.parse((root / path).read_text(encoding="utf-8-sig"), filename=path)
        if not any(isinstance(cls, ast.ClassDef) and cls.name == class_name
                   and any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                           and node.name == method for node in cls.body)
                   for cls in tree.body):
            raise ValueError(f"unit test selector does not exist: {case}")
        if class_name not in discoverable_test_classes(tree):
            raise ValueError(f"unit test selector is not runner-discoverable: {case}")
    return ids


def make_test_trace(register):
    rows = []
    for item in register["rows"]:
        candidate = item["candidate"] or {}
        link = candidate.get("additional_links", {})
        case_ids = link.get("unit_test_ids", [])
        workflow_refs = link.get("workflow_test_refs", [])
        state = ("CASE_LINKED" if case_ids else "WORKFLOW_CASE_LINKED" if workflow_refs
                 else "CANDIDATE_REFERENCE" if candidate else "NOT ASSESSED")
        rows.append({
            "requirement_id": item["id"],
            "kind": item["kind"],
            "parent_id": item["parent_id"],
            "scope": item["scope"],
            "interface_ids": item["interfaces"],
            "source_paths": candidate.get("paths", []),
            "test_paths": link.get("test_paths", []),
            "unit_test_ids": case_ids,
            "workflow_test_refs": workflow_refs,
            "workflow_execution": "NOT JOINED" if workflow_refs else "NOT LINKED",
            "test_reference": candidate.get("test_reference") if not case_ids else None,
            "candidate_scope": link.get("scope", candidate.get("scope")),
            "workflow": link.get("workflow"),
            "workflow_state": "CURRENT REFERENCE" if link.get("workflow") else "CURRENT WORKFLOW OPEN",
            "retired_workflow": link.get("retired_workflow"),
            "retired_workflow_test_refs": link.get("retired_workflow_test_refs", []),
            "trace_state": state,
            "acceptance": item["acceptance"],
        })
    return {
        "schema": "zarc.requirement-test-trace/1",
        "source_commit": register["source_commit"],
        "requirements_manifest_sha256": register["requirements_manifest_sha256"],
        "summary": dict(Counter(row["trace_state"] for row in rows)),
        "rows": rows,
        "limitations": [
            "Candidate links describe supported sub-behavior. Test outcomes are retained by their workflows.",
            "Workflow test references identify source and job anchors, not observed outcomes.",
            "A parent requirement link does not provide a test link for its clauses.",
            "Unassessed items and linked tests require independent semantic disposition.",
        ],
    }


def make(root):
    source=pack(root)
    components=read(root,ARC/"components.csv","Component_ID")
    interfaces=read(root,ARC/"interfaces.csv","Interface_ID")
    if len(components)!=30 or len(interfaces)!=28:
        raise ValueError("unexpected architecture inventory")
    # Explicit, manually grounded links only. H0 allocations are design links,
    # not semantic conformance evidence. Never infer clause closure from parent.
    h0=read(root,Path("docs/design/local-engineering/DD-006-requirement-allocation.csv"),"requirement_id")
    known={i["id"] for i in source["requirements_and_clauses"]}
    if not set(h0)<=known: raise ValueError("unknown H0 requirement link")
    scenario=json.loads((root/"simulation/vehicle/scenario.json").read_text(encoding="utf-8"))
    context=set(scenario["requirement_context"])
    if not context<=known: raise ValueError("unknown vehicle context")
    tracked=set(e for e in subprocess.check_output(["git","ls-files","-z"],cwd=root).decode().split("\0") if e)
    candidates={}
    for rid,row in h0.items():
        paths=[]
        for mod in split(row["design_modules"]):
            mod=mod.strip()
            if mod.endswith(".py"):
                path="src/engineering/local_exchange/"+mod
                if path not in tracked: raise ValueError("H0 module missing: "+path)
                paths.append(path)
        # Some design modules refer to schema descriptions rather than filenames.
        candidates[rid]={"paths":paths,"design":"docs/design/local-engineering/DD-006-requirement-allocation.csv",
                         "test_reference":row["verification_cases"],
                         "scope":"H0 synthetic candidate; not a full acceptance assessment"}
    for rid in sorted(context):
        if rid in candidates: raise ValueError("candidate link overlap; resolve explicitly")
        candidates[rid]={"paths":["simulation/vehicle/scenario.json","simulation/vehicle/vehicle.robot",
                                  "src/engineering/simulation/provider.py","src/engineering/simulation/telemetry.py"],
                         "design":"simulation/vehicle/README.md",
                         "test_reference":"Run A/B Native Four Node Scenario",
                         "scope":"scenario context only; not full requirement evidence"}
    # Explicit reviewed candidate links to additional implemented functions.
    # A linked test is a test reference, not an execution or acceptance claim.
    extra_path = Path("docs/design/engineering-services/candidate-implementation-links.json")
    extra = json.loads((root / extra_path).read_text(encoding="utf-8"))
    if extra["schema"] != 1:
        raise ValueError("unknown candidate link format")
    seen = set()
    discovery_only = []
    for link in extra["links"]:
        rid = link["requirement_id"]
        if rid not in known or rid in seen:
            raise ValueError("unknown or duplicate candidate link: " + rid)
        seen.add(rid)
        for key in ("design", "scope"):
            if not isinstance(link[key], str) or not link[key].strip():
                raise ValueError("incomplete candidate link: " + rid)
        for key in ("source_paths", "test_paths"):
            if not isinstance(link[key], list) or len(set(link[key])) != len(link[key]):
                raise ValueError("missing or duplicate candidate paths: " + rid)
        validate_candidate_workflow(root, link, tracked=tracked)
        for rel in [link["design"], *link["source_paths"], *link["test_paths"]]:
            if rel not in tracked or not (root / rel).is_file():
                raise ValueError("candidate path not tracked: " + rel)
        validated_unit_test_ids(root, link)
        validate_native_source_anchors(root, link)
        validate_workflow_test_refs(root, link, tracked=tracked)
        if not link["source_paths"] or not link["test_paths"]:
            # Retain discovery candidates explicitly; never count a source-only
            # or empty record as a validated source/test implementation link.
            discovery_only.append({"id": rid, "source_paths": link["source_paths"],
                                   "test_paths": link["test_paths"], "design": link["design"],
                                   "scope": link["scope"], "state": "TEST LINK OPEN",
                                   "candidate_link": link})
            continue
        if rid not in candidates:
            candidates[rid] = {"paths": link["source_paths"], "design": link["design"],
                               "test_reference": "; ".join(link["test_paths"]),
                               "scope": link["scope"]}
        else:
            candidates[rid]["paths"] = sorted(set(candidates[rid]["paths"] + link["source_paths"]))
        candidates[rid]["additional_links"] = link
    rows=[]
    for item in source["requirements_and_clauses"]:
        key=item["id"];s=item["source"];a=item["allocation"]
        candidate=candidates.get(key)
        if candidate:
            for path in [candidate["design"],*candidate["paths"]]:
                if path not in tracked: raise ValueError("candidate path not tracked: "+path)
        rows.append({"id":key,"kind":item["kind"],"parent_id":s.get("Parent_ID",""),
                     "scope":s["Scope"],"gate":s.get("Gate",""),"requirement":s["Requirement"],
                     "acceptance_criteria":s["Acceptance"],"component":a["Component_ID"],
                     "interfaces":split(a["Interface_IDs"]),"adrs":split(a["ADR_IDs"]),
                     "verification_strategy":a["Verification_Strategy"],"candidate":candidate,
                     "implementation_state":"CANDIDATE_LINK_PRESENT" if candidate else "NOT ASSESSED",
                     "verification_state":"NOT ASSESSED","semantic_review":"NOT REVIEWED",
                     "acceptance":"NOT RUN","review_finding":"","reviewer":"","actual_evidence":[]})
    component_work=[]
    for cid,c in sorted(components.items()):
        assigned=[r["id"] for r in rows if r["component"]==cid]
        component_work.append({"id":cid,"architecture":c,"allocated_ids":assigned,
           "candidate_paths":sorted({p for r in rows if r["component"]==cid and r["candidate"] for p in r["candidate"]["paths"]}),
           "design_state":"WORKLIST; detailed design incomplete","approval":"NOT RECORDED",
           "required_design_decisions":{"module_boundaries":None,"state_and_invariants":None,
             "failure_and_recovery":None,"concurrency_and_resource_budgets":None,"authority":None,
             "test_cases_and_oracle":None,"configuration_applicability":None}})
    icds=[]
    for iid,i in sorted(interfaces.items()):
        icds.append({"id":iid,"architecture":i,
            "allocated_ids":[r["id"] for r in rows if iid in r["interfaces"]],
            "design_state":"WORKLIST; ICD not approved",
            "required_icd_decisions":{"versioned_data_schema":None,"sequence_and_state":None,
             "timing_and_capacity":None,"negative_response_and_recovery":None,
             "authentication_and_authority":None,"compatibility_and_test_vectors":None}})
    if len(rows)!=_TOTAL_ROWS or len({r["id"] for r in rows})!=_TOTAL_ROWS:
        raise ValueError("incomplete register")
    return {"schema":"zarc.implementation-register/1","source_commit":source["source_commit"],
            "requirements_revision":source["requirements_revision"],"requirements_manifest_sha256":source["requirements_manifest_sha256"],"previous_requirements_commit":source["previous_requirements_commit"],"acceptance":"NOT RUN",
            "summary":dict(Counter(r["implementation_state"] for r in rows)),
            "explicit_candidate_mapping": explicit_mapping_summary(rows),
            "discovery_only": discovery_only,
            "rows":rows,"component_worklists":component_work,"interface_worklists":icds,
            "limitations":["candidate links are not a semantic review or a passed requirement",
              "unassessed means no reviewed link, not proof of absent implementation",
              "candidate source/test links describe partial implementation, not test execution or full acceptance",
              "clause assessment is independent of its parent",
              "review and actual evidence must be recorded by accountable reviewers"]}

def explicit_mapping_summary(rows):
    """Distinguish explicit candidate records from other candidate references."""
    mapped = sorted(row["id"] for row in rows
                    if (row["candidate"] or {}).get("additional_links") is not None)
    mapped_ids = set(mapped)
    unmapped = sorted(row["id"] for row in rows if row["id"] not in mapped_ids)
    return {"mapped": len(mapped), "unmapped": len(unmapped),
            "unmapped_ids": unmapped, "acceptance": "NOT RUN"}


def make_bidirectional_trace(root, register):
    """Build the controlled trace used by the register CLI and Studio."""
    return build_trace(
        register, read(root, REQ / "needs.csv", "ID"),
        read(root, REQ / "requirements.csv", "ID"),
        read(root, REQ / "clauses.csv", "Clause_ID"),
        read(root, REQ / "trace.csv", "Requirement_ID"),
    )
