"""Explicit local provider plans and controlled change scheduling; no shell expansion."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations
import hashlib
import json
import os
import shutil
import signal
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from engineering.local_exchange.serialization import sha256_object
from engineering.simulation.provider import RenodeArtifactProvider, compare_replays, VARIANTS
from .composition import sort_dependencies, resolve_service_configuration
from engineering.simulation.native_progress import stage

@dataclass(frozen=True)
class ProviderCapability:
    id:str
    environment:str
    time_model:str
    supported:tuple[str,...]
    limitations:tuple[str,...]

class SimulationProvider(Protocol):
    capability:ProviderCapability
    def execute(self, scenario:str, variant:str, captures:Path)->dict: ...

class RecordedRenodeProvider:
    # Observation/replay only, not a simulator process launcher.
    capability=ProviderCapability("renode-recorded","SIL","device uptime, logical order",
        ("DEMO-LIGHT-001",),("recorded artifacts only","no exact timing replay","no physical equivalence"))
    def execute(self, scenario, variant, captures):
        if scenario not in self.capability.supported or variant not in VARIANTS:
            raise ValueError("provider cannot execute requested scenario")
        provider=RenodeArtifactProvider()
        a,b=[provider.observe(captures/run,variant) for run in ("a","b")]
        return {"source":"recorded native SIL","variant":variant,"first":a,"second":b,
                "replay":compare_replays(a,b),"acceptance":"NOT RUN"}

NATIVE_STEP_TIMEOUT_SECONDS=900
MAX_NATIVE_LOG_BYTES=8*1024*1024
NATIVE_ROLES=("sensor","gateway","body","observer")


def _native_file_sha256(path):
    digest=hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024*1024),b""):
            digest.update(chunk)
    return digest.hexdigest()


def _run_native_command(argv, cwd, env, log_path):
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


class NativeRenodeProvider:
    """Build and execute the pinned four-node Renode fixture; results remain SIL."""
    capability=ProviderCapability(
        "renode-1.17.1-native","SIL","Renode global time; per-node device uptime",
        ("DEMO-LIGHT-001",),
        ("no physical timing","no electrical equivalence","no independent acceptance"))

    def execute_native(self, scenario, variant, source_root, zephyr_workspace, output_dir):
        stage("PREFLIGHT")
        if scenario not in self.capability.supported or variant not in VARIANTS:
            raise ValueError("provider cannot execute requested scenario")
        source_root=Path(source_root).resolve()
        zephyr_workspace=Path(zephyr_workspace).resolve()
        output_dir=Path(output_dir).resolve()
        if not source_root.is_dir() or not zephyr_workspace.is_dir():
            raise ValueError("source root or Zephyr workspace is unavailable")
        if not (zephyr_workspace/".west").exists():
            raise ValueError("Zephyr workspace has no west manifest")
        zephyr_base=Path(os.environ.get("ZEPHYR_BASE",zephyr_workspace/"zephyr")).resolve()
        if not zephyr_base.is_dir():
            raise ValueError("ZEPHYR_BASE is unavailable")
        if output_dir==source_root or source_root in output_dir.parents:
            raise ValueError("native output must be outside the source checkout")
        if output_dir==zephyr_workspace or zephyr_workspace in output_dir.parents:
            raise ValueError("native output must be outside the Zephyr workspace")
        west=shutil.which("west")
        renode_test=shutil.which("renode-test")
        if not west or not renode_test:
            raise ValueError("west and renode-test must be installed and selected on PATH")
        vehicle_source=source_root/"simulation"/"vehicle"
        board_source=source_root/"simulation"/"renode"/"nucleo_h743zi.repl"
        if not vehicle_source.is_dir() or not board_source.is_file() or board_source.is_symlink():
            raise ValueError("native scenario or Renode board model is missing")
        if any(path.is_symlink() for path in vehicle_source.rglob("*")):
            raise ValueError("native scenario source contains a symlink")
        if output_dir.exists():
            raise ValueError("native output directory already exists")
        stage("PREPARE_FIXTURE")
        output_dir.mkdir(parents=True,exist_ok=False)
        runner_root=output_dir/"runner"
        vehicle_target=runner_root/"simulation"/"vehicle"
        renode_target=runner_root/"simulation"/"renode"
        shutil.copytree(vehicle_source,vehicle_target)
        renode_target.mkdir(parents=True)
        shutil.copy2(board_source,renode_target/"nucleo_h743zi.repl")
        env=os.environ.copy()
        env["GITHUB_WORKSPACE"]=str(runner_root)
        env["ZEPHYR_BASE"]=str(zephyr_base)
        firmware=vehicle_target/"firmware"
        build_root=runner_root/"build"/"vehicle"
        built={}
        for index,role in enumerate(NATIVE_ROLES):
            stage("BUILD_" + role.upper())
            role_duty=VARIANTS[variant] if role=="body" else VARIANTS["baseline"]
            build_dir=build_root/role
            argv=(west,"build","-p","always","-b","nucleo_h743zi",str(firmware),
                  "-d",str(build_dir),"--",f"-DZARC_ROLE={index}",f"-DZARC_DUTY={role_duty}")
            _run_native_command(argv,zephyr_workspace,env,output_dir/f"build-{role}.log")
            elf=build_dir/"zephyr"/"zephyr.elf"
            if elf.is_symlink() or not elf.is_file() or elf.stat().st_size==0:
                raise ValueError(f"native build did not produce the {role} ELF")
            built[role]={"path":str(elf.relative_to(runner_root)),
                         "sha256":_native_file_sha256(elf)}
        results_dir=runner_root/"build"/"renode-results"
        robot_file=vehicle_target/"vehicle.robot"
        stage("EXECUTE_FIXTURE")
        _run_native_command(
            (renode_test,"--results-dir",str(results_dir),"--variable",
             f"DUTY:{VARIANTS[variant]}",str(robot_file)),
            runner_root,env,output_dir/"renode-test.log")
        stage("VALIDATE_CAPTURE")
        captures_dir=runner_root/"build"/"vehicle-evidence"
        artifact_provider=RenodeArtifactProvider()
        observations={}
        capture_hashes={}
        for run in ("a","b"):
            observations[run]=artifact_provider.observe(captures_dir/run,variant)
            capture_hashes[run]={}
            for role in NATIVE_ROLES:
                capture=captures_dir/run/f"{role}.uart"
                capture_hashes[run][role]=_native_file_sha256(capture)
        replay=compare_replays(observations["a"],observations["b"])
        report={
            "schema":"zarc.native-provider-execution/1",
            "scenario":scenario,
            "provider":self.capability.id,
            "environment":"SIL",
            "time_model":self.capability.time_model,
            "variant":variant,
            "firmware":built,
            "capture_sha256":capture_hashes,
            "observations":observations,
            "replay":replay,
            "logs":["build-sensor.log","build-gateway.log","build-body.log",
                    "build-observer.log","renode-test.log"],
            "limitations":list(self.capability.limitations),
            "acceptance":"NOT RUN"
        }
        report["execution_sha256"]=sha256_object(report)
        stage("RETAIN_REPORT")
        (output_dir/"native-execution.json").write_text(
            json.dumps(report,sort_keys=True,indent=2)+"\n",encoding="utf-8")
        return report


def execute_native(provider, scenario, variant, source_root, zephyr_workspace, output_dir):
    """Run only an explicitly admitted provider through its native control API."""
    capability=getattr(provider,"capability",None)
    runner=getattr(provider,"execute_native",None)
    if (capability is None or not callable(runner) or
        scenario not in capability.supported or capability.environment!="SIL"):
        raise ValueError("provider capability is not admitted for native SIL execution")
    if variant not in VARIANTS:
        raise ValueError("unknown scenario variant")
    return runner(scenario,variant,source_root,zephyr_workspace,output_dir)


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

def observe(provider:SimulationProvider, scenario, variant, captures):
    if scenario not in provider.capability.supported or provider.capability.environment!="SIL":
        raise ValueError("provider capability is not admitted for this fixture")
    return provider.execute(scenario,variant,captures)
