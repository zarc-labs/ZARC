"""Bounded reference-host measurement harness (Programme E track E07).

Qualifies current ZARC runtime capabilities on the host that runs this
module: repeated startup/shutdown cycles, process interruption and
recovery, recording volume, memory usage and execution throughput against
the existing bounded Studio recording runtime
(``engineering.local_exchange.studio_recording``).

Every measurement emits a structured record with exactly four fields:
``metric``, ``value``, ``scope`` and ``limitations``. No number is
fabricated: every value is produced by a real measurement performed in
this process (or in a child process it spawns and observes). The source
revision carries an explicit provenance companion field:
``source_revision_state`` is ``"MEASURED"`` when git supplied the real
checkout HEAD, and ``"PLACEHOLDER"`` when the all-zero placeholder was
substituted because the revision could not be measured; the state also
seals into every recording header it is passed to. No single
measurement here exceeds the track's ~10 minute hard bound; multi-hour
long-duration campaigns, UI responsiveness and emulation-dependent checks
are out of scope and are recorded as NOT RUN in the track report.

Run end-to-end (from a ZARC checkout root, with ``PYTHONPATH=src``)::

    python -m engineering.integration.e07_reference_host
"""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import sys
import sysconfig
import tempfile
import time
import tracemalloc

from engineering.output_policy import checkout_root

REPO_ROOT = checkout_root(__file__)

# Bounded hard caps: every default and every caller-supplied profile stays
# far below the ~10 minute single-measurement hard bound on a reference host.
MAX_CYCLES = 200
MAX_ROWS = 400000
MAX_SUSTAINED_ROWS = 600000  # ~107 MB of recording rows, under the 128 MB seal cap
MAX_TRIALS = 10
MAX_PACED_ROWS = 100000

PLACEHOLDER_REVISION = "0" * 40
MEASURED = "MEASURED"
PLACEHOLDER = "PLACEHOLDER"

# The one refusal that constitutes interruption-recovery evidence. A hard-killed
# recorder leaves a last line without its newline (or no seal row at all), and
# `studio_recording.query` validates the whole seal before returning, so it raises
# through its own `require()` helper with this message. PRD-188: the handler used to
# be `except Exception: rejected = True`, which counted a TypeError from a changed
# `query()` signature, a FileNotFoundError from a wrong workdir or a reader bug as a
# correct rejection and recorded an H0 pass for the wrong reason.
INCOMPLETE_RECORDING_REFUSAL = "Incomplete or oversized recording"

# How long to let the child reach its recording file before the trial counts as a setup
# failure instead of interruption evidence. Deliberately separate from kill_after_seconds:
# a slow interpreter start must not be able to produce "the file was refused" as an
# observation of a file that was never written.
START_CONFIRM_SECONDS = 30.0


def record_metric(metric, value, scope, limitations):
    """Build the one structured measurement record shape used everywhere."""
    return {"metric": metric, "value": value, "scope": str(scope),
            "limitations": [str(item) for item in limitations]}


def _source_revision():
    """The checkout's HEAD revision and its provenance state.

    Returns ``(revision, state)``: ``state`` is ``"MEASURED"`` when git
    supplied a genuine 40-hex revision, and ``"PLACEHOLDER"`` when the
    revision could not be measured and the all-zero placeholder is emitted
    instead. The state travels with the revision into every record and
    sealed recording so a placeholder is never presented as measured.
    """
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=str(REPO_ROOT),
            capture_output=True, timeout=30, check=False)
        revision = completed.stdout.decode().strip()
        if completed.returncode == 0 and len(revision) == 40 and \
                all(c in "0123456789abcdef" for c in revision):
            return revision, MEASURED
    except (OSError, subprocess.SubprocessError):
        pass
    return PLACEHOLDER_REVISION, PLACEHOLDER


