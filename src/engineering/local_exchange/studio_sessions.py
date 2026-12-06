"""Local Studio workflow adapters; delegate execution and observation to existing providers."""
# SPDX-License-Identifier: MIT
from pathlib import Path

from . import studio_project as studio
from engineering.simulation.provider_session import ProviderSession
from engineering.simulation.multi_telemetry import stream
from engineering.simulation.diagnostic_session import DiagnosticSessions
from engineering.simulation import diagnostic_dashboard
from engineering.simulation.twin_viewer import render_viewer, functional_viewer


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


def capture_observations(capture, variant, live, notify=lambda row: None):
    """Show provisional provider rows; return a sealed report only on complete validation."""
    if type(live) is not bool:
        raise ValueError("Capture mode must be explicit")
    rows = []
    for row in stream(Path(capture), variant, live):
        if (row.get("reverse_authority") is not False
                or row.get("quality") != "UNVERIFIED_OBSERVATION"
                or row.get("acceptance") != "NOT RUN" or len(rows) >= 32):
            raise ValueError("Unexpected capture row or inventory")
        rows.append(row)
        notify(row)
    if not rows:
        raise ValueError("No capture observations")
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
    records = scene["extras"]["observations"]
    frames = [{"sequence": index, "signals": [row for row in records
               if row["sequence"] == index]} for index in range(3)]
    page = render_viewer(scene, frames)
    with Path(output).open("x", encoding="utf-8") as file:
        file.write(page)


def scenario_replay(scenario, checks, output):
    """Existing bounded functional scenario and independent host C++ comparison."""
    page, campaign = functional_viewer(studio.read(scenario), studio.read(checks))
    with Path(output).open("x", encoding="utf-8") as file:
        file.write(page)
    return campaign
