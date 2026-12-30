#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
#
# ZARC local virtual hardware lab: one container, one command, every step
# logged. Each subcommand is a named step; a step is teed to
# ${RUN}/logs/<step>.log, timed, and appended to ${RUN}/steps.tsv, so the
# console, the retained logs, the HTML report and the exit status can never
# disagree about what ran.
#
# The steps only ever invoke the repository's own tooling
# (simulation/renode/lab.py, simulation/virtual-lab/**, src/engineering/**).
# Nothing here re-implements a check, and nothing here upgrades a verdict:
# SIL development evidence is reported as SIL development evidence.

set -uo pipefail

REPO=${LAB_REPO:-/lab/repo}
OUT=${LAB_OUT:-/lab/out}
PUBLISH=${LAB_PUBLISH:-/lab/published}
RUN=${LAB_RUN:-${OUT}/run}
LOGS=${RUN}/logs
STEPS=${RUN}/steps.tsv
WS=${ZEPHYR_WORKSPACE:-/opt/zephyr-workspace}
SDK=${ZEPHYR_SDK_INSTALL_DIR:-/opt/zephyr-sdk}
RENODE=${RENODE_HOME:-/opt/renode}
PORTAL_PORT=${LAB_PORTAL_PORT:-8080}

PERIPHERALS=(gpio pwm watchdog can adc ethernet can-network canfd flash i2c spi
             adc-voltage pwm-duty canfd-peer integrated)

# Steps that record a measured verdict instead of reporting their own success.
# The completion dashboard exits 1 when the VHL scope is not complete, which is
# the honest baseline here: the run measured it, the answer is BLOCKED. Such an
# exit is reported as OBSERVED and still shown with its code; only a step that
# cannot measure at all (rc 2 or worse) fails the campaign.
OBSERVATIONS=(completion)

# Preparation failures are fatal; a step's own exit code is a measurement.
# `set -e` is deliberately NOT added to the preamble above: run_step runs the step as a
# bare pipeline (`"$@" 2>&1 | tee -a "$log"`) whose non-zero status is the observation
# this script exists to retain, and run_steps calls it as a plain statement, so errexit
# would turn an OBSERVED rc=1 (the completion dashboard, see OBSERVATIONS) into an
# aborted campaign. The statements that are not the runner are instead each guarded:
# a die() where there is no evidence left to report, and an && chain inside a step body
# so a broken preparation becomes that step's own recorded failure.
QUICK_STEPS=(doctor p01-host vhl-host trace smoke target-boot session
             vehicle-campaign studio completion portal report)
COMPLETE_STEPS=(doctor p01-host vhl-host trace smoke matrix vehicle p01-network
                target-boot session vehicle-campaign studio completion portal report)

say() { printf '%s\n' "$*"; }
die() { printf 'lab: %s\n' "$*" >&2; exit 2; }

is_observation() {
    local candidate
    for candidate in "${OBSERVATIONS[@]}"; do
        [[ "$candidate" == "$1" ]] && return 0
    done
    return 1
}