def _child_environment():
    env = dict(os.environ)
    entries = [str(REPO_ROOT / "src"), str(REPO_ROOT)]
    existing = env.get("PYTHONPATH")
    if existing:
        entries.append(existing)
    env["PYTHONPATH"] = os.pathsep.join(entries)
    return env


def _total_memory_bytes():
    if hasattr(sys, "getwindowsversion"):
        try:
            import ctypes

            class MemoryStatusEx(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong),
                            ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong),
                            ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

            status = MemoryStatusEx()
            status.dwLength = ctypes.sizeof(status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.ullTotalPhys)
        except (OSError, AttributeError):
            pass
        return None
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (ValueError, OSError, AttributeError):
        return None


def _command_version(executable, arguments):
    found = shutil.which(executable)
    if not found:
        return "not on PATH"
    try:
        completed = subprocess.run([found, *arguments], capture_output=True,
                                   timeout=30, check=False)
        first = completed.stdout.decode(errors="replace").splitlines()
        return first[0].strip() if completed.returncode == 0 and first else "present (version unreadable)"
    except (OSError, subprocess.SubprocessError):
        return "present (version unreadable)"


def host_facts():
    """Discoverable facts about the host running the harness; no estimates."""
    revision, revision_state = _source_revision()
    facts = {
        "os": platform.platform(),
        "os_build": None,
        "kernel_release": platform.release(),
        "cpu_description": platform.processor(),
        "cpu_logical_cores": os.cpu_count(),
        "ram_total_bytes": _total_memory_bytes(),
        "python_version": sys.version,
        "python_implementation": sys.implementation.name,
        "python_platform": sysconfig.get_platform(),
        "node": _command_version("node", ["--version"]),
        "compiler_gcc": _command_version("gcc", ["--version"]),
        "compiler_cl": _command_version("cl", []),
        "measured_source_revision": revision,
        "source_revision_state": revision_state,
    }
    if hasattr(sys, "getwindowsversion"):
        windowed = sys.getwindowsversion()
        service = f" SP{windowed.service_pack}" if windowed.service_pack else ""
        facts["os_build"] = (f"{windowed.major}.{windowed.minor}"
                             f".{windowed.build}{service}")
    return facts


def startup_shutdown_cycles(cycles=10):
    """Repeated fresh-interpreter startup plus clean process exit.

    Each cycle starts ``sys.executable`` with the recording runtime import
    and measures wall time to clean interpreter exit (startup + import +
    shutdown). A non-zero exit or a timeout counts as a failure.
    """
    if type(cycles) is not int or not 1 <= cycles <= MAX_CYCLES:
        raise ValueError("Cycle count out of bounded range")
    from engineering.local_exchange import studio_recording  # sanity import: the program string below imports the same module
    program = "from engineering.local_exchange import studio_recording"
    timings = []
    failures = 0
    for _ in range(cycles):
        started = time.perf_counter()
        try:
            completed = subprocess.run(
                [sys.executable, "-c", program], cwd=str(REPO_ROOT),
                env=_child_environment(), capture_output=True, timeout=60,
                check=False)
            if completed.returncode == 0:
                timings.append(time.perf_counter() - started)
            else:
                failures += 1
        except subprocess.TimeoutExpired:
            failures += 1
    value = {"cycles_requested": cycles, "cycles_completed": len(timings),
             "failures": failures}
    if timings:
        value.update({"min_seconds": round(min(timings), 4),
                      "median_seconds": round(statistics.median(timings), 4),
                      "mean_seconds": round(statistics.fmean(timings), 4),
                      "max_seconds": round(max(timings), 4)})
    return record_metric(
        "startup_shutdown_cycle_seconds", value,
        "Fresh Python interpreter start, import of the bounded Studio "
        "recording runtime and clean process exit on the measured host; "
        "synthetic workload, no hardware or vehicle interface.",
        ["Measures interpreter and package import only; application-level "
         "service bring-up is not exercised.",
         "Single host and single Python implementation; warm versus cold "
         "operating-system file cache is not separated.",
         "Concurrent host load from other work is not controlled."])


