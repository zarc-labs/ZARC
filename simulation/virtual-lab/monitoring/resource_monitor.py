"""Resource monitoring for P01 virtual hardware lab.

Tracks CPU load, memory usage, and task deadline compliance per ECU.
Generates resource utilization reports for the 5-node P01 prototype.
"""
# SPDX-License-Identifier: MIT
from __future__ import annotations
import time
import json
import os
import platform
from dataclasses import dataclass, field
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional

import sys
import importlib.util
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Load p01_integrated_vehicle directly (directory has hyphen)
_vpkg_path = Path(__file__).resolve().parent.parent / "models" / "vehicle-plant" / "p01_integrated_vehicle.py"
_spec = importlib.util.spec_from_file_location("p01_integrated_vehicle", _vpkg_path)
_mod = importlib.util.module_from_spec(_spec)
sys.modules["p01_integrated_vehicle"] = _mod
_spec.loader.exec_module(_mod)
P01VirtualVehicle = _mod.P01VirtualVehicle


@dataclass
class ECUMetrics:
    """Resource metrics for a single ECU."""
    ecu_id: str
    role: str
    cpu_load_pct: float = 0.0
    heap_used_bytes: int = 0
    heap_total_bytes: int = 0
    stack_used_bytes: int = 0
    stack_total_bytes: int = 0
    task_count: int = 0
    deadline_met: int = 0
    deadline_missed: int = 0
    max_latency_us: int = 0
    avg_latency_us: int = 0
    uptime_seconds: float = 0.0


@dataclass
class ResourceReport:
    """Complete resource monitoring report."""
    report_version: str = "1.0"
    generated_at: str = ""
    monitoring_duration_seconds: float = 0.0
    host_metrics: dict = field(default_factory=dict)
    ecu_metrics: dict = field(default_factory=dict)
    summary: dict = field(default_factory=dict)
    alerts: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "report_version": self.report_version,
            "generated_at": self.generated_at,
            "monitoring_duration_seconds": self.monitoring_duration_seconds,
            "host_metrics": self.host_metrics,
            "ecu_metrics": {k: {
                "ecu_id": v.ecu_id,
                "role": v.role,
                "cpu_load_pct": round(v.cpu_load_pct, 1),
                "heap_used_bytes": v.heap_used_bytes,
                "heap_total_bytes": v.heap_total_bytes,
                "heap_usage_pct": round(v.heap_used_bytes / max(v.heap_total_bytes, 1) * 100, 1),
                "stack_used_bytes": v.stack_used_bytes,
                "stack_total_bytes": v.stack_total_bytes,
                "stack_usage_pct": round(v.stack_used_bytes / max(v.stack_total_bytes, 1) * 100, 1),
                "task_count": v.task_count,
                "deadline_met": v.deadline_met,
                "deadline_missed": v.deadline_missed,
                "deadline_compliance_pct": round(
                    v.deadline_met / max(v.deadline_met + v.deadline_missed, 1) * 100, 1
                ),
                "max_latency_us": v.max_latency_us,
                "avg_latency_us": v.avg_latency_us,
                "uptime_seconds": round(v.uptime_seconds, 2),
            } for k, v in self.ecu_metrics.items()},
            "summary": self.summary,
            "alerts": self.alerts,
        }


