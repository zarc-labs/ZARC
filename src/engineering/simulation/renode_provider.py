"""Renode recorded and native providers: fixture build, execution and replay comparison.

These providers were filed under `engineering.services.planner`, which forced a reciprocal
package import (`services` -> `simulation` for the provider machinery the classes consume,
`simulation` -> `services` for the classes themselves). `engineering.simulation.provider_session`
worked around that with a function-level import. The provider family now lives with the rest of
the provider family, beside `qemu_provider.py`, and the bounded native-step runner stays in
`engineering.services.planner` as an imported seam.
"""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import hashlib
import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from engineering.local_exchange.serialization import sha256_object
from engineering.services.planner import run_native_command

from .native_progress import stage
from .provider import RenodeArtifactProvider, compare_replays, VARIANTS

NATIVE_ROLES = ("sensor", "gateway", "body", "observer")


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


def _native_file_sha256(path):
    digest=hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024*1024),b""):
            digest.update(chunk)
    return digest.hexdigest()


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
            run_native_command(argv,zephyr_workspace,env,output_dir/f"build-{role}.log")
            elf=build_dir/"zephyr"/"zephyr.elf"
            if elf.is_symlink() or not elf.is_file() or elf.stat().st_size==0:
                raise ValueError(f"native build did not produce the {role} ELF")
            built[role]={"path":str(elf.relative_to(runner_root)),
                         "sha256":_native_file_sha256(elf)}
        results_dir=runner_root/"build"/"renode-results"
        robot_file=vehicle_target/"vehicle.robot"
        stage("EXECUTE_FIXTURE")
        run_native_command(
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
                digest = _native_file_sha256(capture)
                if digest != observations[run]["nodes"][role]["sha256"]:
                    raise ValueError(f"capture changed after observation: {run}/{role}")
                capture_hashes[run][role]=digest
        for role, identity in built.items():
            elf = runner_root / identity["path"]
            if _native_file_sha256(elf) != identity["sha256"]:
                raise ValueError(f"firmware changed after build: {role}")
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


def observe(provider:SimulationProvider, scenario, variant, captures):
    if scenario not in provider.capability.supported or provider.capability.environment!="SIL":
        raise ValueError("provider capability is not admitted for this fixture")
    return provider.execute(scenario,variant,captures)
