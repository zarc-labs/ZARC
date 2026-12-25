"""Virtual Hardware Lab entry point with distinct host and native modes.

The default host workflow walks the staged inventory without running targets.
The explicit native-p01 mode delegates to the existing revision-bound, five-node
P01 Renode/QEMU runner; it does not substitute host observations for guest data.
Full acceptance remains governed by simulation/virtual-lab/verification/p01_gate.py.
"""
# SPDX-License-Identifier: Apache-2.0
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]

# Support the documented direct script invocation and the canonical module route.
# The guard is what keeps the import side-effect free: ROOT is derived from the
# source layout, so inside an installed wheel it names a path that does not exist
# and inserting it on every import would rewrite the consumer's import path.
if not __package__:
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.insert(0, str(ROOT))

from engineering.local_exchange.serialization import sha256_file  # late import: the path is prepared above
from engineering.output_policy import Refusal, is_checkout

WORKFLOW = "VHL-HOST-WORKFLOW"
LIMITATION = ("Host model workflow only. No emulator was started, no target instruction "
              "executed, and no guest observation was collected.")
STAGE_MAGIC = {".elf": b"\x7fELF", ".bin": b"\x7fELF", ".hex": b":"}
MAX_STAGE = 256 * 1024 * 1024
CRITERIA = ("inventory_loaded", "firmware_staged", "firmware_identity_recorded",
            "topology_defined", "evidence_collected", "verdict_emitted")
STAGED_SUFFIX = ".bin"


def fail(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(path):
    """Shared file identity helper; hashing staged bytes proves nothing about execution."""
    return sha256_file(path)


def head_commit():
    """The commit the evidence is bound to, refused namingly when there is no repository to bind to.

    ``ROOT`` is layout-derived, so on an installed wheel it names a directory that holds no Git index;
    the raw ``CalledProcessError`` from ``git rev-parse`` was what `zarc simulation run` printed there.
    """
    if not is_checkout(ROOT):
        raise Refusal("simulation/virtual-lab", "the run binds its evidence to a repository commit "
                      "and reads simulation/virtual-lab/inventory from the repository, which the "
                      "installed wheel does not ship",
                      expected="a full Git checkout of ZARC run from its root, or "
                               "engineering.output_policy.CHECKOUT_ROOT set to one")
    try:
        value = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                                        text=True).strip()
    except subprocess.CalledProcessError as error:
        raise Refusal("simulation/virtual-lab", "git rev-parse HEAD failed in " + str(ROOT),
                      expected="a Git checkout the README.md quickstart describes; git answered "
                               + str(error.stderr or error.returncode)) from error
    fail(len(value) == 40 and all(c in "0123456789abcdef" for c in value), "invalid HEAD")
    return value


class VirtualECU:
    """Inventory entry plus host-side staging bookkeeping."""

    def __init__(self, instance):
        self.ecu_id = instance["id"]
        self.role = instance["role"]
        self.processor = instance["processor"]
        self.staged_path = None
        self.staged_sha256 = None
        self.staging_status = "NOT_STAGED"
        self.boot_status = "NOT_RUN"

    def stage(self, path):
        """Hash a staged image and check it looks like firmware, nothing more."""
        # A failed restaging must not leave the previous file marked STAGED.
        self.staged_path = None
        self.staged_sha256 = None
        self.staging_status = "NOT_STAGED"
        fail(path.is_file() and not path.is_symlink(), f"not a regular file: {path}")
        size = path.stat().st_size
        fail(0 < size <= MAX_STAGE, f"staged image empty or oversized: {path}")
        suffix = path.suffix.lower()
        # Only image types with a defined signature can be staged; an unlisted
        # extension is refused rather than silently accepted.
        fail(suffix in STAGE_MAGIC, f"no image signature defined for {path.name}: {path}")
        with path.open("rb") as stream:
            head = stream.read(8)
        if not head.startswith(STAGE_MAGIC[suffix]):
            # A placeholder blob is a text stub, not a loadable image.
            raise ValueError(f"staged file is not a {suffix} image: {path}")
        self.staged_path = path
        self.staged_sha256 = digest(path)
        self.staging_status = "STAGED"

    def to_dict(self):
        return {"ecu_id": self.ecu_id, "role": self.role, "processor": self.processor,
                "execution_layer": WORKFLOW, "staged_path": str(self.staged_path)
                if self.staged_path else None, "staged_sha256": self.staged_sha256,
                "staging_status": self.staging_status, "boot_status": self.boot_status,
                "boot_reason": LIMITATION}


