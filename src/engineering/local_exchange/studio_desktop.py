"""Local interactive Engineering Studio; no hosted service or real vehicle access."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import queue
import threading
import webbrowser

from . import studio_project as studio
from . import studio_sessions as sessions
from .studio_capture_view import CaptureView
from .studio_review import (dependency_view, trace_view, recipient_campaign_view,
                            verify_recipient_campaign)
from . import studio_recording as recordings
from . import studio_native_recording as native_recordings
from . import studio_mdf_peer as mdf_peer
from .engineering_studio import build_preview
from .serialization import canonical_bytes
from .one_to_many import FIXTURES, PROFILES, verify_record
from engineering.simulation.virtual_lab import FunctionalVehicleLab, LIMITS
from engineering.simulation.diagnostic_session import DiagnosticSessions
from engineering.simulation.vehicle_presentation import presentation, render
from engineering.simulation.vehicle_scene import make_scene
from engineering.simulation.topology import validate_topology
from engineering.simulation.ecu_resources import measure_bundle
from engineering.simulation.qemu_provider import BOARDS
from engineering.simulation.studio_motion_cosim import PLAN_SCHEMA, STEP_MS, run_motion

ROLES = ("sensor", "gateway", "body", "observer")
VARIANTS = ("baseline", "revised")
RUNS = ("first", "second")


def functional_run(configuration, events):
    """Run bounded logical stimuli, not firmware or physical behavior."""
    if type(events) is not list or len(events) > 1024:
        raise ValueError("Expected at most 1024 logical events")
    lab = FunctionalVehicleLab()
    lab.configure(configuration)
    for event in events:
        if type(event) is not dict or set(event) != {"tick", "ecu", "port", "value"}:
            raise ValueError("Invalid stimulus fields")
        lab.schedule(event["tick"], event["ecu"], event["port"], event["value"])
    lab.start()
    rows = []
    while lab.observe()["pending"]:
        item = lab.step()
        rows.append({"tick": item["observation"]["tick"], "applied": item["applied"]})
    final = lab.stop()
    # Copy the caller-owned input before sealing and retain no per-step full snapshots.
    configuration = json.loads(canonical_bytes(configuration))
    return studio.seal({"schema": "zarc.studio-functional/1", "configuration": configuration,
                        "events": rows, "final": final, "native_execution": "NOT RUN",
                        "acceptance": "NOT RUN", "conformance": "C0"})


def motion_view(project, target_m_s, steering_rad, grade_rad, steps):
    """Bind the host-only motion evidence to a validated local project revision."""
    p = studio.project(project)
    if type(steps) is not int or not 1 <= steps <= 1000:
        raise ValueError("Expected 1–1000 motion steps")
    command = {"target_m_s": target_m_s, "steering_rad": steering_rad, "grade_rad": grade_rad}
    result = run_motion({"schema": PLAN_SCHEMA, "commands": [command] * steps})
    return studio.seal({"schema": "zarc.studio-motion-view/1", "source_commit": p["source_commit"],
                        "motion": result, "native_execution": "NOT RUN",
                        "acceptance": "NOT RUN", "conformance": "C0"})


def native_topology_view(project, root):
    p = studio.project(project)
    root = Path(root)
    if studio.git_head(root) != p["source_commit"]:
        raise ValueError("Project revision differs from checkout")
    topology = studio.read(root / "simulation/vehicle/topology-reference.json")
    coverage = studio.read(root / "simulation/vehicle/coverage-matrix.json")
    result = validate_topology(topology, coverage)
    return studio.seal({"schema": "zarc.studio-native-topology/1", "source_commit": p["source_commit"],
                        "topology": topology, "coverage": coverage, "configuration_check": result,
                        "native_execution": "NOT RUN", "acceptance": "NOT RUN", "conformance": "C0"})


def static_resource_view(project, bundle, pin):
    p = studio.project(project)
    if type(pin) is not str or not studio.HASH.fullmatch(pin):
        raise ValueError("Invalid manifest pin")
    return measure_bundle(Path(bundle), pin, p["source_commit"])


def functional_workspace(value, revision):
    """Validate a saved logical workspace using the same functional engine."""
    if type(value) is not dict or set(value) != {"schema", "source_commit", "configuration", "events"}:
        raise ValueError("Invalid functional workspace fields")
    if (value["schema"] != "zarc.studio-functional-workspace/1"
            or type(revision) is not str or not studio.SHA.fullmatch(revision)
            or value["source_commit"] != revision):
        raise ValueError("Functional workspace revision or schema mismatch")
    functional_run(value["configuration"], value["events"])
    return json.loads(canonical_bytes(value))


def diagnostic_view(root, capture, variant, pins, policy, principal, role, journal_directory=None):
    """Trusted local caller selects a pre-existing policy and digest pins."""
    policy_data = studio.read(policy)
    if type(policy_data) is not dict or set(policy_data) != {
            "grants", "max_sessions", "idle_ms", "lifetime_ms"}:
        raise ValueError("Invalid trusted local policy fields")
    root = Path(root)
    from engineering.simulation.studio_diagnostic_journal import DiagnosticJournal
    journal = DiagnosticJournal(journal_directory) if journal_directory else None
    api = DiagnosticSessions(
        studio.read(root / "simulation/vehicle/topology-reference.json"),
        studio.read(root / "simulation/vehicle/coverage-matrix.json"),
        Path(capture), variant, studio.read(pins), journal=journal, **policy_data)
    token = api.open(principal, role)
    try:
        for operation in ("catalog", "inventory", "observations", "events", "availability"):
            api.request(principal, token, operation)
        return api.request(principal, token, "export")
    finally:
        api.close(principal, token)


def twin_view(project, bundle, pin, variant, run):
    """Use the existing independent-of-UI evidence checker before projection."""
    p = studio.project(project)
    if type(pin) is not str or not studio.HASH.fullmatch(pin) or variant not in VARIANTS or run not in RUNS:
        raise ValueError("Invalid twin selection or manifest pin")
    data = presentation(Path(bundle), pin)
    if data["source_commit"] != p["source_commit"]:
        raise ValueError("Twin evidence belongs to a different project revision")
    return data, make_scene(data, variant, run)


EXCHANGE_MAX_REPEATS = 10


def exchange_view(repeats):
    """Expose the existing synthetic overview only, not internal recipient packages."""
    if type(repeats) is not int or not 1 <= repeats <= EXCHANGE_MAX_REPEATS:
        raise ValueError(f"Select 1–{EXCHANGE_MAX_REPEATS} synthetic repetitions")
    result = build_preview(FIXTURES / "supplier-workspace", PROFILES,
                           FIXTURES / "cases" / "H0-03.json", repeats)
    overview = result["overview"]
    if not verify_record(overview):
        raise ValueError("Invalid exchange overview digest")
    record = overview["record"]
    if (record.get("scope") != "SYNTHETIC_HOST_LOCAL_LOOPBACK"
            or record.get("acceptance") != "NOT RUN" or record.get("conformance") != "C0"
            or record.get("reuse_authorized") is not False):
        raise ValueError("Invalid exchange scope")
    return overview


def write_new(path, value):
    data = canonical_bytes(value) + b"\n"
    with Path(path).open("xb") as stream:
        stream.write(data)


def export_twin(folder, data, scene):
    folder = Path(folder)
    page = render(data)
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    write_new(folder / "presentation.json", data)
    write_new(folder / "scene.gltf", scene)
    with (folder / "index.html").open("x", encoding="utf-8") as file:
        file.write(page)
    return folder / "index.html"


class Desktop:
    def __init__(self, window, root):
        import tkinter as tk
        from tkinter import ttk, filedialog, messagebox
        self.tk, self.ttk, self.dialog, self.message = tk, ttk, filedialog, messagebox
        self.window, self.root = window, Path(root)
        self.head = studio.git_head(root)
        self.pending = queue.Queue()
        self.progress = queue.Queue()
        self.session = None
        self.providers = sessions.provider_coordinator()
        self.active_provider = None
        self.demo = None
        self.demo_previous = None
        self.capture_view = None
        self.capture_active = False
        self.busy = False
        self.progress_error = None
        self.last = None
        window.title("ZARC Engineering Studio — local virtual development")
        window.geometry("1050x780")
        window.protocol("WM_DELETE_WINDOW", self.close)
        ttk.Label(window, text="Local Engineering Studio | Acceptance NOT RUN | C0").pack(pady=8)
        self.status = tk.StringVar(value="Ready — no native execution performed")
        ttk.Label(window, textvariable=self.status, wraplength=950).pack(fill="x", padx=12)
        tabs = ttk.Notebook(window)
        tabs.pack(fill="both", expand=True, padx=10, pady=8)
        self.architecture_tab = self.tab(tabs, "Architecture")
        self.project_tab = self.tab(tabs, "Project")
        self.demo_tab = self.tab(tabs, "Native vehicle demo")
        self.functional_tab = self.tab(tabs, "Functional ECU lab")
        self.session_tab = self.tab(tabs, "Simulator sessions")
        self.recording_tab = self.tab(tabs, "Recordings")
        self.native_recording_tab = self.tab(tabs, "Native recordings")
        self.provider_tab = self.tab(tabs, "Provider coordination")
        self.scenario_tab = self.tab(tabs, "Scenario")
        self.tools_tab = self.tab(tabs, "Local tools")
        self.diagnostic_tab = self.tab(tabs, "Recorded diagnostics")
        self.twin_tab = self.tab(tabs, "Recorded digital twin")
        self.exchange_tab = self.tab(tabs, "Supplier exchange")
        self.trace_tab = self.tab(tabs, "Requirements trace")
        results = self.tab(tabs, "Evidence")
        self.results = tk.Text(results, wrap="word", state="disabled")
        scroll = ttk.Scrollbar(results, command=self.results.yview)
        self.results.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.results.pack(fill="both", expand=True)
        self.button(results, "Export displayed JSON (new file)", self.save_evidence)
        self.tabs = tabs
        self.results_tab = results
        self.make_architecture()
        self.make_project()
        self.make_demo()
        self.make_functional()
        self.make_sessions()
        self.make_recordings()
        self.make_native_recording()
        self.make_providers()
        self.make_scenario()
        self.make_tools()
        self.make_diagnostic()
        self.make_twin()
        self.make_exchange()
        self.make_trace()
        self.tabs.select(self.architecture_tab)

    def tab(self, tabs, label):
        frame = self.ttk.Frame(tabs, padding=10)
        tabs.add(frame, text=label)
        return frame

    def button(self, parent, label, action):
        button = self.ttk.Button(parent, text=label, command=lambda: self.guard(action))
        button.pack(anchor="w", pady=3)
        return button

    def field(self, parent, label, initial="", options=None, picker=None):
        row = self.ttk.Frame(parent)
        row.pack(fill="x", pady=3)
        self.ttk.Label(row, text=label, width=25).pack(side="left")
        variable = self.tk.StringVar(value=initial)
        if options is None:
            widget = self.ttk.Entry(row, textvariable=variable)
        else:
            widget = self.ttk.Combobox(row, textvariable=variable, values=options, state="readonly")
        widget.pack(side="left", fill="x", expand=True)
        if picker:
            def choose():
                value = self.dialog.askdirectory() if picker == "dir" else self.dialog.askopenfilename()
                if value:
                    variable.set(value)
            self.ttk.Button(row, text="Browse", command=choose).pack(side="left")
        return variable

    def guard(self, action):
        if self.busy:
            self.message.showinfo("Studio", "A local operation is already running.")
            return
        try:
            action()
        except Exception as error:
            self.status.set("Refused or failed — no new passing evidence")
            self.message.showerror("Studio", str(error))

    def clear_displayed_evidence(self):
        self.last = None
        self.results.configure(state="normal")
        self.results.delete("1.0", "end")
        self.results.configure(state="disabled")

    def background(self, task):
        self.clear_displayed_evidence()
        self.progress_error = None
        self.busy = True
        self.status.set("Local operation running — wait for actual results")
        def worker():
            try:
                self.pending.put((True, task()))
            except Exception as error:
                self.pending.put((False, str(error)))
        threading.Thread(target=worker, daemon=False).start()
        self.window.after(100, self.poll)

    def drain_progress(self):
        changed = False
        while True:
            try:
                row = self.progress.get_nowait()
            except queue.Empty:
                break
            if self.progress_error is not None:
                continue
            try:
                if self.capture_view is not None:
                    self.capture_view.append(row)
                    changed = True
                self.status.set("Provisional capture: " + str(row.get("role")) + " | "
                                + str(row.get("lifecycle") or "observation") + " | UNVERIFIED")
                self.results.configure(state="normal")
                self.results.insert("end", json.dumps(row, ensure_ascii=True, allow_nan=False) + "\n")
                self.results.see("end")
            except Exception as error:
                self.progress_error = str(error)
            finally:
                self.results.configure(state="disabled")
        if changed:
            try:
                self.draw_architecture()
            except Exception as error:
                self.progress_error = str(error)

    def poll(self):
        self.drain_progress()
        if self.active_provider is not None:
            try:
                self.update_provider_progress()
            except Exception as error:
                self.progress_error = str(error)
        try:
            ok, value = self.pending.get_nowait()
        except queue.Empty:
            self.window.after(100, self.poll)
            return
        self.drain_progress()
        self.busy = False
        self.active_provider = None
        capture = self.capture_active
        if self.progress_error is not None:
            ok, value = False, "Observation projection failed: " + self.progress_error
        if capture:
            self.capture_active = False
            try:
                self.capture_view.finish(ok)
                self.draw_architecture()
            except Exception as error:
                ok, value = False, str(error)
        if ok:
            try:
                self.display(value, select=not capture)
                return
            except Exception as error:
                value = str(error)
        self.clear_displayed_evidence()
        self.status.set("Refused or failed — no new passing evidence")
        self.message.showerror("Studio", value)

    def display(self, value, select=True):
        snapshot = json.loads(canonical_bytes(value))
        rendered = json.dumps(snapshot, indent=2, ensure_ascii=True, allow_nan=False)
        record = snapshot.get("record", snapshot)
        status = ("Result: " + str(record.get("native_execution", "RECORDED / LOCAL"))
                  + " | Acceptance NOT RUN")
        self.results.configure(state="normal")
        self.results.delete("1.0", "end")
        self.results.insert("1.0", rendered)
        self.results.configure(state="disabled")
        self.last = snapshot
        if select:
            self.tabs.select(self.results_tab)
        self.status.set(status)

    def save_evidence(self):
        if self.last is None:
            raise ValueError("No displayed evidence")
        filename = self.dialog.asksaveasfilename(defaultextension=".json")
        if filename:
            write_new(filename, self.last)

    def make_architecture(self):
        frame = self.architecture_tab
        self.button(frame, "Edit native topology and firmware allocations", self.open_topology_editor)
        self.architecture_status = self.tk.StringVar(value="Loading reference architecture...")
        self.ttk.Label(frame, textvariable=self.architecture_status, wraplength=850).pack(anchor="w")
        self.capture_topology = None
        try:
            topology = studio.read(self.root / "simulation/vehicle/topology-reference.json")
            coverage = studio.read(self.root / "simulation/vehicle/coverage-matrix.json")
            validate_topology(topology, coverage)
            self.capture_topology = topology
        except (ValueError, OSError) as error:
            self.architecture_status.set("Architecture unavailable: " + str(error))
        self.architecture_canvas = self.tk.Canvas(frame, height=230, background="#17283c",
                                                  highlightthickness=0)
        self.architecture_canvas.pack(fill="both", expand=True)
        self.architecture_canvas.bind("<Configure>", lambda event: self.draw_architecture())
        self.yaw = self.tk.DoubleVar(value=35)
        self.ttk.Label(frame, text="Architecture rotation (schematic)").pack(anchor="w")
        self.ttk.Scale(frame, from_=-180, to=180, variable=self.yaw,
                       command=lambda value: self.draw_architecture()).pack(fill="x")
        cols = ("role", "state", "sequence", "uptime", "button", "duty")
        self.capture_table = self.ttk.Treeview(frame, columns=cols, show="headings", height=4)
        for key, title in zip(cols, ("ECU", "Lifecycle", "Sequence", "ECU uptime (ms)", "Button", "PWM command (%)")):
            self.capture_table.heading(key, text=title)
            self.capture_table.column(key, width=120, anchor="center")
        self.capture_table.pack(fill="x")
        self.capture_role = self.field(frame, "Per-ECU signal chart", ROLES[2], ROLES)
        self.capture_role.trace_add("write", lambda *_: self.draw_architecture())
        self.capture_signal = self.field(frame, "Signals", "Both", ("Both", "PWM command", "Button"))
        self.capture_signal.trace_add("write", lambda *_: self.draw_architecture())
        self.capture_chart = self.tk.Canvas(frame, height=125, background="#17283c", highlightthickness=0)
        self.capture_chart.pack(fill="x")
        self.capture_chart.bind("<Configure>", lambda event: self.draw_architecture())
        self.ttk.Label(frame, text="Schematic placement; per-role device clocks; no physical timing or raw bus frame claim.",
                       wraplength=850).pack(anchor="w")
        self.draw_architecture()

    def open_topology_editor(self):
        from tkinter import simpledialog
        from engineering.simulation.studio_topology_editor import TopologyEditor
        from engineering.simulation.studio_topology_window import TopologyWindow
        topology_path = self.dialog.askopenfilename(title="Select native topology JSON")
        if not topology_path:
            return
        catalog_path = self.dialog.askopenfilename(title="Select trusted firmware profile catalog JSON")
        if not catalog_path:
            return
        catalog_pin = simpledialog.askstring("Catalog identity", "Expected catalog SHA-256:")
        if catalog_pin is None:
            return
        topology_pin = simpledialog.askstring("Topology identity", "Expected topology SHA-256:")
        if topology_pin is None:
            return
        catalog = studio.read(catalog_path)
        editor = TopologyEditor(studio.read(topology_path), catalog,
                                expected_topology_sha256=topology_pin,
                                expected_catalog_sha256=catalog_pin)
        window = self.tk.Toplevel(self.architecture_tab)
        TopologyWindow(window, editor, catalog)

    def draw_architecture(self):
        if not hasattr(self, "capture_chart") or not hasattr(self, "capture_table"):
            return
        canvas = self.architecture_canvas
        canvas.delete("all")
        chart = self.capture_chart
        chart.delete("all")
        for item in self.capture_table.get_children():
            self.capture_table.delete(item)
        if self.capture_topology is None:
            canvas.create_text(15, 25, anchor="w", fill="white", text="Validated architecture unavailable")
            return
        snapshot = self.capture_view.snapshot() if self.capture_view is not None else None
        nodes = snapshot["nodes"] if snapshot else {}
        freshness = snapshot["freshness"] if snapshot else "NOT RUN"
        self.architecture_status.set("Validated native CAN FD fixture | " + freshness
            + " | " + (snapshot["mode"] if snapshot else "no capture")
            + " | unverified provenance; acceptance NOT RUN")
        width, height = max(canvas.winfo_width(), 280), max(canvas.winfo_height(), 180)
        angle = math.radians(self.yaw.get())
        co, si = math.cos(angle), math.sin(angle)
        scale = min(width / 7, height / 3.6)
        def project(x, y, z):
            return (width / 2 + scale * (x * co - z * si),
                    height / 2 + scale * ((x * si + z * co) * .43 - y))
        locations = dict(zip(ROLES, ((-1.6, 0, -1), (1.6, 0, -1), (-1.6, 0, 1), (1.6, 0, 1))))
        bus = project(0, 0, 0)
        for role in self.capture_topology["networks"][0]["members"]:
            canvas.create_line(*bus, *project(*locations[role]), fill="#52c2c2", width=3)
        canvas.create_oval(bus[0]-7, bus[1]-7, bus[0]+7, bus[1]+7, fill="#52c2c2", outline="")
        canvas.create_text(bus[0], bus[1]-14, fill="white", text="CAN FD")
        order = sorted(ROLES, key=lambda role: locations[role][0]*si+locations[role][2]*co)
        for role in order:
            x, _, z = locations[role]
            node = nodes.get(role, {"lifecycle": "UNAVAILABLE", "observations": []})
            observations = node["observations"]
            event = observations[-1] if observations else None
            color = "#52677e"
            if freshness == "PROVISIONAL" and event is not None:
                color = "#edae49" if role == "body" and event["duty"] else "#427d9e"
            bottom = [project(x+dx, 0, z+dz) for dx,dz in ((-.4,-.3),(.4,-.3),(.4,.3),(-.4,.3))]
            top = [project(x+dx, .5, z+dz) for dx,dz in ((-.4,-.3),(.4,-.3),(.4,.3),(-.4,.3))]
            for i in range(4):
                face = [bottom[i], bottom[(i+1)%4], top[(i+1)%4], top[i]]
                canvas.create_polygon(*[v for point in face for v in point], fill=color, outline="#a7bed6")
            canvas.create_polygon(*[v for point in top for v in point], fill=color, outline="#d0e3f5")
            tx, ty = project(x, .75, z)
            canvas.create_text(tx, ty, text=role.upper(), fill="white")
        for role in ROLES:
            node = nodes.get(role, {"lifecycle": "UNAVAILABLE", "observations": []})
            event = node["observations"][-1] if node["observations"] else {}
            self.capture_table.insert("", "end", values=(role, node["lifecycle"],
                event.get("sequence", "—"), event.get("device_uptime_ms", "—"),
                event.get("button", "—"), event.get("duty", "—")))
        role = self.capture_role.get()
        selection = self.capture_signal.get()
        selected = {"Both": ("duty", "button"), "PWM command": ("duty",),
                    "Button": ("button",)}.get(selection, ("duty", "button"))
        chart.create_text(12, 12, anchor="w", fill="white", text=role + " | " + selection + " | " + freshness)
        if self.capture_view is None:
            chart.create_text(12, 40, anchor="w", fill="white", text="No observations")
            return
        projection = self.capture_view.signal_series(role, selected)
        series = projection["series"]
        if not series[0]["points"]:
            chart.create_text(12, 40, anchor="w", fill="white", text="No observations")
            return
        cw, ch = max(chart.winfo_width(), 280), max(chart.winfo_height(), 100)
        t0 = series[0]["points"][0]["device_uptime_ms"]
        t1 = series[0]["points"][-1]["device_uptime_ms"]
        for index, item in enumerate(series):
            name, samples = item["signal"], item["points"]
            color = "#74d9d4" if name == "duty" else "#edae49"
            # Separate lanes when both are selected; use the same local uptime axis.
            lane_height = (ch - 48) / len(series)
            bottom = 25 + (index + 1) * lane_height
            top = bottom - lane_height + 12
            points = []
            for sample in samples:
                x = 70 + (sample["device_uptime_ms"] - t0) / max(1, t1 - t0) * (cw - 105)
                fraction = sample["value"] / 100 if name == "duty" else int(sample["value"])
                y = bottom - fraction * (bottom - top)
                points.append((x, y))
            chart.create_text(12, (top + bottom) / 2, anchor="w", fill=color,
                              text="PWM %" if name == "duty" else "Button")
            if len(points) > 1:
                if name == "button":
                    for (x0, y0), (x1, y1) in zip(points, points[1:]):
                        chart.create_line(x0, y0, x1, y0, x1, y1, fill=color, width=2)
                else:
                    chart.create_line(*[v for point in points for v in point], fill=color, width=2)
            for (x, y), sample in zip(points, samples):
                chart.create_oval(x-3, y-3, x+3, y+3, fill=color, outline="")
                label = str(sample["value"]) + "%" if name == "duty" else str(int(sample["value"]))
                chart.create_text(x, y-8, fill="white", text=label)
        chart.create_text(12, ch-10, anchor="w", fill="white",
                          text=str(t0)+"–"+str(t1)+" ms, this ECU only")

    def make_project(self):
        # The native case catalog lives under `simulation/`, which the wheel does
        # not ship, so it is read at call time exactly as `studio_project` does;
        # a body-level import would make this shipped module unloadable from an
        # installed distribution (tests/test_distribution_packaging.py
        # InstalledImportClosureTests).
        from simulation.renode.lab import CASES
        frame = self.project_tab
        self.name = self.field(frame, "Project name", "Vehicle lab")
        self.timeout = self.field(frame, "Command timeout (seconds)", "1800")
        self.ttk.Label(frame, text="Checkout revision: " + self.head).pack(anchor="w")
        self.ttk.Label(frame, text="Choose native lab cases (fixed fixture catalog)").pack(anchor="w")
        self.cases = self.tk.Listbox(frame, selectmode="multiple", exportselection=False, height=6)
        for case in CASES:
            self.cases.insert("end", case)
        self.cases.selection_set(0)
        self.cases.pack(fill="x")
        row = self.ttk.Frame(frame)
        row.pack(fill="x")
        for label, fn in (("New project", self.new_project), ("Open project", self.open_project),
                          ("Save project as new file", self.save_project),
                          ("Plan", lambda: self.display(studio.plan(self.current_project())))):
            self.ttk.Button(row, text=label, command=lambda f=fn: self.guard(f)).pack(side="left", padx=4)
        self.workspace = self.field(frame, "Zephyr workspace", picker="dir")
        self.renode = self.field(frame, "Renode distribution", picker="dir")
        self.sdk = self.field(frame, "Zephyr SDK", picker="dir")
        self.output = self.field(frame, "New native output directory")
        self.button(frame, "Inspect reference ECU topology and capabilities", self.run_topology)
        self.button(frame, "Run selected native cases", self.run_native)
        self.button(frame, "Inspect existing native output", self.inspect_native)

    def current_project(self):
        if studio.git_head(self.root) != self.head:
            raise ValueError("Checkout revision changed; restart Studio")
        return studio.project({"schema": studio.SCHEMA, "name": self.name.get(),
                               "source_commit": self.head, "timeout": int(self.timeout.get()),
                               "cases": [self.cases.get(i) for i in self.cases.curselection()]})

    def reset_project_context(self):
        if self.busy:
            raise ValueError("Finish or cancel the current operation before switching projects")
        # Close native processes before discarding their identity and controls.
        self.providers.close()
        if self.demo is not None:
            self.demo.close_viewer()
        if self.session is not None and self.session.observe()["state"] == "RUNNING":
            self.session.stop()
        self.providers = sessions.provider_coordinator()
        self.session = self.demo = self.demo_previous = self.active_provider = None
        self.capture_view = None
        self.capture_active = False
        self.progress_error = None
        self.progress = queue.Queue()
        self.pending = queue.Queue()
        self.clear_displayed_evidence()
        # Toolchain paths remain machine-local preferences, not project evidence.
        for field in ("output", "demo_output", "demo_scenario", "demo_project", "session_capture",
                      "session_pins", "rec_first", "rec_second", "rec_source", "rec_domain",
                      "rec_signal", "rec_search", "rec_start", "rec_end", "rec_mdf_folder",
                      "p01_rec_directory", "p01_rec_guest", "peer_recording", "peer_folder",
                      "provider_config", "replay_config", "sync_root", "sync_digest", "combined_config",
                      "scenario_file", "check_file", "scenario_output", "qemu_output", "capture",
                      "pins", "policy", "principal", "dashboard_output", "bundle", "pin", "twin_output",
                      "baseline_dependencies", "active_dependencies", "dependency_checks",
                      "recipient_campaign_file", "recipient_report_file", "recipient_report_pin"):
            getattr(self, field).set("")
        self.motion_target.set("4")
        self.motion_steering.set("0")
        self.motion_grade.set("0")
        self.motion_steps.set("200")
        self.clear_motion_view()
        self.demo_timeout.set("900")
        self.provider_id.set("session-1")
        self.provider_args.set("{}")
        self.rec_offset.set("0")
        self.session_state.set("No session configured")
        self.provider_status.set("No active native batch")
        self.demo_url.set("No observation viewer")
        for widget, value in ((self.configuration, [{"id": "body", "isa": "arm",
                            "memory_bytes": 65536, "peripherals": {"lamp": "gpio"}}]),
                              (self.events, [{"tick": 1, "ecu": "body", "port": "lamp", "value": 1}])):
            widget.delete("1.0", "end")
            widget.insert("1.0", json.dumps(value, indent=2))
        self.draw_architecture()

    def new_project(self):
        if not self.message.askyesno("New project", "Reset editor fields? Unsaved edits will be lost."):
            return
        self.reset_project_context()
        self.name.set("Vehicle lab")
        self.timeout.set("1800")
        self.cases.selection_clear(0, "end")
        self.cases.selection_set(0)
        self.output.set("")
        self.status.set("New project — native execution NOT RUN")

    def open_project(self):
        # Case catalog read at call time; see `make_project` for why.
        from simulation.renode.lab import CASES
        filename = self.dialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if not filename:
            return
        p = studio.project(studio.read(filename))
        if p["source_commit"] != self.head:
            raise ValueError("Project revision differs from checkout")
        # Catalog order is explicit; do not silently reorder imported plans.
        ordered = [case for case in CASES if case in p["cases"]]
        if ordered != p["cases"]:
            raise ValueError("Desktop supports projects in catalog order; use CLI for custom order")
        self.reset_project_context()
        self.name.set(p["name"])
        self.timeout.set(str(p["timeout"]))
        self.cases.selection_clear(0, "end")
        for i, case in enumerate(CASES):
            if case in p["cases"]:
                self.cases.selection_set(i)

    def save_project(self):
        p = self.current_project()
        filename = self.dialog.asksaveasfilename(defaultextension=".json")
        if filename:
            write_new(filename, p)

    def required(self, *variables):
        values = [variable.get().strip() for variable in variables]
        if not all(values):
            raise ValueError("Fill all required local paths and selections")
        return values

    def run_native(self):
        p = self.current_project()
        output, workspace, renode, sdk = self.required(self.output, self.workspace, self.renode, self.sdk)
        if self.message.askyesno("Native SIL", "Run selected local native builds and tests? No physical target."):
            self.background(lambda: studio.execute(p, self.root, output, workspace, renode, sdk))

    def run_topology(self):
        p = self.current_project()
        self.background(lambda: native_topology_view(p, self.root))

    def inspect_native(self):
        p = self.current_project()
        output, = self.required(self.output)
        self.background(lambda: studio.verify_native(p, output, self.root))

    def make_demo(self):
        frame = self.demo_tab
        self.ttk.Label(frame, text="Selected five-node P01 native vehicle: CAN FD/Ethernet followed by "
                       "thermal feedback. Requires an already provisioned isolated Linux runner, "
                       "matching native builds and noninteractive network permissions. No physical "
                       "hardware or shared emulator clock. Acceptance NOT RUN.", wraplength=850).pack(anchor="w")
        self.demo_output = self.field(frame, "New output directory outside checkout")
        self.demo_timeout = self.field(frame, "Campaign timeout (seconds)", "900")
        self.demo_scenario = self.field(frame, "Optional demand scenario JSON", picker="file")
        self.demo_project = self.field(frame, "Optional native vehicle project JSON", picker="file")
        self.button(frame, "Save new native vehicle project", self.save_demo_project)
        self.button(frame, "Inspect selected native vehicle project", self.inspect_demo_project)
        self.demo_url = self.tk.StringVar(value="No observation viewer")
        self.ttk.Label(frame, textvariable=self.demo_url, wraplength=850).pack(anchor="w")
        self.button(frame, "Start fresh native vehicle demonstration", self.start_demo)
        self.ttk.Button(frame, text="Open read-only 3D viewer",
                        command=self.open_demo_view).pack(anchor="w", pady=3)
        self.ttk.Button(frame, text="Cancel native demonstration",
                        command=self.cancel_demo).pack(anchor="w", pady=3)
        self.button(frame, "Compare last two completed native runs", self.compare_demo)
        self.button(frame, "Record completed native run signals", self.record_demo_signals)

    def save_demo_project(self):
        from engineering.simulation.p01_project import create
        p = self.current_project()
        value = create(self.root, self.head, p["name"], self.demo_scenario.get().strip() or None)
        filename = self.dialog.asksaveasfilename(defaultextension=".json")
        if filename:
            write_new(filename, value)
            self.demo_project.set(filename)
            self.demo_scenario.set("")

    def inspect_demo_project(self):
        from engineering.simulation.p01_project import read
        self.current_project()
        filename, = self.required(self.demo_project)
        self.display(read(filename, self.root, self.head))

    def start_demo(self):
        from engineering.simulation.p01_demo import P01Demo
        self.current_project()
        output, = self.required(self.demo_output)
        candidate = P01Demo(self.root, self.head, output, int(self.demo_timeout.get()),
                            scenario=self.demo_scenario.get().strip() or None,
                            project=self.demo_project.get().strip() or None)
        if not self.message.askyesno("Native P01 SIL",
                                    "Run selected five-node native fixtures in the isolated local runner?"):
            return
        if self.demo is not None:
            self.demo_previous = self.demo.report()
            self.demo.close_viewer()
        self.demo = candidate
        self.demo_url.set("Open read-only 3D viewer to observe this run")
        self.background(candidate.run)

    def open_demo_view(self):
        try:
            if self.demo is None:
                raise ValueError("Start a native vehicle demo first")
            url = self.demo.viewer_url()
            self.demo_url.set(url)
            webbrowser.open(url)
        except Exception as error:
            self.message.showerror("Native P01 viewer", str(error))

    def cancel_demo(self):
        if self.demo is None or self.demo.report() is not None:
            self.message.showinfo("Native P01", "No active native demonstration")
        elif self.message.askyesno("Native P01", "Cancel the active native demonstration?"):
            self.demo.cancel()
            self.status.set("Native cancellation requested; awaiting process cleanup")

    def compare_demo(self):
        from engineering.simulation.p01_demo import compare
        if self.demo is None or self.demo_previous is None:
            raise ValueError("Two completed native demonstrations are required")
        self.display(compare(self.demo_previous, self.demo.report()))

    def record_demo_signals(self):
        from . import studio_native_recording as native
        self.current_project()
        report = self.demo.report() if self.demo is not None else None
        if report is None or report.get("state") != "COMPLETED":
            raise ValueError("A completed native vehicle run is required")
        filename = self.dialog.asksaveasfilename(defaultextension=".jsonl")
        if filename:
            self.rec_first.set(filename)
            self.background(lambda: recordings.record(filename, [native.completed_run(report)], self.head,
                                              revision_state="MEASURED"))

    def make_functional(self):
        frame = self.functional_tab
        self.ttk.Label(frame, text="Editable logical ECU allocation — no CPU emulation").pack(anchor="w")
        self.configuration = self.tk.Text(frame, height=9)
        self.configuration.insert("1.0", json.dumps([{"id": "body", "isa": "arm",
            "memory_bytes": 65536, "peripherals": {"lamp": "gpio"}}], indent=2))
        self.configuration.pack(fill="both", expand=True)
        self.ttk.Label(frame, text="Logical stimuli (supported types: " + ", ".join(LIMITS) + ")").pack(anchor="w")
        self.events = self.tk.Text(frame, height=8)
        self.events.insert("1.0", json.dumps([{"tick": 1, "ecu": "body", "port": "lamp", "value": 1}], indent=2))
        self.events.pack(fill="both", expand=True)
        row = self.ttk.Frame(frame)
        row.pack(fill="x")
        for label, fn in (("Open workspace", self.open_functional), ("Save new workspace", self.save_functional)):
            self.ttk.Button(row, text=label, command=lambda f=fn: self.guard(f)).pack(side="left", padx=4)
        self.button(frame, "Run functional model", self.run_functional)
        self.button(frame, "Configure step-wise simulator session", self.configure_functional_session)

    def functional_input(self):
        if studio.git_head(self.root) != self.head:
            raise ValueError("Checkout revision changed; restart Studio")
        return {"schema": "zarc.studio-functional-workspace/1", "source_commit": self.head,
                "configuration": json.loads(self.configuration.get("1.0", "end")),
                "events": json.loads(self.events.get("1.0", "end"))}

    def save_functional(self):
        value = functional_workspace(self.functional_input(), self.head)
        filename = self.dialog.asksaveasfilename(defaultextension=".json")
        if filename:
            write_new(filename, value)

    def open_functional(self):
        if studio.git_head(self.root) != self.head:
            raise ValueError("Checkout revision changed; restart Studio")
        filename = self.dialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if not filename:
            return
        value = functional_workspace(studio.read(filename), self.head)
        for widget, field in ((self.configuration, "configuration"), (self.events, "events")):
            widget.delete("1.0", "end")
            widget.insert("1.0", json.dumps(value[field], indent=2))

    def run_functional(self):
        workspace = self.functional_input()
        self.background(lambda: functional_run(workspace["configuration"], workspace["events"]))

    def make_sessions(self):
        frame = self.session_tab
        self.ttk.Label(frame, text="Functional steps or digest-pinned native recording replay. "
                       "Stop pauses the session; reset clears functional stimuli. No native batch pause.",
                       wraplength=850).pack(anchor="w")
        self.session_capture = self.field(frame, "Recorded capture folder", picker="dir")
        self.session_pins = self.field(frame, "Expected role digests", picker="file")
        self.session_variant = self.field(frame, "Variant", VARIANTS[0], VARIANTS)
        self.button(frame, "Configure from functional workspace", self.configure_functional_session)
        self.button(frame, "Configure pinned recorded replay", self.configure_recorded_session)
        row = self.ttk.Frame(frame)
        row.pack(fill="x")
        for label, operation in (("Start / resume", "start"), ("Step", "step"),
                                 ("Stop / pause", "stop"), ("Reset", "reset"), ("Observe", "observe")):
            self.ttk.Button(row, text=label, command=lambda op=operation:
                            self.guard(lambda: self.session_operation(op))).pack(side="left", padx=3)
        self.session_state = self.tk.StringVar(value="No session configured")
        self.ttk.Label(frame, textvariable=self.session_state, wraplength=850).pack(anchor="w")
        self.button(frame, "Open current session observation", self.show_session)
        self.ttk.Label(frame, text="Live functional input — applies at the next logical tick, not to native firmware.").pack(anchor="w")
        self.live_ecu = self.field(frame, "Stimulus ECU", "body")
        self.live_port = self.field(frame, "Stimulus port", "lamp")
        self.live_value = self.field(frame, "Stimulus integer value", "1")
        self.button(frame, "Apply live functional stimulus", self.apply_live_stimulus)
        self.ttk.Label(frame, text="Read-only capture monitor: stable complete UART records, "
                       "unverified provenance; host order is not synchronized device time.",
                       wraplength=850).pack(anchor="w")
        self.capture_mode = self.field(frame, "Capture mode", "recorded", ("recorded", "live"))
        self.button(frame, "Monitor capture locally", self.monitor_capture)

    def make_recordings(self):
        frame = self.recording_tab
        self.ttk.Label(frame, text="Local scalar recordings; sealed only after all selected sources finish. "
                       "Separate clocks; no native continuous-stream or physical timing claim.",
                       wraplength=850).pack(anchor="w")
        self.rec_mode = self.field(frame, "Acquisition sources", "functional",
                                   ("functional", "uart", "both"))
        self.rec_first = self.field(frame, "Recording A / new path", picker="file")
        self.rec_second = self.field(frame, "Recording B", picker="file")
        self.rec_max_rows = self.field(frame, "Maximum rows", str(recordings.MAX_ROWS))
        self.rec_max_mib = self.field(frame, "Maximum MiB", "128")
        self.button(frame, "Acquire into new recording", self.acquire_recording)
        self.ttk.Label(frame, text="UART uses the Simulator sessions folder, variant and capture mode. "
                       "Functional acquisition uses a fresh instance of the Functional ECU lab workspace. "
                       "Sources: functional or uart-baseline / uart-revised.",
                       wraplength=850).pack(anchor="w")
        self.rec_source = self.field(frame, "Filter source")
        self.rec_domain = self.field(frame, "Filter clock domain")
        self.rec_signal = self.field(frame, "Filter signal")
        self.rec_search = self.field(frame, "Search text")
        self.rec_start = self.field(frame, "Local time start")
        self.rec_end = self.field(frame, "Local time end")
        self.rec_offset = self.field(frame, "Result offset", "0")
        actions = self.ttk.Frame(frame)
        actions.pack(fill="x")
        for label, fn in (("Search A", self.search_recording), ("Compare A / B", self.compare_recordings),
                          ("Plot A", self.plot_recording), ("Plot A / B", self.plot_comparison)):
            self.ttk.Button(actions, text=label, command=lambda f=fn: self.guard(f)).pack(side="left", padx=3)
        self.rec_mdf_folder = self.field(frame, "New MDF output folder")
        self.button(frame, "Export selected UART domain (optional MDF)", self.export_recording_mdf)

    def make_native_recording(self):
        frame = self.native_recording_tab
        self.ttk.Label(frame, text="Follow existing P01 native UART and application grants; "
                       "read-only, bounded window, no simulator control or shared emulator clock.",
                       wraplength=850).pack(anchor="w")
        self.p01_rec_directory = self.field(frame, "P01 capture folder", picker="dir")
        self.p01_rec_guest = self.field(frame, "HPC UART capture", picker="file")
        self.p01_rec_steps = self.field(frame, "Expected grants (1–3600)", "7")
        self.p01_rec_mode = self.field(frame, "Capture mode", "recorded", ("recorded", "follow"))
        self.p01_rec_idle = self.field(frame, "Idle timeout (seconds)", "45")
        self.p01_rec_duration = self.field(frame, "Maximum duration (seconds)", "3600")
        self.button(frame, "Record native application grants", self.acquire_native_recording)
        self.ttk.Label(frame, text="The result becomes Recording A. Use Recordings to search and plot. "
                       "Body and power appear when matched native CAN endpoint samples are available.",
                       wraplength=850).pack(anchor="w")
        self.peer_recording = self.field(frame, "Sealed UART recording", picker="file")
        self.peer_folder = self.field(frame, "Existing MDF export folder", picker="dir")
        self.button(frame, "Check with independent MDF reader", self.verify_recording_mdf)

    def acquire_native_recording(self):
        self.current_project()
        directory, guest = self.required(self.p01_rec_directory, self.p01_rec_guest)
        count = int(self.p01_rec_steps.get())
        mode = self.p01_rec_mode.get()
        if mode not in ("recorded", "follow"):
            raise ValueError("Invalid native acquisition mode")
        idle, duration = float(self.p01_rec_idle.get()), float(self.p01_rec_duration.get())
        filename = self.dialog.asksaveasfilename(defaultextension=".jsonl")
        if not filename:
            return
        revision = self.head

        def acquire():
            if studio.git_head(self.root) != revision:
                raise ValueError("Checkout revision changed; restart Studio")
            source = native_recordings.source(directory, guest, count, follow=mode == "follow",
                                              idle_timeout=idle, duration_limit=duration)
            return recordings.record(filename, [source], revision, revision_state="MEASURED")

        self.rec_first.set(filename)
        self.background(acquire)

    def verify_recording_mdf(self):
        recording, folder = self.required(self.peer_recording, self.peer_folder)
        self.background(lambda: mdf_peer.verify(recording, folder))

    def recording_filters(self):
        def optional(variable):
            return variable.get().strip() or None
        start, end = optional(self.rec_start), optional(self.rec_end)
        return {"source": optional(self.rec_source), "domain": optional(self.rec_domain),
                "signal": optional(self.rec_signal), "search": self.rec_search.get(),
                "start": int(start) if start is not None else None,
                "end": int(end) if end is not None else None,
                "offset": int(self.rec_offset.get()), "limit": 1000}

    def acquire_recording(self):
        self.current_project()
        mode = self.rec_mode.get()
        if mode not in ("functional", "uart", "both"):
            raise ValueError("Invalid acquisition source selection")
        workspace = self.functional_input() if mode in ("functional", "both") else None
        capture = None
        if mode in ("uart", "both"):
            capture, variant, capture_mode = self.required(self.session_capture, self.session_variant,
                                                          self.capture_mode)
            if capture_mode not in ("recorded", "live"):
                raise ValueError("Invalid UART mode")
        max_rows = int(self.rec_max_rows.get())
        max_bytes = int(self.rec_max_mib.get()) * 1024 * 1024
        filename = self.dialog.asksaveasfilename(defaultextension=".jsonl")
        if not filename:
            return
        revision = self.head
        self.rec_first.set(filename)

        def acquire():
            if studio.git_head(self.root) != revision:
                raise ValueError("Checkout revision changed; restart Studio")
            sources = []
            if workspace is not None:
                sources.append(recordings.functional_source(sessions.functional_session(workspace, revision)))
            if capture is not None:
                live = capture_mode == "live"
                rows = sessions.stream(Path(capture), variant, live)
                sources.append(recordings.uart_source(rows, variant, live, "uart-" + variant))
            return recordings.record(filename, sources, revision, revision_state="MEASURED",
                                      max_rows=max_rows, max_bytes=max_bytes)

        self.background(acquire)

    def search_recording(self):
        path, = self.required(self.rec_first)
        filters = self.recording_filters()
        self.background(lambda: recordings.query(path, **filters))

    def compare_recordings(self):
        first, second = self.required(self.rec_first, self.rec_second)
        filters = self.recording_filters()
        self.background(lambda: recordings.compare(first, second, **filters))

    def plot_recording(self):
        self.write_recording_plot(False)

    def plot_comparison(self):
        self.write_recording_plot(True)

    def write_recording_plot(self, comparison):
        first, = self.required(self.rec_first)
        second = self.required(self.rec_second)[0] if comparison else None
        filters = self.recording_filters()
        filename = self.dialog.asksaveasfilename(defaultextension=".html")
        if not filename:
            return

        def write():
            results = (recordings.compare(first, second, **filters)["recordings"] if comparison else
                       [recordings.query(first, **filters)])
            page = recordings.chart_html(results)
            with Path(filename).open("x", encoding="utf-8") as output:
                output.write(page)
            return {"output": filename, "recordings": [result["recording"] for result in results],
                    "alignment": "NOT ASSERTED", "acceptance": "NOT RUN"}

        self.background(write)

    def export_recording_mdf(self):
        path, source, domain, folder = self.required(self.rec_first, self.rec_source,
                                                     self.rec_domain, self.rec_mdf_folder)
        self.background(lambda: recordings.export_mdf(path, folder, source, domain))

    def set_session(self, session):
        if self.session is not None and self.session.observe()["state"] == "RUNNING":
            raise ValueError("Stop the current session before replacing it")
        self.session = session
        self.update_session_state()
        self.tabs.select(self.session_tab)

    def configure_functional_session(self):
        self.set_session(sessions.functional_session(self.functional_input(), self.head))

    def configure_recorded_session(self):
        self.current_project()
        capture, pins, variant = self.required(self.session_capture, self.session_pins, self.session_variant)
        self.set_session(sessions.recorded_session(self.root, capture, variant, pins))

    def update_session_state(self):
        value = self.session.observe()
        raw = value["provider_observation"] or {}
        self.session_state.set(value["provider_mode"] + " | " + value["state"]
                               + " | clock: " + str(raw.get("clock"))
                               + " | tick/frame: " + str(raw.get("tick", raw.get("frames_consumed", 0))))
        self.status.set("Local session | Acceptance NOT RUN")
        return value

    def session_operation(self, operation):
        self.current_project()
        if self.session is None:
            raise ValueError("Configure a session first")
        if operation not in ("start", "step", "stop", "reset", "observe"):
            raise ValueError("Unsupported session operation")
        getattr(self.session, operation)()
        self.update_session_state()

    def apply_live_stimulus(self):
        self.current_project()
        if self.session is None:
            raise ValueError("Configure a functional session first")
        ecu, port, value = self.required(self.live_ecu, self.live_port, self.live_value)
        self.session.live_stimulus(ecu, port, int(value))
        self.display(self.update_session_state())

    def show_session(self):
        self.current_project()
        if self.session is None:
            raise ValueError("Configure a session first")
        self.display(self.update_session_state())

    def monitor_capture(self):
        self.current_project()
        capture, variant, mode = self.required(self.session_capture, self.session_variant, self.capture_mode)
        if mode not in ("recorded", "live"):
            raise ValueError("Unsupported capture mode")
        self.last = None
        self.results.configure(state="normal")
        self.results.delete("1.0", "end")
        self.results.configure(state="disabled")
        self.capture_view = CaptureView("LIVE_CAPTURE" if mode == "live" else "RECORDED_REPLAY", variant)
        self.capture_active = True
        self.tabs.select(self.architecture_tab)
        self.draw_architecture()
        self.background(lambda: sessions.capture_observations(
            capture, variant, mode == "live", self.progress.put))

    def make_providers(self):
        frame = self.provider_tab
        self.ttk.Label(frame, text="Independent provider sessions. Native batch progress is a runner stage, "
                       "not synchronized simulator time. Opt-in QEMU QMP control starts paused; resume within 30 seconds.",
                       wraplength=850).pack(anchor="w")
        self.provider_id = self.field(frame, "Session ID", "session-1")
        self.provider_config = self.field(frame, "Trusted local config JSON", picker="file")
        self.provider_args = self.field(frame, "Operation arguments JSON", "{}")
        self.provider_operation = self.field(frame, "Operation", "start", (
            "start", "stop", "step", "schedule", "reset", "restart", "run_batch",
            "native_stimulus", "pause", "resume", "cross_provider_sync", "sample_ram", "progress", "physical_timing"))
        row = self.ttk.Frame(frame)
        row.pack(fill="x")
        for label, fn in (("Configure", self.configure_provider), ("Execute operation", self.operate_provider),
                          ("Remove stopped session", self.remove_provider)):
            self.ttk.Button(row, text=label, command=lambda f=fn: self.guard(f)).pack(side="left", padx=3)
        control_row = self.ttk.Frame(frame)
        control_row.pack(fill="x")
        for label, operation in (("Confirm / pause QEMU", "pause"), ("Resume QEMU", "resume")):
            self.ttk.Button(control_row, text=label, command=lambda op=operation:
                            self.control_native_provider(op)).pack(side="left", padx=3)
        self.provider_status = self.tk.StringVar(value="No active native batch")
        self.ttk.Label(frame, textvariable=self.provider_status, wraplength=850).pack(anchor="w")
        self.button(frame, "Inspect session inventory / capabilities",
                    lambda: self.display(self.providers.inventory()))
        self.replay_config = self.field(frame, "Second native config JSON", picker="file")
        self.button(frame, "Compare two native fixture runs", self.run_provider_replay)
        self.sync_root = self.field(frame, "Synchronized capture folder", picker="dir")
        self.sync_digest = self.field(frame, "Expected manifest SHA-256")
        self.sync_commit = self.field(frame, "Expected source commit", self.head)
        self.button(frame, "Verify recorded synchronization campaign", self.run_synchronized_replay)
        self.combined_config = self.field(frame, "Combined native config JSON", picker="file")
        self.button(frame, "Run native Renode / SIL Kit / QEMU exchange", self.run_combined_native)

    def trusted_provider_config(self, value):
        if studio.git_head(self.root) != self.head:
            raise ValueError("Checkout revision changed; restart Studio")
        if type(value) is not dict:
            raise ValueError("Invalid provider configuration")
        if value.get("mode") in ("renode-native", "qemu-native", "combined-native", "renode-case-native",
                                 "p01-renode-live", "genesis-network-live"):
            cfg = value.get("configuration")
            if type(cfg) is not dict or not isinstance(cfg.get("source_root"), str):
                raise ValueError("Native source root required")
            if Path(cfg["source_root"]).resolve() != self.root.resolve():
                raise ValueError("Native source must be the current Studio checkout")
            if value["mode"] in ("qemu-native", "combined-native", "p01-renode-live", "genesis-network-live") and cfg.get("source_commit") != self.head:
                raise ValueError("Native source revision mismatch")
        if value.get("mode") in ("qemu-live", "renode-case-native"):
            cfg = value.get("configuration")
            if type(cfg) is not dict or type(cfg.get("metadata")) is not dict or cfg["metadata"].get("source_commit") != self.head:
                raise ValueError("Native firmware metadata must pin the current Studio revision")
        return value

    def configure_provider(self):
        name, path = self.required(self.provider_id, self.provider_config)
        self.display(self.providers.configure(name, self.trusted_provider_config(studio.read(path))))

    def update_provider_progress(self):
        progress = self.providers.observe(self.active_provider)["progress"]
        self.provider_status.set(self.active_provider + " | " + progress["state"]
                                 + " | " + str(progress["stage"])
                                 + " | VM: " + str(progress["native_vm_state"]))

    def control_native_provider(self, operation):
        # The normal guard rejects work during a batch; only this fixed,
        # acknowledged control path may run concurrently with that batch.
        if self.active_provider is None:
            self.message.showerror("Studio", "No active provider batch")
            return
        try:
            self.providers.operate(self.active_provider, operation)
            self.update_provider_progress()
        except (OSError, ValueError) as error:
            self.message.showerror("Studio", str(error))

    def operate_provider(self):
        name, operation = self.required(self.provider_id, self.provider_operation)
        arguments = json.loads(self.provider_args.get())
        observation = self.providers.observe(name)
        if operation == "restart":
            if type(arguments) is not dict or set(arguments) != {"configuration"}:
                raise ValueError("Restart requires a fresh configuration")
            self.trusted_provider_config({"mode": observation["provider"]["provider_mode"],
                                          "configuration": arguments["configuration"]})
        mode = observation["provider"]["provider_mode"]
        if operation in ("run_batch", "cross_provider_sync") or (operation == "native_stimulus" and mode == "renode-case-native") or (operation == "start" and mode in ("qemu-live", "p01-renode-live", "genesis-network-live")):
            if studio.git_head(self.root) != self.head:
                raise ValueError("Checkout revision changed; restart Studio")
            if self.message.askyesno("Native SIL", "Run the admitted local fixture? No physical target."):
                self.active_provider = name
                self.background(lambda: self.providers.operate(name, operation, arguments))
        else:
            self.display(self.providers.operate(name, operation, arguments))

    def remove_provider(self):
        self.providers.remove(self.provider_id.get())
        self.display(self.providers.inventory())

    def run_provider_replay(self):
        first, second = self.required(self.provider_config, self.replay_config)
        a, b = [self.trusted_provider_config(studio.read(path)) for path in (first, second)]
        if self.message.askyesno("Native SIL", "Run two native fixtures into distinct new output directories?"):
            self.background(lambda: sessions.native_replay(a, b))

    def run_synchronized_replay(self):
        root, commit, digest = self.required(self.sync_root, self.sync_commit, self.sync_digest)
        self.background(lambda: sessions.synchronized_replay(root, commit, digest))

    def run_combined_native(self):
        path, = self.required(self.combined_config)
        config = studio.read(path)
        from engineering.simulation.combined_native_campaign import configuration
        checked = configuration(config)
        if checked["source_root"] != self.root.resolve() or checked["source_commit"] != self.head:
            raise ValueError("Combined campaign requires the current Studio checkout")
        if studio.git_head(self.root) != self.head:
            raise ValueError("Checkout revision changed; restart Studio")
        if self.message.askyesno("Native SIL", "Run the existing isolated native three-provider fixture twice or more?"):
            self.background(lambda: sessions.combined_native_campaign(config))

    def make_scenario(self):
        frame = self.scenario_tab
        self.ttk.Label(frame, text="Existing longitudinal functional scenario + host C++ peer. "
                       "No native ECU or physical timing equivalence.", wraplength=850).pack(anchor="w")
        self.scenario_file = self.field(frame, "Scenario JSON", picker="file")
        self.check_file = self.field(frame, "Portable checks JSON", picker="file")
        self.scenario_output = self.field(frame, "New replay HTML file")
        self.button(frame, "Execute scenario and export replay", self.run_scenario)
        self.ttk.Separator(frame).pack(fill="x", pady=6)
        self.ttk.Label(frame, text="Functional controller + vehicle motion (SI reference model; not firmware).",
                       wraplength=850).pack(anchor="w")
        self.motion_target = self.field(frame, "Target speed (m/s)", "4")
        self.motion_steering = self.field(frame, "Steering (rad)", "0")
        self.motion_grade = self.field(frame, "Road grade (rad)", "0")
        self.motion_steps = self.field(frame, "Steps (50 ms; max 1000)", "200")
        self.motion_summary = self.tk.StringVar(value="No motion run")
        self.ttk.Label(frame, textvariable=self.motion_summary, wraplength=850).pack(anchor="w")
        self.motion_canvas = self.tk.Canvas(frame, height=180, background="#172635", highlightthickness=0)
        self.motion_canvas.pack(fill="both", expand=True)
        for variable in (self.motion_target, self.motion_steering, self.motion_grade, self.motion_steps):
            variable.trace_add("write", lambda *_: self.clear_motion_view())
        self.button(frame, "Run closed-loop reference motion", self.run_motion_view)

    def clear_motion_view(self):
        self.motion_canvas.delete("all")
        self.motion_summary.set("No current motion run — authored inputs only")
        if self.last is not None and self.last.get("record", {}).get("schema") == "zarc.studio-motion-view/1":
            self.clear_displayed_evidence()

    def run_motion_view(self):
        self.clear_motion_view()
        self.clear_displayed_evidence()
        project = self.current_project()
        result = motion_view(project, float(self.motion_target.get()),
                             float(self.motion_steering.get()), float(self.motion_grade.get()),
                             int(self.motion_steps.get()))
        frames = result["record"]["motion"]["record"]["graph_run"]["record"]["frames"]
        states = [f["outputs"]["plant"] for f in frames]
        points = [(0.0, 0.0)] + [(s["x_m"], s["y_m"]) for s in states]
        xs, ys = zip(*points)
        width = max(100, self.motion_canvas.winfo_width())
        height = max(100, self.motion_canvas.winfo_height())
        scale = min((width-40)/max(1.0, max(xs)-min(xs)),
                    (height-40)/max(1.0, max(ys)-min(ys)))
        pixels = [(20+(x-min(xs))*scale, height-20-(y-min(ys))*scale) for x,y in points]
        coords = [n for point in pixels for n in point]
        self.motion_canvas.create_line(*coords, fill="#7ad7cf", width=2)
        x,y = pixels[-1]
        self.motion_canvas.create_oval(x-4,y-4,x+4,y+4,fill="#f0b95d")
        last = states[-1]
        self.motion_summary.set(f"Simulated | {len(frames)*STEP_MS/1000:.2f} s | "
                                f"{last['speed_m_s']:.2f} m/s | {last['distance_m']:.2f} m | "
                                "Native/physical verification NOT RUN")
        self.display(result, select=False)

    def run_scenario(self):
        self.current_project()
        scenario, checks, output = self.required(self.scenario_file, self.check_file, self.scenario_output)
        if self.message.askyesno("Functional scenario", "Execute the local functional and host C++ comparison?"):
            self.background(lambda: sessions.scenario_replay(scenario, checks, output))

    def make_tools(self):
        frame = self.tools_tab
        self.ttk.Label(frame, text="QEMU native fixture batch only; uses the selected local Zephyr workspace and SDK "
                       "from Project. No step-wise QEMU lifecycle is asserted.", wraplength=850).pack(anchor="w")
        self.qemu_board = self.field(frame, "Admitted QEMU board", BOARDS[0], BOARDS)
        self.qemu_binary = self.field(frame, "Local QEMU binary", picker="file")
        self.qemu_output = self.field(frame, "New QEMU output directory")
        self.button(frame, "Run selected QEMU fixture locally", self.run_qemu)
        self.button(frame, "Inspect host tool discovery (not compatibility)", lambda: self.display(sessions.host_readiness()))
        self.ttk.Label(frame, text="Source launcher: python src/engineering/tooling/studio/install_studio.py NEW_DIRECTORY. "
                       "Offline snapshot: python src/engineering/tooling/studio/studio_portable.py build NEW_ARCHIVE. "
                       "Python/Tk, Git and native SDKs are separate dependencies.",
                       wraplength=850).pack(anchor="w")

    def run_qemu(self):
        p = self.current_project()
        workspace, sdk, binary, output, board = self.required(
            self.workspace, self.sdk, self.qemu_binary, self.qemu_output, self.qemu_board)
        if self.message.askyesno("QEMU native SIL", "Build and run the fixed local QEMU fixture?"):
            self.background(lambda: sessions.qemu_batch(
                p, self.root, workspace, sdk, binary, output, board))

    def make_diagnostic(self):
        frame = self.diagnostic_tab
        self.ttk.Label(frame, text="Historical capture only; policy and pins must come from trusted local inputs.",
                       wraplength=850).pack(anchor="w")
        self.capture = self.field(frame, "Capture folder", picker="dir")
        self.pins = self.field(frame, "Trusted capture pins", picker="file")
        self.policy = self.field(frame, "Trusted local policy", picker="file")
        self.principal = self.field(frame, "Local principal")
        self.role = self.field(frame, "ECU role", ROLES[0], ROLES)
        self.diag_variant = self.field(frame, "Variant", VARIANTS[0], VARIANTS)
        self.diag_journal = self.field(frame, "Optional private journal folder", picker="dir")
        self.button(frame, "Read scoped diagnostic evidence", self.run_diagnostic)
        self.dashboard_output = self.field(frame, "New dashboard folder")
        self.button(frame, "Export interactive diagnostic dashboard", self.run_dashboard)

    def run_diagnostic(self):
        self.current_project()
        capture, variant, pins, policy, principal, role = self.required(
            self.capture, self.diag_variant, self.pins, self.policy, self.principal, self.role)
        journal_directory = self.diag_journal.get().strip() or None
        self.background(lambda: diagnostic_view(self.root, capture, variant, pins, policy, principal, role,
                                                journal_directory=journal_directory))

    def run_dashboard(self):
        self.current_project()
        capture, variant, pins, policy, principal, role, output = self.required(
            self.capture, self.diag_variant, self.pins, self.policy, self.principal, self.role,
            self.dashboard_output)
        self.background(lambda: sessions.dashboard(
            self.root, capture, variant, pins, policy, principal, role, output))

    def make_twin(self):
        frame = self.twin_tab
        self.ttk.Label(frame, text="Verified recorded vehicle evidence; no live actuation").pack(anchor="w")
        self.bundle = self.field(frame, "Evidence package", picker="dir")
        self.pin = self.field(frame, "Expected manifest SHA-256")
        self.twin_variant = self.field(frame, "Variant", VARIANTS[0], VARIANTS)
        self.twin_run = self.field(frame, "Run", RUNS[0], RUNS)
        self.twin_output = self.field(frame, "New export folder")
        self.button(frame, "Verify and export twin + glTF", self.run_twin)
        self.button(frame, "Open exported offline twin", self.open_twin)
        self.button(frame, "Export verified interactive 3D replay HTML", self.run_replay_view)
        self.button(frame, "Export verified scene as GLB", self.run_glb)
        self.button(frame, "Inspect local glTF / GLB inventory (read-only)", self.inspect_asset)
        self.button(frame, "Inspect verified static ECU resources", self.run_resources)

    def run_twin(self):
        p = self.current_project()
        bundle, pin, variant, run, output = self.required(
            self.bundle, self.pin, self.twin_variant, self.twin_run, self.twin_output)
        def task():
            data, scene = twin_view(p, bundle, pin, variant, run)
            export_twin(output, data, scene)
            return data
        self.background(task)

    def run_replay_view(self):
        p = self.current_project()
        bundle, pin, variant, run = self.required(
            self.bundle, self.pin, self.twin_variant, self.twin_run)
        output = self.dialog.asksaveasfilename(defaultextension=".html")
        if not output:
            return
        def task():
            data, scene = twin_view(p, bundle, pin, variant, run)
            sessions.write_replay(output, scene)
            return data
        self.background(task)

    def run_glb(self):
        p = self.current_project()
        bundle, pin, variant, run = self.required(
            self.bundle, self.pin, self.twin_variant, self.twin_run)
        output = self.dialog.asksaveasfilename(defaultextension=".glb")
        if not output:
            return
        def task():
            data, scene = twin_view(p, bundle, pin, variant, run)
            sessions.export_glb(output, scene)
            return data
        self.background(task)

    def inspect_asset(self):
        path = self.dialog.askopenfilename(filetypes=[("glTF or GLB", "*.gltf *.glb")])
        if path:
            self.background(lambda: sessions.inspect_asset(path))

    def run_resources(self):
        p = self.current_project()
        bundle, pin = self.required(self.bundle, self.pin)
        self.background(lambda: static_resource_view(p, bundle, pin))

    def open_twin(self):
        output, = self.required(self.twin_output)
        # Reverify and compare the actual HTML with the renderer; no arbitrary HTML launch.
        bundle, pin, variant, run = self.required(self.bundle, self.pin, self.twin_variant, self.twin_run)
        data, _ = twin_view(self.current_project(), bundle, pin, variant, run)
        page = Path(output) / "index.html"
        if page.is_symlink() or not page.is_file() or page.stat().st_size > 10_000_000:
            raise ValueError("Missing or invalid local twin export")
        if page.read_text(encoding="utf-8") != render(data):
            raise ValueError("Twin export changed or does not match verified evidence")
        webbrowser.open(page.resolve().as_uri())

    def make_exchange(self):
        frame = self.exchange_tab
        self.ttk.Label(frame, text="Existing synthetic change-impact and recipient review campaign only.",
                       wraplength=850).pack(anchor="w")
        self.repeats = self.field(frame, "Synthetic repetitions", "3")
        self.button(frame, "Run synthetic exchange overview", self.run_exchange)
        self.ttk.Separator(frame).pack(fill="x", pady=12)
        self.ttk.Label(frame, text="Local declared dependency comparison — no supplier approval or reuse authorization.",
                       wraplength=850).pack(anchor="w")
        self.baseline_dependencies = self.field(frame, "Baseline dependency JSON", picker="file")
        self.active_dependencies = self.field(frame, "Active dependency JSON", picker="file")
        self.dependency_checks = self.field(frame, "Check inventory JSON", picker="file")
        self.button(frame, "Assess declared changes", self.run_dependency_review)
        self.ttk.Separator(frame).pack(fill="x", pady=12)
        self.ttk.Label(frame, text="Multi-recipient local campaign: assess separate declared configurations, "
                       "then export or recompute the report. No external delivery or approval.",
                       wraplength=850).pack(anchor="w")
        self.recipient_campaign_file = self.field(frame, "Campaign JSON", picker="file")
        self.button(frame, "Assess all recipient configurations", self.run_recipient_campaign)
        self.recipient_report_file = self.field(frame, "Retained report JSON", picker="file")
        self.recipient_report_pin = self.field(frame, "Expected report SHA-256")
        self.button(frame, "Recompute and verify retained report", self.run_recipient_verification)

    def run_exchange(self):
        try:
            repeats = int(self.repeats.get())
            if not 1 <= repeats <= EXCHANGE_MAX_REPEATS:
                raise ValueError(f"repeats must be between 1 and {EXCHANGE_MAX_REPEATS}")
        except ValueError as exc:
            self.message.showerror("Studio", str(exc))
            return
        self.background(lambda: exchange_view(repeats))

    def run_dependency_review(self):
        project = self.current_project()
        baseline, active, checks = self.required(
            self.baseline_dependencies, self.active_dependencies, self.dependency_checks)
        self.background(lambda: dependency_view(project, baseline, active, checks))

    def run_recipient_campaign(self):
        project = self.current_project()
        path, = self.required(self.recipient_campaign_file)
        self.background(lambda: recipient_campaign_view(project, path))

    def run_recipient_verification(self):
        project = self.current_project()
        campaign, report, pin = self.required(self.recipient_campaign_file,
                                              self.recipient_report_file, self.recipient_report_pin)
        self.background(lambda: verify_recipient_campaign(project, campaign, report, pin))

    def make_trace(self):
        frame = self.trace_tab
        self.ttk.Label(frame, text="Navigate the controlled register and partial source/test links. "
                       "Execution is not joined; acceptance remains NOT RUN.",
                       wraplength=850).pack(anchor="w")
        self.trace_identity = self.field(frame, "Requirement / clause / need / verification ID", "ZARC-VER-001")
        self.button(frame, "Inspect trace", self.run_trace_review)

    def run_trace_review(self):
        project = self.current_project()
        identity, = self.required(self.trace_identity)
        self.background(lambda: trace_view(project, self.root, identity))

    def close(self):
        if self.busy:
            self.message.showinfo("Studio", "Local operation still running; closing is disabled.")
        else:
            try:
                self.providers.close()
                if self.demo is not None:
                    self.demo.close_viewer()
            except Exception as error:
                self.message.showerror("Studio", str(error))
                return
            self.window.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        import tkinter as tk
    except ImportError as error:
        parser.exit(2, f"Studio requires Python Tk: {error}\\n")
    try:
        window = tk.Tk()
    except tk.TclError as error:
        parser.exit(2, f"Studio requires an available graphical display: {error}\\n")
    Desktop(window, studio.ROOT)
    window.mainloop()


if __name__ == "__main__":
    main()
