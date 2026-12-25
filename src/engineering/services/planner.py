"""Bounded native-step execution and the explicit local change plan; no shell expansion."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations
import os
import signal
import subprocess
from engineering.local_exchange.serialization import sha256_object
from .composition import sort_dependencies, resolve_service_configuration

NATIVE_STEP_TIMEOUT_SECONDS=900
MAX_NATIVE_LOG_BYTES=8*1024*1024


def run_native_command(argv, cwd, env, log_path):
    log_path.parent.mkdir(parents=True,exist_ok=True)
    try:
        with log_path.open("wb") as output:
            process=subprocess.Popen(
                list(argv),cwd=cwd,env=env,stdin=subprocess.DEVNULL,
                stdout=output,stderr=subprocess.STDOUT,
                start_new_session=(os.name!="nt"))
            try:
                return_code=process.wait(timeout=NATIVE_STEP_TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired as exc:
                if os.name=="nt":
                    process.terminate()
                else:
                    try:
                        os.killpg(process.pid,signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    if os.name=="nt":
                        process.kill()
                    else:
                        try:
                            os.killpg(process.pid,signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                    process.wait()
                raise ValueError(f"native provider step timed out; see {log_path.name}") from exc
    except OSError as exc:
        raise ValueError(f"native provider step could not start: {argv[0]}") from exc
    if log_path.stat().st_size>MAX_NATIVE_LOG_BYTES:
        raise ValueError(f"native provider log exceeded its limit: {log_path.name}")
    if return_code!=0:
        raise ValueError(f"native provider step failed with exit {return_code}; see {log_path.name}")


def create_change_plan(manifest, changes, dependency_graph, mandatory_tests):
    resolved=resolve_service_configuration(manifest)
    if not isinstance(dependency_graph,dict) or len(dependency_graph)>256:
        raise ValueError("invalid dependency graph")
    if not all(isinstance(k, str) and isinstance(v, (set, list, tuple))
               and all(isinstance(x, str) for x in v)
               for k, v in dependency_graph.items()):
        raise ValueError("invalid dependency graph entries")
    if not isinstance(changes,(list,set,tuple)) or not isinstance(mandatory_tests,(list,set,tuple)):
        raise ValueError("invalid changes or mandatory_tests")
    if not all(isinstance(x, str) for x in changes) or not all(isinstance(x, str) for x in mandatory_tests):
        raise ValueError("invalid change or mandatory test identifier")
    order=sort_dependencies(dependency_graph)
    if not changes or not set(changes)<=set(order) or not set(mandatory_tests)<=set(order):
        raise ValueError("unknown change or mandatory test")
    affected=set(changes)
    for node in order:
        if affected.intersection(dependency_graph[node]): affected.add(node)
    selected=affected|set(mandatory_tests)
    # All selected tasks also need their prerequisites.
    for node in reversed(order):
        if node in selected: selected.update(dependency_graph[node])
    result={"schema":"zarc.change-plan/1","configuration":resolved,
            "affected":[n for n in order if n in affected],
            "scheduled":[n for n in order if n in selected],
            "reuse_candidates":[n for n in order if n not in selected],
            "old_evidence_disposition":"REVIEW_REQUIRED; no automatic reuse or acceptance",
            "mandatory_tests":sorted(set(mandatory_tests)),"acceptance":"NOT RUN"}
    result["plan_sha256"]=sha256_object(result)
    return result