def _observation_source(rows):
    def generate():
        for tick in range(rows):
            yield {"source": "e07-reference-host", "provider": "FUNCTIONAL_MODEL",
                   "clock": "LOGICAL_TICK", "domain": "harness", "tick": tick,
                   "signal": "measurement", "unit": "count",
                   "value": tick % 1024, "quality": "FUNCTIONAL_MODEL"}
    return generate()


def _paced_observation_source(rows, pace_seconds):
    def generate():
        for tick in range(rows):
            if pace_seconds > 0:
                time.sleep(pace_seconds)
            yield {"source": "e07-reference-host", "provider": "FUNCTIONAL_MODEL",
                   "clock": "LOGICAL_TICK", "domain": "harness", "tick": tick,
                   "signal": "measurement", "unit": "count",
                   "value": tick % 1024, "quality": "FUNCTIONAL_MODEL"}
    return generate()


def measure_recording(rows, workdir, label):
    """Seal a synthetic recording of ``rows`` rows, then validate its seal.

    Returns a plain dict of measured facts; the caller wraps it into a
    structured record. Raises if the runtime does not seal or validate
    exactly the requested row count (harness integrity, not a measurement).
    """
    from engineering.local_exchange import studio_recording
    if type(rows) is not int or not 1 <= rows <= MAX_ROWS:
        raise ValueError("Recording row count out of bounded range")
    path = Path(workdir) / f"{label}.jsonl"
    revision, revision_state = _source_revision()
    tracemalloc.start()
    try:
        started = time.perf_counter()
        sealed = studio_recording.record(path, [_observation_source(rows)],
                                         revision, revision_state=revision_state)
        record_seconds = time.perf_counter() - started
        started = time.perf_counter()
        page = studio_recording.query(path)
        query_seconds = time.perf_counter() - started
        _, peak_bytes = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    if sealed["rows"] != rows or page["matched"] != rows:
        raise ValueError("Recording integrity mismatch during measurement")
    return {"rows": rows, "bytes": path.stat().st_size,
            "record_seconds": round(record_seconds, 4),
            "query_seconds": round(query_seconds, 4),
            "write_rows_per_second": round(rows / record_seconds, 1),
            "seal_validation_rows_per_second": round(rows / query_seconds, 1),
            "peak_traced_python_bytes": peak_bytes,
            "recording_sha256": sealed["sha256"], "state": sealed["state"],
            "source_revision_state": revision_state}


def recording_volume_record(rows, workdir):
    facts = measure_recording(rows, workdir, "volume")
    return record_metric(
        "recording_volume", facts,
        f"Bounded Studio recording runtime sealed {rows} synthetic "
        "FUNCTIONAL_MODEL observation rows on one channel and validated the "
        "full seal, measured on the host running this harness.",
        ["Synthetic single-channel observations, not native or hardware "
         "captures; row content is uniform and compresses predictably.",
         "Peak memory is Python-traced allocation only, not whole-process "
         "resident set size.",
         "One recording at a time; concurrent recorder load is not modelled."])


def sustained_recording_record(rows, workdir):
    if type(rows) is not int or not 1 <= rows <= MAX_SUSTAINED_ROWS:
        raise ValueError("Sustained row count out of bounded range")
    facts = measure_recording(rows, workdir, "sustained")
    return record_metric(
        "sustained_recording_bounded_long_run", facts,
        f"The track's bounded maximum long-run profile: {rows} synthetic "
        "observation rows sealed and seal-validated in one continuous "
        "recording campaign on the host running this harness.",
        ["This is the bounded maximum, not a multi-hour campaign; "
         "long-duration qualification remains owner/integration scope.",
         "Synthetic single-channel workload; sustained native acquisition "
         "rates and multi-source fan-in are not exercised.",
         "Peak memory is Python-traced allocation only."])