class VirtualHardwareLab:
    """Records the workflow stages a real VHL run would traverse."""

    def __init__(self, inventory_path):
        self.inventory_path = inventory_path
        self.source_commit = head_commit()
        self.ecus = {}
        self.network_topology = {}
        self.log = []
        self.verdict = "NOT RUN"
        if inventory_path.is_file():
            data = json.loads(inventory_path.read_text(encoding="utf-8"))
            for instance in data.get("instances", []):
                ecu = VirtualECU(instance)
                self.ecus[ecu.ecu_id] = ecu
        self._note("inventory_loaded", {"ecu_count": len(self.ecus),
                                        "inventory": str(inventory_path),
                                        "source_commit": self.source_commit})

    def _note(self, event, payload):
        self.log.append({"event": event, "timestamp": time.time(),
                         "execution_layer": WORKFLOW, **payload})

    def stage_firmware(self, firmware_dir):
        results = {}
        for ecu_id, ecu in self.ecus.items():
            path = firmware_dir / f"{ecu_id.lower()}{STAGED_SUFFIX}"
            try:
                ecu.stage(path)
                results[ecu_id] = True
            except (OSError, ValueError) as error:
                results[ecu_id] = False
                self._note("firmware_stage_rejected", {"ecu_id": ecu_id, "reason": str(error)})
        self._note("firmware_staged", {"results": results, "directory": str(firmware_dir)})
        return results

    def load_topology(self, topology_dir):
        self.network_topology = {}
        for path in sorted(topology_dir.glob("*.json")) if topology_dir.is_dir() else []:
            self.network_topology[path.name] = json.loads(path.read_text(encoding="utf-8"))
        self._note("topology_defined", {"files": sorted(self.network_topology),
                                        "networks_executed": 0})
        return sorted(self.network_topology)

    def boot_all(self):
        """No emulator is attached here, so nothing boots."""
        self._note("ecu_boot", {"requested": len(self.ecus), "booted": 0,
                                "status": "NOT_RUN", "reason": LIMITATION})
        return {ecu_id: "NOT_RUN" for ecu_id in self.ecus}

    def execute_campaign(self, ticks=10):
        staged = [e for e in self.ecus.values() if e.staging_status == "STAGED"]
        for tick in range(ticks):
            self._note("workflow_tick", {"tick": tick, "ecu_count": len(staged),
                                         "guest_instructions_executed": 0})
        self.verdict = "NOT RUN"
        self._note("campaign_complete", {"ticks": ticks, "verdict": self.verdict,
                                         "native_executions": 0, "reason": LIMITATION})
        return {"workflow_ticks": ticks, "ecus_staged": len(staged),
                "native_executions": 0, "verdict": self.verdict}

    def criteria(self):
        staged = [e for e in self.ecus.values() if e.staging_status == "STAGED"]
        return {
            "inventory_loaded": bool(self.ecus),
            "firmware_staged": len(staged) == len(self.ecus) and bool(self.ecus),
            "firmware_identity_recorded": all(e.staged_sha256 for e in staged) and bool(staged),
            "topology_defined": bool(self.network_topology),
            "evidence_collected": len(self.log) > 0,
            "verdict_emitted": self.verdict != "NOT RUN",
        }

    def report(self):
        criteria = self.criteria()
        return {"schema": "zarc.vhl-evidence/2", "execution_layer": WORKFLOW,
                "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "source_commit": self.source_commit, "limitation": LIMITATION,
                "ecu_count": len(self.ecus),
                "ecus": {k: v.to_dict() for k, v in sorted(self.ecus.items())},
                "topology_files": sorted(self.network_topology), "workflow_log": self.log,
                "workflow_criteria": criteria,
                "workflow_criteria_met": f"{sum(criteria.values())}/{len(criteria)}",
                "operational_criteria_met": "0/6",
                "virtual_execution": "NOT RUN", "native_binaries_executed": 0,
                "binary_identity_verified": False,
                "full_virtual_acceptance": "BLOCKED", "physical_acceptance": "NOT RUN",
                "product_acceptance": "NOT RUN", "acceptance": "NOT RUN"}


