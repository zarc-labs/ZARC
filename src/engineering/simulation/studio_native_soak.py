"""Run a bounded native P01 campaign and record its actual application grants."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
from pathlib import Path
import sys
import threading
import time

from engineering.local_exchange import studio_recording as rec
from engineering.local_exchange import studio_native_recording as native
from .p01_demo import P01Demo, configuration
from .p01_vehicle_view import MAX_GRANTS
from .p01_project import read as read_project
from .lockstep_native_campaign import canonical, check_source, digest

SCHEMA = "zarc.p01-sustained-demand/1"


def scenario(count):
    rec.require(type(count) is int and 1 <= count <= MAX_GRANTS, "Invalid native grant count")
    # Repeat independent demand phases with heating, inhibition and recovery.
    return {"schema": SCHEMA, "demands": [
        {"front": int(index % 20 < 12), "rear": int((index + 5) % 20 < 12)}
        for index in range(count)]}


def write_new(path, value):
    with Path(path).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, indent=2)
        stream.write("\n")


def verify_recording(path, frames, revision, replay_path):
    """Compare live recording with a deterministic projection of final native evidence."""
    rec.require(frames and len(frames) <= MAX_GRANTS, "Invalid final native frame inventory")
    rec.require(all(frame["sequence"] == index and frame["end_ms"] == index * 1000 and
                    frame["outputs"].get("body") and frame["outputs"].get("power")
                    for index, frame in enumerate(frames, 1)), "Incomplete five-role native capture")
    actual = rec.query(path, limit=1)["recording"]
    rec.require(actual["source_commit"] == revision and actual["rows"] == len(frames) * 19,
                "Native recording identity or sample count mismatch")
    replay = rec.record(replay_path, [(row for frame in frames for row in native.frame_rows(frame))],
                        revision, revision_state="MEASURED")
    rec.require(actual["sha256"] == replay["sha256"] and actual["rows"] == replay["rows"],
                "Live recording differs from final validated native evidence")
    return {"recording_sha256": actual["sha256"], "replay_sha256": replay["sha256"],
            "rows": actual["rows"], "recording_bytes": Path(path).stat().st_size,
            "integrity": "PASS_SCOPED"}


def select_campaign(root, revision, count, timeout, project, project_sha256=None):
    """Admit an explicit project before creating any recording output."""
    if project is None:
        rec.require(project_sha256 is None, "Project digest requires an explicit project")
        return scenario(3600 if count is None else count), None
    rec.require(count is None, "Select a native project or an explicit grant count, not both")
    check_source(root, revision)
    project = Path(project)
    if project_sha256 is not None:
        rec.require(type(project_sha256) is str and len(project_sha256) == 64 and
                    all(c in "0123456789abcdef" for c in project_sha256), "Invalid project digest")
        rec.require(project.is_file() and not project.is_symlink(), "Invalid native project file")
        with project.open("rb") as stream:
            raw = stream.read(256 * 1024 + 32769)
        rec.require(0 < len(raw) <= 256 * 1024 + 32768 and digest(raw) == project_sha256,
                    "Native project digest mismatch")
        # Admit exactly the pinned bytes, not a second read of a mutable path.
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            retained = Path(directory) / "project.json"
            retained.write_bytes(raw)
            selected = read_project(retained, root, revision)
    else:
        selected = read_project(project, root, revision)
    plan = selected["scenario"]
    rec.require(plan is not None, "Native recording requires an explicit project demand schedule")
    rec.require(timeout <= 3600 or plan["schema"] == SCHEMA,
                "Extended timeout requires the sustained demand profile")
    return plan, selected


def verify_campaign_inputs(output, campaign, plan, selected):
    """Check exact canonical retained inputs before allowing recording seal."""
    scenario_bytes = canonical(plan) + b"\n"
    project_bytes = None if selected is None else canonical(selected) + b"\n"
    rec.require(campaign.get("state") == "COMPLETED" and
                campaign.get("native_execution") == "PASS_SCOPED" and
                campaign.get("network_cleanup") == "LOOPBACK_ONLY" and
                campaign.get("acceptance") == "NOT RUN", "Native campaign did not pass")
    rec.require(campaign.get("scenario_sha256") == digest(scenario_bytes) and
                campaign.get("project_sha256") == (digest(project_bytes) if project_bytes is not None else None),
                "Native campaign input digest mismatch")
    for name, expected in (("scenario.json", scenario_bytes), ("project.json", project_bytes)):
        path = Path(output) / name
        if expected is None:
            rec.require(not path.exists() and not path.is_symlink(), "Unexpected retained native project")
            continue
        rec.require(path.is_file() and not path.is_symlink(), "Missing retained native input: " + name)
        with path.open("rb") as stream:
            rec.require(stream.read(len(expected) + 1) == expected, "Retained native input differs: " + name)


def usage_snapshot():
    """Linux host process counters; child counters cover reaped descendants only."""
    if sys.platform != "linux":
        return None
    try:
        import resource
    except ImportError:
        return None
    own = resource.getrusage(resource.RUSAGE_SELF)
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    def counters(value):
        return {"user_s": value.ru_utime, "system_s": value.ru_stime,
                "peak_rss_kib": value.ru_maxrss,
                "major_faults": value.ru_majflt, "minor_faults": value.ru_minflt}
    return {"supervisor": counters(own), "reaped_children": counters(children)}


def usage_delta(before, after):
    """Report CPU/fault deltas and lifetime RSS high-water marks separately."""
    result = {"scope": "LINUX_HOST_SUPERVISOR_AND_REAPED_CHILDREN",
              "peak_rss_scope": "PROCESS_LIFETIME_HIGH_WATER_NOT_AGGREGATE",
              "ecu_resources": "NOT MEASURED", "gpu_resources": "NOT MEASURED"}
    if before is None or after is None:
        result["availability"] = "NOT AVAILABLE ON THIS HOST"
        return result
    for kind in ("supervisor", "reaped_children"):
        start, end = before[kind], after[kind]
        values = {key: end[key] - start[key] for key in
                  ("user_s", "system_s", "major_faults", "minor_faults")}
        rec.require(all(value >= 0 for value in values.values()) and
                    end["peak_rss_kib"] >= start["peak_rss_kib"] >= 0,
                    "Invalid host usage counters")
        result[kind] = dict(values, peak_rss_kib=end["peak_rss_kib"])
    return result


def with_progress(rows, total, callback):
    """Report only complete nineteen-scalar matched grants, not a seal or verdict."""
    rec.require(callback is None or callable(callback), "Invalid progress callback")
    for ordinal, row in enumerate(rows, 1):
        yield row
        if ordinal % 19 == 0:
            grant = ordinal // 19
            rec.require(grant <= total and row["tick"] == grant * 1000,
                        "Native recording progress differs from grant window")
            if callback is not None:
                try:
                    callback(grant, total)
                except (OSError, ValueError):
                    # Observation transport failure cannot create a seal or a verdict.
                    pass


def run(root, revision, output, count=None, timeout=10800, *, project=None,
        project_sha256=None, on_progress=None):
    """Use the existing isolated native runner; no substitute firmware or host oracle output."""
    root, revision, output, timeout = configuration(root, revision, output, timeout, extended=True)
    rec.require(on_progress is None or callable(on_progress), "Invalid progress callback")
    plan, selected = select_campaign(root, revision, count, timeout, project, project_sha256)
    count = len(plan["demands"])
    output.mkdir(mode=0o700, exist_ok=False)
    plan_path = output / "scenario.json"
    write_new(plan_path, plan)
    expected_scenario = digest(canonical(plan) + b"\n")
    expected_project = None
    if selected is not None:
        project_path = output / "project.json"
        write_new(project_path, selected)
        expected_project = digest(canonical(selected) + b"\n")
        demo = P01Demo(root, revision, output / "run", timeout, project=project_path)
    else:
        demo = P01Demo(root, revision, output / "run", timeout, scenario=plan_path)
    rec.require(demo.scenario == plan and demo.project == selected, "Native runner input identity changed")
    captures = demo.native / "plant-evidence/hpc"
    guest = demo.native / "hpc-evidence/plant-hpc-uart.log"
    trace = captures / "grants.jsonl"
    finished = threading.Event()
    result = {}
    report = {"schema": "zarc.studio-native-soak/1", "source_commit": revision,
              "requested_grants": count, "requested_application_ms": count * 1000,
              "native_execution": "NOT RUN", "integrity": "NOT RUN", "acceptance": "NOT RUN",
              "physical_timing": "NOT ASSERTED", "cross_clock_order": "NOT ASSERTED",
              "scenario_sha256": expected_scenario, "project_sha256": expected_project,
              "project_input_sha256": project_sha256}
    initial_usage = usage_snapshot()
    started = time.monotonic()
    deadline = started + timeout + 60

    def execute():
        try:
            result["campaign"] = demo.run()
        except BaseException as error:
            result["error"] = str(error) or type(error).__name__
        finally:
            finished.set()

    def failed():
        return (finished.is_set() and result.get("campaign", {}).get("state") != "COMPLETED"
                or time.monotonic() >= deadline)

    def acquisition():
        # Network setup and boot precede the plant trace; do not charge that time
        # to a grant idle timeout. No row is fabricated during startup.
        while not trace.is_file() or trace.stat().st_size == 0:
            rec.require(not failed() and not finished.is_set(), "Native producer failed before the first grant")
            finished.wait(.2)
        # A writer may have created only part of the first row; the adapter waits
        # for complete, cross-checked native evidence.
        rows = native.source(captures, guest, count, follow=True, idle_timeout=300,
                             duration_limit=max(.001, deadline - time.monotonic()),
                             poll_interval=1, cancelled=failed)
        yield from with_progress(rows, count, on_progress)
        # Do not publish a sealed recording unless the existing runner has
        # passed its independent native oracles and post-run cleanup.
        while not finished.wait(.2):
            rec.require(time.monotonic() < deadline, "Native completion timeout")
        rec.require(not failed(), "Native producer or final oracle failed")
        verify_campaign_inputs(demo.output, result["campaign"], plan, selected)

    thread = threading.Thread(target=execute, name="p01-native-soak")
    thread.start()
    try:
        path = output / "recording.jsonl"
        rec.record(path, [acquisition()], revision, revision_state="MEASURED")
        campaign = result["campaign"]
        rec.require(campaign["native_execution"] == "PASS_SCOPED", "Native campaign did not pass")
        frames = campaign["observations"]["projection"]["frames"]
        rec.require(len(frames) == count, "Final native grant count differs")
        report.update(verify_recording(path, frames, revision, output / "replay.jsonl"))
        raw = (demo.output / "campaign.json").read_bytes()
        rec.require(json.loads(raw) == campaign, "Native campaign report changed")
        report.update(native_execution="PASS_SCOPED", observed_grants=len(frames),
                      observed_application_ms=frames[-1]["end_ms"],
                      campaign_sha256=hashlib.sha256(raw).hexdigest())
        timing = campaign["observations"]["grant_host_timing"]
        rec.require(timing["grants"] == count, "Native grant timing count differs")
        report["grant_host_timing"] = timing
        report["one_hour_wall_clock_window"] = (
            "PASS_SCOPED" if count == 3600 and timing["elapsed_ns"] >= 3600 * 10**9
            else "INSUFFICIENT_DURATION" if count == 3600 else "NOT RUN")
    except (Exception, KeyboardInterrupt) as error:
        demo.cancel()
        report.update(error=str(error) or type(error).__name__, native_execution="FAILED",
                      integrity="FAILED")
    finally:
        thread.join(timeout=60)
        if thread.is_alive():
            demo.cancel()
            report.update(error="Native runner did not terminate within cleanup window",
                          native_execution="FAILED", integrity="FAILED")
        report["host_usage"] = usage_delta(initial_usage, usage_snapshot())
        report["host_elapsed_s"] = time.monotonic() - started
        report["host_rate_samples_s"] = (report.get("rows", 0) / report["host_elapsed_s"]
                                          if report["host_elapsed_s"] else 0)
        write_new(output / "soak-report.json", report)
    return report


def qualification_exit_code(report, require_wall_clock_hour=False):
    """Distinguish a valid recording from a full native endurance result."""
    if report.get("integrity") != "PASS_SCOPED" or report.get("native_execution") != "PASS_SCOPED":
        return 1
    if not require_wall_clock_hour:
        return 0
    timing = report.get("grant_host_timing")
    if not isinstance(timing, dict):
        return 1
    elapsed = timing.get("elapsed_ns")
    return 0 if (
        report.get("requested_grants") == 3600
        and report.get("observed_grants") == 3600
        and report.get("observed_application_ms") == 3600000
        and report.get("rows") == 68400
        and report.get("one_hour_wall_clock_window") == "PASS_SCOPED"
        and timing.get("grants") == 3600
        and timing.get("clock") == "HOST_MONOTONIC_NS"
        and timing.get("scope") == "AFTER_ECU_READY_TO_FINAL_COMMITTED_GRANT"
        and type(elapsed) is int and elapsed >= 3600 * 10**9
        and report.get("acceptance") == "NOT RUN"
    ) else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--grants", type=int, help="Generated sustained schedule (default: 3600)")
    selection.add_argument("--project", type=Path, help="Exact-revision native project with explicit demands")
    parser.add_argument("--project-sha256", help="Independent SHA-256 of exact Studio project export bytes")
    parser.add_argument("--timeout", type=int, default=10800)
    parser.add_argument("--require-wall-clock-hour", action="store_true",
                        help="Return failure unless 3600 native grants span at least 3600 host seconds")
    args = parser.parse_args()
    if args.require_wall_clock_hour and args.grants not in (None, 3600):
        parser.error("--require-wall-clock-hour requires 3600 grants")
    if args.project_sha256 and not args.project:
        parser.error("--project-sha256 requires --project")
    result = run(args.source, args.commit, args.output, args.grants, args.timeout,
                 project=args.project, project_sha256=args.project_sha256)
    print(json.dumps(result, indent=2, sort_keys=True))
    return qualification_exit_code(result, args.require_wall_clock_hour)


if __name__ == "__main__":
    raise SystemExit(main())