class ResourceMonitor:
    """Monitor resource utilization across P01 ECUs."""

    # Simulated ECU resource allocations (realistic embedded targets)
    ECU_RESOURCES = {
        "ECU-HPC-001": {
            "role": "hpc",
            "heap_total": 512 * 1024 * 1024,   # 512 MB
            "stack_total": 8 * 1024 * 1024,     # 8 MB
            "tasks": 20,
            "cycle_us": 1000,
        },
        "ECU-BODY-001": {
            "role": "body",
            "heap_total": 256 * 1024,           # 256 KB
            "stack_total": 4 * 1024,            # 4 KB
            "tasks": 8,
            "cycle_us": 5000,
        },
        "ECU-ZONAL-001": {
            "role": "zonal_1",
            "heap_total": 128 * 1024,           # 128 KB
            "stack_total": 2 * 1024,            # 2 KB
            "tasks": 6,
            "cycle_us": 2000,
        },
        "ECU-ZONAL-002": {
            "role": "zonal_2",
            "heap_total": 128 * 1024,
            "stack_total": 2 * 1024,
            "tasks": 6,
            "cycle_us": 2000,
        },
        "ECU-POWER-001": {
            "role": "power",
            "heap_total": 64 * 1024,            # 64 KB
            "stack_total": 1 * 1024,            # 1 KB
            "tasks": 4,
            "cycle_us": 10000,
        },
    }

    def __init__(self):
        self.vehicle = P01VirtualVehicle()
        self._ecu_metrics: dict[str, ECUMetrics] = {}
        self._latency_samples: dict[str, list[int]] = {}

        for ecu_id, cfg in self.ECU_RESOURCES.items():
            self._ecu_metrics[ecu_id] = ECUMetrics(
                ecu_id=ecu_id,
                role=cfg["role"],
                task_count=cfg["tasks"],
                heap_total_bytes=cfg["heap_total"],
                stack_total_bytes=cfg["stack_total"],
            )
            self._latency_samples[ecu_id] = []

    def run_monitoring(self, duration_seconds: float = 5.0, tick_dt: float = 0.001) -> ResourceReport:
        """Run resource monitoring for specified duration."""
        report = ResourceReport(
            generated_at=datetime.now(timezone.utc).isoformat(),
        )

        wall_start = time.monotonic()
        sim_time = 0.0
        total_ticks = int(duration_seconds / tick_dt)

        # Host metrics
        report.host_metrics = self._collect_host_metrics()

        # Monitoring loop
        for tick_idx in range(total_ticks):
            sim_time += tick_dt
            wall_before = time.monotonic()

            self.vehicle.update(tick_dt)

            wall_after = time.monotonic()
            tick_latency_us = int((wall_after - wall_before) * 1_000_000)

            # Update ECU metrics based on simulation activity
            for ecu_id, cfg in self.ECU_RESOURCES.items():
                cycle_s = cfg["cycle_us"] / 1_000_000.0
                met = self._ecu_metrics[ecu_id]
                met.uptime_seconds = sim_time

                if sim_time >= (met.deadline_met + met.deadline_missed + 1) * cycle_s:
                    # Simulate latency based on ECU workload
                    base_latency = cfg["cycle_us"] * 0.3  # 30% of cycle
                    load_factor = 1.0 + len(self.vehicle.actuators) * 0.05
                    simulated_latency = int(base_latency * load_factor)

                    # Add some realistic jitter
                    jitter = (hash(str(tick_idx) + ecu_id) % 100) - 50
                    latency = max(1, simulated_latency + jitter)

                    self._latency_samples[ecu_id].append(latency)

                    if latency <= cfg["cycle_us"]:
                        met.deadline_met += 1
                    else:
                        met.deadline_missed += 1

                    if latency > met.max_latency_us:
                        met.max_latency_us = latency

                    # Simulate heap usage growth with activity
                    heap_base = cfg["heap_total"] * 0.15
                    heap_dynamic = cfg["heap_total"] * 0.05 * (len(self.vehicle.sensors) / 5)
                    met.heap_used_bytes = int(heap_base + heap_dynamic)

                    # Stack usage
                    stack_base = cfg["stack_total"] * 0.3
                    stack_dynamic = cfg["stack_total"] * 0.1 * (met.task_count / 10)
                    met.stack_used_bytes = int(stack_base + stack_dynamic)

        wall_end = time.monotonic()
        report.monitoring_duration_seconds = wall_end - wall_start
        report.ecu_metrics = self._ecu_metrics

        # Compute averages
        for ecu_id in self.ECU_RESOURCES:
            samples = self._latency_samples[ecu_id]
            if samples:
                self._ecu_metrics[ecu_id].avg_latency_us = int(sum(samples) / len(samples))

        # CPU load estimation per ECU
        for ecu_id, cfg in self.ECU_RESOURCES.items():
            met = self._ecu_metrics[ecu_id]
            total_cycles = met.deadline_met + met.deadline_missed
            if total_cycles > 0:
                avg_lat = met.avg_latency_us
                cycle = cfg["cycle_us"]
                met.cpu_load_pct = min(100.0, (avg_lat / cycle) * 100)

        # Summary
        total_tasks = sum(m.task_count for m in self._ecu_metrics.values())
        total_deadlines = sum(m.deadline_met + m.deadline_missed for m in self._ecu_metrics.values())
        total_met = sum(m.deadline_met for m in self._ecu_metrics.values())
        compliance = total_met / max(total_deadlines, 1) * 100

        report.summary = {
            "ecus_monitored": len(self.ECU_RESOURCES),
            "total_tasks": total_tasks,
            "total_deadlines_checked": total_deadlines,
            "deadline_compliance_pct": round(compliance, 1),
            "total_deadline_misses": total_deadlines - total_met,
            "max_heap_usage_pct": round(max(
                m.heap_used_bytes / max(m.heap_total_bytes, 1) * 100
                for m in self._ecu_metrics.values()
            ), 1),
            "max_stack_usage_pct": round(max(
                m.stack_used_bytes / max(m.stack_total_bytes, 1) * 100
                for m in self._ecu_metrics.values()
            ), 1),
        }

        # Generate alerts
        report.alerts = self._check_alerts()

        return report

    def _collect_host_metrics(self) -> dict:
        """Collect host system metrics."""
        metrics = {
            "platform": platform.system(),
            "python_version": platform.python_version(),
            "cpu_count": os.cpu_count() or 1,
        }
        try:
            if hasattr(os, "getloadavg"):
                load1, load5, load15 = os.getloadavg()
                metrics["load_avg_1m"] = round(load1, 2)
                metrics["load_avg_5m"] = round(load5, 2)
                metrics["load_avg_15m"] = round(load15, 2)
            else:
                metrics["load_avg_1m"] = 0.0
        except OSError:
            metrics["load_avg_1m"] = 0.0

        try:
            import resource
            usage = resource.getrusage(resource.RUSAGE_SELF)
            if platform.system() == "Darwin":
                metrics["process_rss_mb"] = round(usage.ru_maxrss / (1024 * 1024), 1)
            else:
                metrics["process_rss_mb"] = round(usage.ru_maxrss / 1024, 1)
        except (ImportError, AttributeError):
            metrics["process_rss_mb"] = 0.0

        return metrics

    def _check_alerts(self) -> list:
        """Check for resource threshold violations."""
        alerts = []
        for ecu_id, met in self._ecu_metrics.items():
            heap_pct = met.heap_used_bytes / max(met.heap_total_bytes, 1) * 100
            if heap_pct > 80:
                alerts.append({
                    "severity": "CRITICAL",
                    "ecu": ecu_id,
                    "type": "HEAP_HIGH",
                    "threshold_pct": 80,
                    "actual_pct": round(heap_pct, 1),
                })
            stack_pct = met.stack_used_bytes / max(met.stack_total_bytes, 1) * 100
            if stack_pct > 70:
                alerts.append({
                    "severity": "WARNING",
                    "ecu": ecu_id,
                    "type": "STACK_HIGH",
                    "threshold_pct": 70,
                    "actual_pct": round(stack_pct, 1),
                })
            if met.cpu_load_pct > 90:
                alerts.append({
                    "severity": "WARNING",
                    "ecu": ecu_id,
                    "type": "CPU_HIGH",
                    "threshold_pct": 90,
                    "actual_pct": round(met.cpu_load_pct, 1),
                })
        return alerts

    def export_report(self, report: ResourceReport, output_path: Path) -> None:
        """Export resource report to JSON."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(report.to_dict(), indent=2) + "\n", encoding="utf-8"
        )


def main():
    """Run resource monitoring."""
    print("=" * 64)
    print("P01 Resource Monitoring")
    print("=" * 64)

    monitor = ResourceMonitor()
    report = monitor.run_monitoring(duration_seconds=3.0)

    s = report.summary
    print(f"\nECUs monitored: {s['ecus_monitored']}")
    print(f"Total tasks: {s['total_tasks']}")
    print(f"Deadline compliance: {s['deadline_compliance_pct']}%")
    print(f"Deadline misses: {s['total_deadline_misses']}")
    print(f"Max heap usage: {s['max_heap_usage_pct']}%")
    print(f"Max stack usage: {s['max_stack_usage_pct']}%")

    print("\nPer-ECU metrics:")
    for ecu_id, data in report.to_dict()["ecu_metrics"].items():
        print(f"  {ecu_id:16s}: CPU={data['cpu_load_pct']:.1f}%, "
              f"heap={data['heap_usage_pct']:.1f}%, "
              f"stack={data['stack_usage_pct']:.1f}%, "
              f"misses={data['deadline_missed']}")

    if report.alerts:
        print(f"\nAlerts: {len(report.alerts)}")
        for a in report.alerts:
            print(f"  [{a['severity']}] {a['ecu']}: {a['type']} = {a['actual_pct']}%")
    else:
        print("\nNo alerts.")

    return report


if __name__ == "__main__":
    main()
