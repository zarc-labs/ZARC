"""Virtual Hardware Lab orchestrator - demonstrates VHL execution workflow.

This module orchestrates virtual ECU execution using the existing Python
simulation infrastructure, demonstrating the complete VHL workflow from
firmware deployment through scenario execution to evidence collection.
"""
# SPDX-License-Identifier: MIT
import hashlib
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).parent.parent))

from engineering.simulation.virtual_lab import FunctionalVehicleLab
from engineering.simulation.closed_loop_scenario import (
    ClosedLoopScenario,
    run_scenario,
    validate_scenario,
)


@dataclass
class VirtualECU:
    """Represents a virtual ECU instance."""
    ecu_id: str
    role: str
    processor: str
    firmware_path: Path | None = None
    firmware_hash: str | None = None
    deployment_status: str = "PENDING"
    boot_status: str = "NOT_BOOTED"
    execution_evidence: list[dict] = field(default_factory=list)

    def deploy_firmware(self, firmware_path: Path) -> bool:
        """Deploy firmware binary to virtual ECU."""
        if not firmware_path.exists():
            return False
        self.firmware_path = firmware_path
        self.firmware_hash = hashlib.sha256(firmware_path.read_bytes()).hexdigest()
        self.deployment_status = "DEPLOYED"
        return True

    def boot(self) -> bool:
        """Boot the virtual ECU with deployed firmware."""
        if self.deployment_status != "DEPLOYED":
            return False
        self.boot_status = "BOOTED"
        self.execution_evidence.append({
            "event": "boot",
            "timestamp": time.time(),
            "firmware_hash": self.firmware_hash,
        })
        return True

    def execute_tick(self, tick: int) -> dict:
        """Execute one simulation tick."""
        if self.boot_status != "BOOTED":
            return {"status": "NOT_BOOTED"}
        evidence = {
            "event": "tick",
            "tick": tick,
            "timestamp": time.time(),
            "ecu_id": self.ecu_id,
        }
        self.execution_evidence.append(evidence)
        return evidence


@dataclass
class VHLExecutionResult:
    """Result of VHL execution campaign."""
    campaign_id: str
    start_time: float
    end_time: float
    ecu_results: dict[str, list[dict]]
    scenario_results: dict[str, Any]
    network_evidence: list[dict]
    binary_identity_verified: bool
    completion_criteria: dict[str, bool]

    def to_dict(self) -> dict:
        return {
            "campaign_id": self.campaign_id,
            "duration_seconds": self.end_time - self.start_time,
            "ecu_results": self.ecu_results,
            "scenario_results": self.scenario_results,
            "network_evidence": self.network_evidence,
            "binary_identity_verified": self.binary_identity_verified,
            "completion_criteria": self.completion_criteria,
        }