def host_main(out=None, firmware_dir=None, dry_run=False):
    """Walk the host workflow; write only where the caller pointed the evidence.

    Without options the historical in-checkout location is kept so the published
    walkthrough stays reproducible. ``--out`` relocates the run and namespaces it
    per run id, ``--dry-run`` writes nothing at all.
    """
    print(f"=== ZARC Virtual Hardware Lab - {WORKFLOW} ===")
    print(f"{LIMITATION}\n")
    vhl = VirtualHardwareLab(ROOT / "simulation/virtual-lab/inventory/ecu-instances.json")
    print(f"Inventory: {len(vhl.ecus)} ECUs loaded")
    for ecu in vhl.ecus.values():
        print(f"  - {ecu.ecu_id}: {ecu.role} ({ecu.processor})")

    # The random suffix keeps two runs inside the same second in separate
    # namespaces, so an evidence directory can never be silently overwritten.
    run_id = f"{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}-{os.urandom(3).hex()}"
    evidence_root = Path(out) if out is not None else ROOT / "build"
    staged_from = Path(firmware_dir) if firmware_dir is not None else ROOT / "build/vhl-firmware"
    # A caller-chosen --out is namespaced per run so two runs over the same
    # revision cannot overwrite each other's evidence.
    run_directory = evidence_root / run_id if out is not None else evidence_root
    target = run_directory / "vhl-evidence.json"

    staged = vhl.stage_firmware(staged_from)
    print(f"\nFirmware staged: {sum(staged.values())}/{len(vhl.ecus)} (host staging only)")
    for ecu_id, ok in staged.items():
        print(f"  {'[STAGED]' if ok else '[NOT STAGED]'} {ecu_id}")
    vhl.load_topology(ROOT / "simulation/virtual-lab/topology")
    booted = vhl.boot_all()
    # No state other than NOT_RUN is reachable without an emulator, so nothing is
    # counted as booted; the NOT_RUN tally is what this run actually establishes.
    not_run = sum(1 for state in booted.values() if state == "NOT_RUN")
    print(f"ECUs booted: 0/{len(vhl.ecus)} ({not_run} reported NOT_RUN; no emulator attached)")
    campaign = vhl.execute_campaign(ticks=10)
    print(f"Campaign: {campaign['workflow_ticks']} host workflow ticks, "
          f"{campaign['native_executions']} native executions, verdict {campaign['verdict']}")

    print("\n--- Workflow criteria (host model, not VHL acceptance) ---")
    criteria = vhl.criteria()
    for name in CRITERIA:
        print(f"  {'[EXERCISED]' if criteria[name] else '[NOT ESTABLISHED]'} {name}")
    report = vhl.report()
    report["run_id"] = run_id
    report["dry_run"] = bool(dry_run)
    report["firmware_directory"] = str(staged_from)
    report["evidence_path"] = str(target)
    if dry_run:
        print(f"\nDRY RUN (nothing written): would write {target}")
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")
        print(f"\nWorkflow record: {target}")
    print("Virtual execution NOT RUN; full virtual acceptance BLOCKED; "
          "physical acceptance NOT RUN.")
    # A run that executed no target software cannot exit as success.
    return 1 if report["virtual_execution"] == "NOT RUN" else 0


HOST_USAGE = ("VHL: [host] [--out DIR] [--firmware-dir DIR] [--dry-run]"
              " | native-p01 --source PATH --commit SHA --output PATH "
              "[--second-output PATH] [--scenario PATH | --project PATH] [--timeout SECONDS]")


def host_options(argv):
    """Parse the host-mode options, returning only what the caller explicitly chose.

    An empty option set means ``host_main()`` with no arguments, which is the
    dispatch shape the regression tests pin for a bare `host` invocation.
    """
    parser = argparse.ArgumentParser(prog="VHL host", description=HOST_USAGE, add_help=False)
    parser.add_argument("--out", metavar="DIR", default=None)
    parser.add_argument("--firmware-dir", metavar="DIR", default=None)
    parser.add_argument("--dry-run", action="store_true")
    options, unknown = parser.parse_known_args(list(argv))
    fail(not unknown, f"unknown host options: {' '.join(unknown)}")
    supplied = {"out": options.out, "firmware_dir": options.firmware_dir,
                "dry_run": options.dry_run if options.dry_run else None}
    return {name: value for name, value in supplied.items() if value is not None}


def main(argv=None):
    """No implicit native execution or fallback after a native-mode failure."""
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] == "host":
        try:
            options = host_options(args[1:])
        except ValueError as error:
            print(f"VHL: {error}", file=sys.stderr)
            return 2
        return host_main(**options)
    if args in (["-h"], ["--help"]):
        print(HOST_USAGE)
        print("--out namespaces the evidence document per run id; --dry-run writes nothing.")
        print("Host is staging only; native-p01 requires the existing provisioned, isolated native runner.")
        return 0
    if args[0] == "native-p01":
        from engineering.simulation.p01_demo import main as native_main
        return native_main(args[1:])
    print("VHL: unknown mode or host arguments; use --help", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