_CHILD_TEMPLATE = """\
import json, sys, time
from engineering.local_exchange import studio_recording
path, rows, pace = sys.argv[1], int(sys.argv[2]), float(sys.argv[3])
revision, revision_state = sys.argv[4], sys.argv[5]

def source():
    for tick in range(rows):
        if pace > 0:
            time.sleep(pace)
        yield {"source": "e07-reference-host", "provider": "FUNCTIONAL_MODEL",
               "clock": "LOGICAL_TICK", "domain": "harness", "tick": tick,
               "signal": "measurement", "unit": "count", "value": tick % 1024,
               "quality": "FUNCTIONAL_MODEL"}

sealed = studio_recording.record(path, [source()], revision,
                                 revision_state=revision_state)
page = studio_recording.query(path)
if page["matched"] != rows:
    raise SystemExit("recovery validation mismatch")
print(json.dumps({"state": sealed["state"], "rows": sealed["rows"],
                  "matched": page["matched"]}))
"""


def interruption_recovery(trials=2, workdir=None, paced_rows=4000,
                          pace_seconds=0.003, kill_after_seconds=1.0,
                          recovery_rows=2000):
    """Hard-terminate a mid-recording process, then verify rejection + recovery.

    Each trial starts a child process writing a paced synthetic recording,
    terminates it hard after ``kill_after_seconds``, then verifies that
    (a) the interrupted file is rejected by the seal-validating query and
    (b) a fresh process can seal and validate a complete new recording.
    """
    if type(trials) is not int or not 1 <= trials <= MAX_TRIALS:
        raise ValueError("Trial count out of bounded range")
    if type(paced_rows) is not int or not 1 <= paced_rows <= MAX_PACED_ROWS:
        raise ValueError("Paced row count out of bounded range")
    if type(recovery_rows) is not int or not 1 <= recovery_rows <= MAX_ROWS:
        raise ValueError("Recovery row count out of bounded range")
    from engineering.local_exchange import studio_recording
    work = Path(workdir) if workdir is not None else Path(tempfile.mkdtemp(prefix="e07-interruption-"))
    work.mkdir(parents=True, exist_ok=True)
    revision, revision_state = _source_revision()
    results = []
    for trial in range(trials):
        interrupted = work / f"interrupted-{trial}.jsonl"
        child_script = _CHILD_TEMPLATE
        started = time.perf_counter()
        child = subprocess.Popen(
            [sys.executable, "-c", child_script, str(interrupted),
             str(paced_rows), str(pace_seconds), revision, revision_state],
            cwd=str(REPO_ROOT), env=_child_environment(),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        # The kill budget is wall-clock from launch. On a loaded runner that is not always
        # enough time for the child to create the recording, so the trial interrupted
        # nothing and query() refused a nonexistent path with "Invalid recording file" -
        # which the old unconditional handler booked as a correct rejection (PRD-188).
        # Confirm the child reached the recording before terminating, within its own bounded
        # ceiling, and never terminate earlier than the requested kill budget.
        deadline = started + kill_after_seconds
        ceiling = started + max(kill_after_seconds, START_CONFIRM_SECONDS)
        while not interrupted.exists() and time.perf_counter() < ceiling:
            if child.poll() is not None:
                break
            time.sleep(0.01)
        remaining = deadline - time.perf_counter()
        if remaining > 0:
            time.sleep(remaining)
        still_running = child.poll() is None
        if still_running:
            child.terminate()
        try:
            child.wait(timeout=60)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=60)
        termination_seconds = time.perf_counter() - started
        surviving_rows = 0
        if interrupted.is_file():
            with interrupted.open("rb") as stream:
                for line in stream:
                    if line.endswith(b"\n"):
                        try:
                            json.loads(line)
                        except json.JSONDecodeError:
                            break
                        surviving_rows += 1
        rejected = False
        if not interrupted.is_file():
            raise AssertionError(
                f"trial {trial}: the hard-killed child left no interrupted recording at "
                f"{interrupted}, so there was nothing for the seal-validating query to "
                "refuse; that is a trial-setup failure and must not be booked as "
                "interruption-recovery evidence")
        try:
            studio_recording.query(interrupted)
        except ValueError as error:
            if str(error) != INCOMPLETE_RECORDING_REFUSAL:
                raise AssertionError(
                    f"trial {trial}: the interrupted recording raised "
                    f"ValueError({str(error)!r}) rather than the documented "
                    f"{INCOMPLETE_RECORDING_REFUSAL!r} seal refusal, so it is not "
                    "interruption-recovery evidence") from error
            rejected = True
        recovered_path = work / f"recovered-{trial}.jsonl"
        recovery = subprocess.run(
            [sys.executable, "-c", child_script, str(recovered_path),
             str(recovery_rows), "0", revision, revision_state],
            cwd=str(REPO_ROOT), env=_child_environment(),
            capture_output=True, timeout=120, check=False)
        recovered = recovery.returncode == 0 and recovered_path.is_file()
        results.append({"trial": trial, "still_running_at_kill": still_running,
                        "termination_observed_seconds": round(termination_seconds, 4),
                        "surviving_complete_rows": surviving_rows,
                        "interrupted_file_rejected": rejected,
                        "recovered": recovered})
    value = {"trials": trials,
             "recovered": sum(1 for item in results if item["recovered"]),
             "interrupted_files_rejected": sum(1 for item in results
                                               if item["interrupted_file_rejected"]),
             "source_revision_state": revision_state,
             "results": results}
    return record_metric(
        "process_interruption_recovery", value,
        f"{trials} trial(s): a child process hard-terminating mid-recording "
        f"({paced_rows} paced rows at {pace_seconds * 1000:g} ms per row, "
        f"terminated no earlier than {kill_after_seconds:g} s after launch and only "
        f"once the child had created its recording), followed by seal-query "
        "rejection of the interrupted file and fresh-process recovery.",
        ["Recovery means a new complete recording succeeds; the runtime "
         "by design never resumes or seals an interrupted recording.",
         "Hard termination discards OS-buffered writes, so surviving rows "
         "can be far fewer than rows already produced by the child.",
         "Only hard process termination is modelled; power loss, storage "
         "failure and graceful-signal shutdown are not exercised."])


