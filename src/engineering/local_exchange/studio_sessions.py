"""Local Studio workflow adapters; delegate execution and observation to existing providers."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from pathlib import Path
import platform
import shutil
import sys

from . import studio_project as studio
from . import studio_protocol
from .studio_capture_view import CaptureView, ROLES
from .studio_run_acquisition import RunAcquisition
from engineering.simulation.provider_session import ProviderSession
from engineering.simulation.multi_telemetry import stream
from engineering.simulation.diagnostic_session import DiagnosticSessions
from engineering.simulation import diagnostic_dashboard
from engineering.simulation.twin_viewer import render_viewer, functional_viewer, recorded_frames
from engineering.simulation.interchange import inspect_gltf, MAX_BYTES
from engineering.simulation.twin_assets import to_glb


def functional_session(workspace, revision):
    if (type(workspace) is not dict or set(workspace) != {
            "schema", "source_commit", "configuration", "events"}
            or workspace["schema"] != "zarc.studio-functional-workspace/1"
            or not isinstance(revision, str) or not studio.SHA.fullmatch(revision)
            or workspace["source_commit"] != revision):
        raise ValueError("Functional workspace revision or schema mismatch")
    events = workspace["events"]
    if type(events) is not list or len(events) > 1024:
        raise ValueError("Expected at most 1024 logical events")
    session = ProviderSession()
    session.configure("functional", {"ecus": workspace["configuration"]})
    for event in events:
        if type(event) is not dict or set(event) != {"tick", "ecu", "port", "value"}:
            raise ValueError("Invalid stimulus fields")
        session.schedule(**event)
    return session


def recorded_session(root, capture, variant, pins):
    root = Path(root)
    session = ProviderSession()
    session.configure("recorded", {
        "topology": studio.read(root / "simulation/vehicle/topology-reference.json"),
        "coverage": studio.read(root / "simulation/vehicle/coverage-matrix.json"),
        "capture": Path(capture), "variant": variant,
        "expected_digests": studio.read(pins),
    })
    return session


def capture_observations(capture, variant, live, notify=lambda row: None, *, acquisition=None):
    """Show provisional provider rows; return a sealed report only on complete validation."""
    if type(live) is not bool:
        raise ValueError("Capture mode must be explicit")
    rows = []
    view = CaptureView("LIVE_CAPTURE" if live else "RECORDED_REPLAY", variant)
    if acquisition is not None:
        if not isinstance(acquisition, RunAcquisition):
            raise ValueError("Invalid run acquisition registry")
        initial = acquisition.snapshot()
        if (initial["freshness"] != "OPEN" or initial["observations"]
                or set(initial["sources"]) != set(ROLES)
                or any(initial["sources"][role]["clock_domain"] != role + ".device-uptime"
                       for role in ROLES)):
            raise ValueError("Expected fresh acquisition with exact capture clock domains")
    sequences = {}
    try:
        for row in stream(Path(capture), variant, live):
            if len(rows) >= 32:
                raise ValueError("Unexpected capture inventory")
            view.append(row)
            if acquisition is not None:
                role = row["role"]
                event = row.get("observation")
                source_ns = None if event is None else event["device_uptime_ms"] * 1000000
                sequence = sequences.get(role, 0)
                acquisition.append(role, sequence, source_ns, row)
                sequences[role] = sequence + 1
                if row.get("lifecycle") == "DONE":
                    acquisition.complete_source(role)
            rows.append(deepcopy(row))
            notify(deepcopy(row))
        view.finish(True)
        if acquisition is not None:
            acquisition.finish()
    except Exception:
        if acquisition is not None and acquisition.snapshot()["freshness"] != "HISTORICAL":
            acquisition.fail()
        raise
    return studio.seal({"schema": "zarc.studio-capture/1",
                        "mode": "LIVE_CAPTURE" if live else "RECORDED_REPLAY",
                        "observations": rows, "source_authentication": "NOT VERIFIED",
                        "native_execution": "NOT RUN", "acceptance": "NOT RUN",
                        "reverse_authority": False})


def dashboard(root, capture, variant, pins, policy, principal, role, output):
    root = Path(root)
    policy_data = studio.read(policy)
    if type(policy_data) is not dict or set(policy_data) != {
            "grants", "max_sessions", "idle_ms", "lifetime_ms"}:
        raise ValueError("Invalid trusted local policy fields")
    api = DiagnosticSessions(
        studio.read(root / "simulation/vehicle/topology-reference.json"),
        studio.read(root / "simulation/vehicle/coverage-matrix.json"),
        Path(capture), variant, studio.read(pins), **policy_data)
    envelope = diagnostic_dashboard.build(api, principal, [role])
    diagnostic_dashboard.write(output, envelope, envelope["record_sha256"])
    return envelope


def write_replay(output, scene):
    """Only call with a scene generated from the existing verified twin path."""
    page = render_viewer(scene, recorded_frames(scene))
    with Path(output).open("x", encoding="utf-8") as file:
        file.write(page)


def scenario_replay(scenario, checks, output):
    """Existing bounded functional scenario and independent host C++ comparison."""
    page, campaign = functional_viewer(studio.read(scenario), studio.read(checks))
    with Path(output).open("x", encoding="utf-8") as file:
        file.write(page)
    return campaign


def qemu_batch(project, root, workspace, sdk, binary, output, board):
    p = studio.project(project)
    if studio.git_head(root) != p["source_commit"]:
        raise ValueError("Project revision differs from checkout")
    session = ProviderSession()
    session.configure("qemu-native", {
        "source_root": root, "source_commit": p["source_commit"],
        "zephyr_workspace": workspace, "sdk": sdk, "binary": binary,
        "output": output, "board": board})
    return session.run_batch()


def inspect_asset(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("Select a regular local asset")
    with path.open("rb") as file:
        data = file.read(MAX_BYTES + 1)
    return inspect_gltf(data)


def export_glb(output, scene):
    data = to_glb(scene)
    with Path(output).open("xb") as file:
        file.write(data)


def host_readiness(consumer_protocol_version=None):
    """Path discovery only; not a native toolchain admission or execution test.

    The provider-bridge advertisement is published from the single protocol
    definition in ``studio_protocol`` and is compared with the version the
    consumer states, so a version the provider never received is reported as an
    explicit incompatibility rather than assumed.
    """
    advertisement = studio_protocol.advertise()
    return {"schema": "zarc.studio-host-readiness/1", "os": platform.system(),
            "python": platform.python_version(), "interpreter": sys.executable,
            "tools": {name: shutil.which(name) for name in (
                "git", "west", "cmake", "ninja", "qemu-system-arm", "qemu-system-riscv32", "renode")},
            "protocol_version": advertisement["protocol_version"],
            "protocol_supported": advertisement["protocol_supported"],
            "protocol_compatibility": studio_protocol.negotiate(consumer_protocol_version),
            "toolchain_compatibility": "NOT VERIFIED", "native_execution": "NOT RUN",
            "acceptance": "NOT RUN"}


def provider_coordinator():
    """Create an independent multi-provider controller for a local Studio owner."""
    from engineering.simulation.provider_coordinator import ProviderCoordinator
    return ProviderCoordinator()


def synchronized_replay(root, expected_commit, expected_digest):
    """Verify retained synchronized evidence, not live cross-provider execution."""
    from engineering.simulation.synchronized_campaign import verify
    return verify(root, expected_commit, expected_digest)


def logical_graph(graph, participants, *, transport=None):
    """Existing logical grant master; participants must be locally provisioned."""
    from engineering.simulation.cosim_master import GraphMaster
    return GraphMaster(graph, participants, transport=transport)


def native_replay(first, second):
    """Execute two separately retained fixture batches and compare logical evidence."""
    from engineering.simulation.provider_coordinator import verify_native_replay
    return verify_native_replay(first, second)


def logical_replay(config, events):
    from engineering.simulation.provider_coordinator import verify_logical_replay
    return verify_logical_replay(config, events)


def combined_native_campaign(config):
    """Run the existing native three-provider scalar exchange and logical replay."""
    from engineering.simulation.combined_native_campaign import run
    return run(config)