# Remove a directory, but only ever below the run directory. The directory is
# left absent on purpose: most lab tools refuse to overwrite an existing
# output and create their own tree instead.
reset_dir() {
    case "${1:-}" in
        "${RUN}"/*) ;;
        *) die "refusing to reset '${1:-}' outside ${RUN}" ;;
    esac
    rm -rf -- "$1" || die "cannot reset ${1} out of ${RUN}"
    mkdir -p -- "$(dirname -- "$1")" || die "cannot recreate the parent of ${1}"
}

run_step() {
    local name=$1
    shift
    local log=${LOGS}/${name}.log
    local started took rc begin
    mkdir -p -- "$LOGS" || die "cannot create the step log directory ${LOGS}"
    started=$(date -u +%Y-%m-%dT%H:%M:%SZ)
    printf '\n===== %s  %s =====\n' "$name" "$started" | tee -a "$log"
    begin=${SECONDS}
    "$@" 2>&1 | tee -a "$log"
    rc=${PIPESTATUS[0]}
    took=$((SECONDS - begin))
    # The ledger is the run: finish reads ${STEPS} for its verdict, so an append that
    # fails must not leave a campaign that counts zero steps and exits zero.
    printf '%s\t%s\t%s\t%s\t%s\n' "$name" "$rc" "$took" "$started" "$*" >>"$STEPS" ||
        die "cannot record the ${name} step in ${STEPS}"
    if ((rc == 0)); then
        printf -- '----- %s: PASS (%ss) -----\n' "$name" "$took" | tee -a "$log"
    else
        printf -- '----- %s: FAIL rc=%s (%ss) -----\n' "$name" "$rc" "$took" | tee -a "$log"
    fi
    return "$rc"
}

# --------------------------------------------------------------------------
# Steps
# --------------------------------------------------------------------------

step_doctor() {
    python3 - "$RUN/doctor.json" <<'PY'
import json
import os
import pathlib
import subprocess
import sys
import time

repo = pathlib.Path(os.environ.get("LAB_REPO", "/lab/repo"))
ws = pathlib.Path(os.environ.get("ZEPHYR_WORKSPACE", "/opt/zephyr-workspace"))
sdk = pathlib.Path(os.environ.get("ZEPHYR_SDK_INSTALL_DIR", "/opt/zephyr-sdk"))
renode = pathlib.Path(os.environ.get("RENODE_HOME", "/opt/renode"))


def first_line(command, cwd=None):
    try:
        done = subprocess.run(command, cwd=cwd, text=True, capture_output=True,
                              timeout=180)
    except (OSError, subprocess.SubprocessError) as error:
        return f"unavailable ({error})"
    text = ((done.stdout or "") + (done.stderr or "")).strip().splitlines()
    if not text:
        return f"exit {done.returncode}"
    return text[0].strip()


def self_version():
    try:
        return first_line([sys.executable, "-c", "import sys;print(sys.version.split()[0])"])
    except Exception:  # noqa: BLE001 - doctor must never abort on one probe
        return "unknown"


tools = {
    "python": self_version(),
    "west": first_line(["west", "--version"]),
    "cmake": first_line(["cmake", "--version"]),
    "ninja": first_line(["ninja", "--version"]),
    "host cc": first_line(["cc", "--version"]),
    "renode": first_line([str(renode / "renode"), "--version"]),
    "renode-test": "present" if (renode / "renode-test").is_file() else "missing",
    "robot framework": first_line(
        [sys.executable, "-c", "import robot;print(robot.version.VERSION)"]),
}

sdk_version_file = sdk / "sdk_version"
paths = {
    "source checkout": repo / ".git",
    "zephyr tree": ws / "zephyr" / "CMakeLists.txt",
    "zephyr sdk": sdk,
    "arm-zephyr-eabi-gcc": sdk / "arm-zephyr-eabi" / "bin" / "arm-zephyr-eabi-gcc",
    "renode": renode / "renode",
}
missing = sorted(name for name, path in paths.items() if not path.exists())
sdk_version = (sdk_version_file.read_text(encoding="utf-8").strip()
               if sdk_version_file.is_file() else "missing")

commit = first_line(["git", "-C", str(repo), "rev-parse", "HEAD"])
zephyr_commit = first_line(["git", "-C", str(ws / "zephyr"), "rev-parse", "HEAD"])
image = "unknown"
version_file = pathlib.Path("/opt/image-version")
if version_file.is_file():
    image = " ".join(version_file.read_text(encoding="utf-8").split())

report = {
    "schema": "zarc.local-lab-doctor/1",
    "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    "image": image,
    "source_commit": commit,
    "zephyr_commit": zephyr_commit,
    "zephyr_sdk_version": sdk_version,
    "tools": tools,
    "missing": missing,
    "ok": not missing and sdk_version == "0.17.2",
}
pathlib.Path(sys.argv[1]).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

print(f"{'image':22} {image}")
print(f"{'source commit':22} {commit}")
print(f"{'zephyr commit':22} {zephyr_commit}")
print(f"{'zephyr sdk':22} {sdk_version}")
for name, value in tools.items():
    print(f"{name:22} {value}")
for name in missing:
    print(f"MISSING                {name}")
raise SystemExit(0 if report["ok"] else 1)
PY
}

# The host-only regression suite the repository runs before provisioning any
# emulator (verify-renode.yml, job p01-host).
step_p01_host() {
    local bin=${RUN}/p01-host/bin
    mkdir -p -- "$bin" &&
    cc -std=c11 -Wall -Wextra -Werror -pedantic \
        src/runtime/core/applications/p01-network/test_protocol.c -o "$bin/protocol" &&
    "$bin/protocol" &&
    cc -std=c11 -Wall -Wextra -Werror -pedantic \
        src/runtime/core/applications/p01-network/test_thermal.c -o "$bin/thermal" &&
    "$bin/thermal" &&
    cc -std=c11 -Wall -Wextra -Werror -pedantic \
        src/runtime/core/applications/p01-network/test_feedback.c -o "$bin/feedback" &&
    "$bin/feedback" &&
    cc -std=c11 -Wall -Wextra -Werror -pedantic -I src/runtime/core/include \
        src/runtime/core/applications/p01-network/test_diagnostic_journal.c -o "$bin/journal" &&
    "$bin/journal" &&
    cc -std=c11 -Wall -Wextra -Werror -pedantic -I src/runtime/core/include \
        src/runtime/core/applications/p01-hpc/test_diagnostic_file.c -o "$bin/journal-file" &&
    "$bin/journal-file" &&
    cc -std=c11 -Wall -Wextra -Werror -pedantic \
        src/runtime/core/applications/p01-network/test_grant.c -o "$bin/grant" &&
    "$bin/grant" &&
    cc -std=c11 -Wall -Wextra -Werror -pedantic \
        src/runtime/core/applications/p01-network/test_recovery.c -o "$bin/recovery" &&
    "$bin/recovery" &&
    python3 simulation/virtual-lab/models/vehicle-plant/test_p01_vehicle.py &&
    python3 simulation/renode/test_p01_feedback.py &&
    python3 simulation/renode/test_p01_plant.py &&
    python3 simulation/renode/test_p01_plant_oracle.py &&
    python3 simulation/renode/test_p01_hpc_oracle.py &&
    python3 simulation/virtual-lab/verification/test_p01_gate.py &&
    python3 simulation/virtual-lab/verification/test_p01_metrics.py &&
    python3 simulation/virtual-lab/verification/test_p01_replay.py &&
    python3 simulation/virtual-lab/verification/test_p01_physical.py &&
    python3 simulation/virtual-lab/verification/test_p01_observations.py &&
    python3 -m unittest discover -s tests -t . -p 'test_vhl_infrastructure.py' -v &&
    python3 -m unittest discover -s tests -t . -p 'test_vhl_trace.py' -v &&
    python3 -m unittest discover -s tests -t . -p 'test_vhl_observation.py' -v &&
    python3 -m unittest discover -s tests -t . -p 'test_vhl_orchestrator.py' -v &&
    python3 -m unittest discover -s tests -t . -p 'test_vhl_integrity.py' -v &&
    python3 -m unittest discover -s simulation/virtual-lab/target-boot -p 'test_*.py' -v
}

# The portable firmware and vehicle-model checks from verify-vhl-target-boot.yml
# (job host), including the two C unit binaries.
step_vhl_host() {
    local bin=${RUN}/vhl-host/bin
    mkdir -p -- "$bin" &&
    cc -std=c11 -Wall -Wextra -Werror -pedantic \
        simulation/virtual-lab/target-boot/firmware/test_role_service.c \
        simulation/virtual-lab/target-boot/firmware/src/role_service.c -o "$bin/role-service" &&
    "$bin/role-service" &&
    cc -std=c11 -Wall -Wextra -Werror -pedantic \
        simulation/virtual-lab/target-boot/firmware/test_session_protocol.c \
        simulation/virtual-lab/target-boot/firmware/src/session_protocol.c -o "$bin/session-protocol" &&
    "$bin/session-protocol" &&
    python3 simulation/virtual-lab/models/vehicle-plant/test_p01_auxiliary.py &&
    python3 simulation/virtual-lab/models/vehicle-plant/test_p01_shared_auxiliary.py &&
    python3 simulation/virtual-lab/models/vehicle-plant/test_p01_vehicle_networks.py &&
    python3 simulation/virtual-lab/models/vehicle-plant/test_p01_vehicle_lab.py &&
    python3 simulation/virtual-lab/visualization/test_vehicle_observations.py &&
    python3 simulation/virtual-lab/verification/test_p01_images.py
}

step_trace() {
    reset_dir "$RUN/trace"
    python3 -m engineering.tooling.simulation.trace_vhl_verification \
        --scenarios simulation/virtual-lab/scenarios \
        --out "$RUN/trace/vhl-trace.json"
}

step_smoke() {
    reset_dir "$RUN/renode-smoke"
    python3 simulation/renode/lab.py --case smoke \
        --zephyr-workspace "$WS" --renode "$RENODE" --sdk "$SDK" \
        --output "$RUN/renode-smoke"
}

step_matrix() {
    local args=() case
    for case in "${PERIPHERALS[@]}"; do args+=(--case "$case"); done
    reset_dir "$RUN/renode-matrix"
    python3 simulation/renode/lab.py "${args[@]}" \
        --zephyr-workspace "$WS" --renode "$RENODE" --sdk "$SDK" \
        --output "$RUN/renode-matrix"
}

step_vehicle() {
    reset_dir "$RUN/renode-vehicle"
    python3 simulation/renode/lab.py --case vehicle-baseline --case vehicle-revised \
        --zephyr-workspace "$WS" --renode "$RENODE" --sdk "$SDK" \
        --output "$RUN/renode-vehicle"
}

# The connected native campaign of verify-renode.yml: the four ZARC runtime
# applications (front, rear, body, power) are built once, executed together on
# two CAN FD segments plus the Ethernet switch, closed through the ADC/PWM
# thermal plane, then repeated from a fresh simulator so the logical replay can
# be compared. Only the repository's own scripts and suites run here.
# The five-node variant additionally needs a Buildroot ARM64 guest and a TAP
# bridge; it stays in verify-renode.yml and is named as not run, never skipped
# silently.
step_p01_network() {
    local out=${RUN}/p01-network
    reset_dir "$out"
    # reset_dir leaves the leaf absent so tools can create their own tree; this
    # step tees its console into it, so the directory is made here.
    mkdir -p -- "$out" &&
    # build-p01-network.sh writes into the repository's build/ tree, which is
    # excluded from the image, so a stale tree can only come from an earlier
    # step of this run.
    rm -rf -- "$REPO/build/p01-network" "$REPO/build/p01-network-evidence" \
              "$REPO/build/p01-plant-evidence" "$REPO/build/p01-replay-plant" \
              "$REPO/build/p01-network-results" "$REPO/build/p01-replay-results" \
              "$REPO/robot_output.xml" &&
    (
        cd "$WS" && bash "$REPO/simulation/renode/build-p01-network.sh"
    ) &&
    cd "$REPO" &&
    sha256sum -c build/p01-network-evidence/images.sha256 &&
    mkdir -p -- build/p01-network-results build/p01-replay-results &&
    renode-test --results-dir build/p01-network-results --include embedded \
        simulation/renode/p01-network.robot 2>&1 | tee "$out/console.log" &&
    test -s robot_output.xml &&
    mv robot_output.xml build/p01-network-results/robot_output.xml &&
    sha256sum -c build/p01-network-evidence/images.sha256 &&
    rm -f robot_output.xml &&
    renode-test --results-dir build/p01-replay-results --include plant-replay \
        --variable "PLANT_OUT:$REPO/build/p01-replay-plant" \
        simulation/renode/p01-network.robot 2>&1 | tee "$out/replay-console.log" &&
    test -s robot_output.xml &&
    mv robot_output.xml build/p01-replay-results/robot_output.xml &&
    python3 simulation/virtual-lab/verification/p01_replay.py \
        build/p01-plant-evidence/embedded/grants.jsonl \
        build/p01-replay-plant/embedded/grants.jsonl | tee "$out/replay.json" &&
    sha256sum -c build/p01-network-evidence/images.sha256 &&
    cp build/p01-network-results/robot_output.xml "$out/robot_output.xml" &&
    cp build/p01-replay-results/robot_output.xml "$out/replay-robot_output.xml" &&
    mkdir -p -- "$out/plant" &&
    cp build/p01-plant-evidence/embedded/grants.jsonl "$out/plant/embedded-grants.jsonl" &&
    cp build/p01-replay-plant/embedded/grants.jsonl "$out/plant/replay-grants.jsonl" &&
    cp build/p01-plant-evidence/embedded/*.uart "$out/plant/" &&
    cp build/p01-network-evidence/images.sha256 \
       build/p01-network-evidence/source-commit.txt "$out/"
}

step_target_boot() {
    reset_dir "$RUN/target-boot"
    python3 simulation/virtual-lab/target-boot/run.py \
        --workspace "$WS" --sdk "$SDK" --out "$RUN/target-boot"
}

step_session() {
    reset_dir "$RUN/session"
    python3 simulation/virtual-lab/target-boot/session.py \
        --targets "$RUN/target-boot" --workspace "$WS" --sdk "$SDK" \
        --commit "$(git -C "$REPO" rev-parse HEAD)" --out "$RUN/session"
}

step_vehicle_campaign() {
    reset_dir "$RUN/vehicle-campaign"
    python3 simulation/virtual-lab/target-boot/vehicle_campaign.py \
        --targets "$RUN/target-boot" --workspace "$WS" --sdk "$SDK" \
        --commit "$(git -C "$REPO" rev-parse HEAD)" --out "$RUN/vehicle-campaign"
}

step_studio() {
    reset_dir "$RUN/studio"
    python3 simulation/virtual-lab/visualization/vehicle_observations.py \
        --trace "$RUN/vehicle-campaign/vehicle.jsonl" \
        --snapshot "$RUN/studio/studio.json"
}

step_completion() {
    # The tool requires its output under build/, so retain it there and copy
    # the JSON next to the rest of the run evidence. Its exit code is kept: 1
    # means the dashboard measured the scope and it is not complete, and the
    # evidence has to survive that verdict rather than be dropped with it.
    mkdir -p -- "$RUN/completion" ||
        die "cannot create the completion evidence directory ${RUN}/completion"
    local rc=0
    python3 -m engineering.tooling.simulation.vhl_completion_dashboard \
        --vhl-dir simulation/virtual-lab --out build/vhl-completion.json || rc=$?
    if [[ -f build/vhl-completion.json ]]; then
        cp build/vhl-completion.json "$RUN/completion/vhl-completion.json"
    fi
    if ((rc == 1)); then
        say "completion: measured; verdict retained in completion/vhl-completion.json"
    fi
    return "$rc"
}

step_portal() {
    reset_dir "$RUN/site"
    python3 -m engineering publication build --output "$RUN/site" &&
    python3 -m engineering publication verify "$RUN/site"
}

step_report() {
    python3 /lab/lab_report.py --run "$RUN" --publish "$PUBLISH"
}

# --------------------------------------------------------------------------
# Modes
# --------------------------------------------------------------------------

run_steps() {
    local name
    for name in "$@"; do
        run_step "$name" "step_${name//-/_}"
    done
}

finish() {
    local failed=0 total=0 observed=0 name rc took started command verdict
    say ""
    say "=============================================================="
    printf '%-18s %-6s %8s\n' STEP RESULT SECONDS
    if [[ -s "$STEPS" ]]; then
        while IFS=$'\t' read -r name rc took started command; do
            total=$((total + 1))
            verdict=PASS
            if [[ "$rc" != 0 ]]; then
                if [[ "$rc" == 1 ]] && is_observation "$name"; then
                    verdict=OBSERVED
                    observed=$((observed + 1))
                else
                    verdict=FAIL
                    failed=$((failed + 1))
                fi
            fi
            printf '%-18s %-6s %8s\n' "$name" "$verdict" "$took"
        done <"$STEPS"
    fi
    say "=============================================================="
    say "run directory   ${RUN}"
    say "step logs       ${LOGS}/<step>.log"
    say "dashboard       ${RUN}/index.html"
    say "published copy  ${PUBLISH}"
    say ""
    say "Need the dashboard?  lab serve; open retained traces with ZARC-Studio."
    say "Steps run: ${total}, failed: ${failed}, observed: ${observed}"
    [[ "$failed" == 0 ]]
}

publish_run() {
    # The run directory retains full source worktrees and ELF builds; only the
    # reports, logs and summaries are copied to a host bind mount.
    [[ -d "$PUBLISH" ]] || return 0
    # A failed clear is not cosmetic. The copy below is additive, so evidence from an earlier
    # run survives into the directory `finish` advertises as this run's published copy, and the
    # console cannot disagree about what ran.
    if ! find "$PUBLISH" -mindepth 1 -delete; then
        printf 'lab: could not clear %s before publishing\n' "$PUBLISH" >&2
        return 1
    fi
    # The preamble carries pipefail, so either half of this pipeline failing fails the pipeline;
    # the status is captured with `||` because a bare `local status; status=$?` would read the
    # status of the declaration instead (measured while writing this guard).
    local status=0
    tar -C "$RUN" --exclude=checkout --exclude=build --exclude='*.elf' \
        --no-same-owner --no-same-permissions -cf - . |
        tar -C "$PUBLISH" --no-same-owner --no-same-permissions -xf - || status=$?
    if ((status != 0)); then
        printf 'lab: publishing %s to %s failed (rc %s)\n' "$RUN" "$PUBLISH" "$status" >&2
    fi
    return "$status"
}

serve() {
    mkdir -p -- "$RUN" || die "cannot create the run directory ${RUN}"
    # The dashboard is the entire product of this mode. Measured before the guard was added: a
    # `step_report` that exited 2 still let the banner print and the server start, so the
    # container advertised two URLs into a directory with nothing rendered in it.
    [[ -f "$RUN/index.html" ]] || step_report ||
        die "cannot render the dashboard at ${RUN}/index.html; there is nothing to serve"
    [[ -f "$RUN/index.html" ]] ||
        die "the report step exited successfully without producing ${RUN}/index.html"
    say "Vehicle observation UI is maintained in ZARC-Studio; open the retained trace with its viewer on the host."
    say "dashboard       http://localhost:${PORTAL_PORT}/"
    say "portal          http://localhost:${PORTAL_PORT}/site/"
    exec python3 -m http.server "$PORTAL_PORT" --bind 0.0.0.0 --directory "$RUN"
}

usage() {
    cat <<'USAGE'
ZARC virtual hardware lab.

  lab doctor         toolchain identity and pinned-revision report
  lab p01-host       host regression suite from verify-renode.yml
  lab vhl-host       portable firmware + vehicle model checks
  lab trace          requirement -> scenario -> clause trace
  lab smoke          one Renode smoke case (nucleo_h743zi)
  lab matrix         all fifteen Renode peripheral cases
  lab vehicle        both Renode vehicle variants + exchange
  lab p01-network    four connected native ECUs + closed-loop thermal replay
  lab target-boot    three native ECU boot probes (QEMU)
  lab session        concurrent native role sessions
  lab vehicle-campaign  native roles coupled to the vehicle model
  lab studio         retained vehicle studio snapshot
  lab completion     VHL completion dashboard (12 criteria)
  lab portal         build and verify the public portal
  lab report         render index.html from the retained run
  lab quick          fast campaign (no peripheral matrix)
  lab all            complete campaign (everything)
  lab serve          serve the product dashboard on 8080
  lab shell          interactive shell in the lab image
USAGE
}

campaign() {
    : >"$STEPS" || die "cannot open the step ledger ${STEPS}"
    run_steps "$@"
    local rc=0
    finish || rc=1
    # Retaining evidence inside the container is not delivery. `finish` prints ${PUBLISH} as the
    # run's published copy, so a publication that failed has to reach the exit status; the
    # `|| true` this replaces discarded it, which let a campaign exit 0 having published nothing.
    local published=0
    publish_run || published=$?
    if ((published != 0)); then
        printf 'lab: the steps ran but the evidence was not published to %s\n' "$PUBLISH" >&2
        ((rc == 0)) && rc=1
    fi
    exit "$rc"
}

main() {
    local mode=${1:-all}
    case "$mode" in
        -h|--help|help) usage; exit 0 ;;
    esac
    [[ -d "$REPO" ]] || die "no source checkout at ${REPO}"
    mkdir -p -- "$LOGS" || die "cannot create the run log directory ${LOGS}"
    cd "$REPO" || die "cannot enter ${REPO}"
    case "$mode" in
        doctor|p01-host|vhl-host|trace|smoke|matrix|vehicle|p01-network|target-boot|\
session|vehicle-campaign|studio|completion|portal|report)
            campaign "$mode"
            ;;
        quick)
            campaign "${QUICK_STEPS[@]}"
            ;;
        all|full)
            campaign "${COMPLETE_STEPS[@]}"
            ;;
        serve) serve ;;
        shell) exec bash ;;
        *) usage; exit 2 ;;
    esac
}

main "$@"