def run_campaign(*, cycles=10, rows=50000, sustained_rows=200000, trials=2,
                 workdir=None):
    """Run the full bounded campaign and return every structured record."""
    records = [record_metric(
        "host_facts", host_facts(),
        "Discoverable facts about the host executing this harness, "
        "captured at campaign start.",
        ["Facts are discovered at run time; they are not a support-matrix "
         "claim for other hosts."])]
    records.append(startup_shutdown_cycles(cycles))
    temporary = None
    try:
        if workdir is None:
            temporary = tempfile.TemporaryDirectory(prefix="e07-campaign-")
            target = temporary.name
        else:
            Path(workdir).mkdir(parents=True, exist_ok=True)
            target = str(workdir)
        records.append(recording_volume_record(rows, target))
        if sustained_rows:
            records.append(sustained_recording_record(sustained_rows, target))
        if trials:
            records.append(interruption_recovery(trials=trials, workdir=target))
    finally:
        if temporary is not None:
            temporary.cleanup()
    return records


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Bounded E07 reference-host measurement campaign.")
    parser.add_argument("--cycles", type=int, default=10)
    parser.add_argument("--rows", type=int, default=50000)
    parser.add_argument("--sustained-rows", type=int, default=200000)
    parser.add_argument("--trials", type=int, default=2)
    parser.add_argument("--workdir", default=None,
                        help="Keep recordings in this directory instead of a temp dir")
    arguments = parser.parse_args(argv)
    records = run_campaign(cycles=arguments.cycles, rows=arguments.rows,
                           sustained_rows=arguments.sustained_rows,
                           trials=arguments.trials, workdir=arguments.workdir)
    for record in records:
        print(json.dumps(record, sort_keys=True, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())