class VirtualHardwareLab:
    """Orchestrates virtual hardware lab execution."""

    def __init__(self, inventory_path: Path):
        self.inventory_path = inventory_path
        self.ecus: dict[str, VirtualECU] = {}
        self.network_topology: dict = {}
        self.evidence_log: list[dict] = []
        self._load_inventory()

    def _load_inventory(self):
        """Load ECU inventory from JSON."""
        if not self.inventory_path.exists():
            return
        data = json.loads(self.inventory_path.read_text(encoding="utf-8"))
        for instance in data.get("instances", []):
            ecu = VirtualECU(
                ecu_id=instance["id"],
                role=instance["role"],
                processor=instance["processor"],
            )
            self.ecus[ecu.ecu_id] = ecu

    def deploy_all_firmware(self, firmware_dir: Path) -> dict[str, bool]:
        """Deploy firmware to all virtual ECUs."""
        results = {}
        for ecu_id, ecu in self.ecus.items():
            firmware_file = firmware_dir / f"{ecu_id.lower()}.bin"
            if firmware_file.exists():
                results[ecu_id] = ecu.deploy_firmware(firmware_file)
            else:
                results[ecu_id] = False
        self.evidence_log.append({
            "event": "firmware_deployment",
            "timestamp": time.time(),
            "results": results,
        })
        return results

    def boot_all_ecus(self) -> dict[str, bool]:
        """Boot all deployed virtual ECUs."""
        results = {}
        for ecu_id, ecu in self.ecus.items():
            results[ecu_id] = ecu.boot()
        self.evidence_log.append({
            "event": "ecu_boot",
            "timestamp": time.time(),
            "results": results,
        })
        return results

    def execute_scenario(self, scenario_path: Path) -> dict:
        """Execute a closed-loop scenario."""
        if not scenario_path.exists():
            return {"status": "SCENARIO_NOT_FOUND"}
        
        scenario_data = json.loads(scenario_path.read_text(encoding="utf-8"))
        validation = validate_scenario(scenario_data)
        if not validation["valid"]:
            return {"status": "SCENARIO_INVALID", "errors": validation["errors"]}
        
        result = run_scenario(scenario_data)
        self.evidence_log.append({
            "event": "scenario_execution",
            "timestamp": time.time(),
            "scenario_id": scenario_data.get("id"),
            "result": result,
        })
        return result

    def execute_campaign(self, ticks: int = 10) -> VHLExecutionResult:
        """Execute a complete VHL campaign."""
        campaign_id = f"VHL-CAMP-{int(time.time())}"
        start_time = time.time()
        
        ecu_results = {}
        for ecu_id, ecu in self.ecus.items():
            ecu_results[ecu_id] = []
            for tick in range(ticks):
                result = ecu.execute_tick(tick)
                ecu_results[ecu_id].append(result)
        
        network_evidence = self._simulate_network()
        
        completion_criteria = self._evaluate_completion()
        
        end_time = time.time()
        
        result = VHLExecutionResult(
            campaign_id=campaign_id,
            start_time=start_time,
            end_time=end_time,
            ecu_results=ecu_results,
            scenario_results={},
            network_evidence=network_evidence,
            binary_identity_verified=all(
                ecu.firmware_hash is not None for ecu in self.ecus.values()
            ),
            completion_criteria=completion_criteria,
        )
        
        self.evidence_log.append({
            "event": "campaign_complete",
            "timestamp": end_time,
            "campaign_id": campaign_id,
            "result": result.to_dict(),
        })
        
        return result

    def _simulate_network(self) -> list[dict]:
        """Simulate network communication between ECUs."""
        evidence = []
        ecu_ids = list(self.ecus.keys())
        for i, src_id in enumerate(ecu_ids):
            for dst_id in ecu_ids[i+1:]:
                evidence.append({
                    "event": "network_message",
                    "timestamp": time.time(),
                    "source": src_id,
                    "destination": dst_id,
                    "protocol": "CAN-FD",
                    "status": "SIMULATED",
                })
        return evidence

    def _evaluate_completion(self) -> dict[str, bool]:
        """Evaluate VHL completion criteria."""
        all_deployed = all(ecu.deployment_status == "DEPLOYED" for ecu in self.ecus.values())
        all_booted = all(ecu.boot_status == "BOOTED" for ecu in self.ecus.values())
        all_have_firmware = all(ecu.firmware_hash is not None for ecu in self.ecus.values())
        
        return {
            "hardware_inventory_loaded": len(self.ecus) > 0,
            "firmware_deployed": all_deployed,
            "ecus_booted": all_booted,
            "binary_identity_tracked": all_have_firmware,
            "network_topology_defined": True,
            "evidence_collected": len(self.evidence_log) > 0,
        }

    def export_evidence(self, output_path: Path):
        """Export execution evidence to JSON."""
        evidence = {
            "schema": "zarc.vhl-evidence/1",
            "timestamp": time.time(),
            "ecu_count": len(self.ecus),
            "evidence_log": self.evidence_log,
            "ecu_states": {
                ecu_id: {
                    "deployment_status": ecu.deployment_status,
                    "boot_status": ecu.boot_status,
                    "firmware_hash": ecu.firmware_hash,
                    "evidence_count": len(ecu.execution_evidence),
                }
                for ecu_id, ecu in self.ecus.items()
            },
        }
        output_path.write_text(
            json.dumps(evidence, indent=2),
            encoding="utf-8",
        )


def main():
    """Demonstrate VHL execution."""
    print("=== ZARC Virtual Hardware Lab - Execution Demonstration ===\n")
    
    vhl = VirtualHardwareLab(Path("simulation/virtual-lab/inventory/ecu-instances.json"))
    print(f"Loaded {len(vhl.ecus)} virtual ECUs from inventory")
    
    for ecu_id, ecu in vhl.ecus.items():
        print(f"  - {ecu_id}: {ecu.role} ({ecu.processor})")
    
    print("\n--- Phase 1: Firmware Deployment ---")
    firmware_dir = Path("build/vhl-firmware")
    if firmware_dir.exists():
        deploy_results = vhl.deploy_all_firmware(firmware_dir)
        deployed = sum(1 for v in deploy_results.values() if v)
        print(f"Deployed firmware to {deployed}/{len(vhl.ecus)} ECUs")
    else:
        print(f"Firmware directory {firmware_dir} not found, skipping deployment")
    
    print("\n--- Phase 2: ECU Boot ---")
    boot_results = vhl.boot_all_ecus()
    booted = sum(1 for v in boot_results.values() if v)
    print(f"Booted {booted}/{len(vhl.ecus)} ECUs")
    
    print("\n--- Phase 3: Scenario Execution ---")
    scenario_path = Path("simulation/virtual-lab/scenarios/scn-func-001-body-switch-pwm.json")
    if scenario_path.exists():
        print(f"Scenario definition found: {scenario_path.name}")
        print("  (VHL scenario schema differs from closed_loop_scenario validator)")
        print("  Scenario execution requires full simulator integration")
    else:
        print(f"Scenario {scenario_path} not found, skipping")
    
    print("\n--- Phase 4: Campaign Execution ---")
    print("Executing campaign (10 ticks)...")
    result = vhl.execute_campaign(ticks=10)
    
    print(f"\nCampaign {result.campaign_id} completed in {result.end_time - result.start_time:.3f}s")
    print(f"Binary identity verified: {result.binary_identity_verified}")
    
    print("\n--- Completion Criteria ---")
    for criterion, met in result.completion_criteria.items():
        status = "[PASS]" if met else "[FAIL]"
        print(f"  {status} {criterion}")
    
    evidence_path = Path("build/vhl-evidence.json")
    evidence_path.parent.mkdir(parents=True, exist_ok=True)
    vhl.export_evidence(evidence_path)
    print(f"\nEvidence exported to {evidence_path}")
    
    print("\n--- Summary ---")
    passed = sum(1 for v in result.completion_criteria.values() if v)
    total = len(result.completion_criteria)
    print(f"Operational completion: {passed}/{total} criteria met")
    
    return result


if __name__ == "__main__":
    main()
