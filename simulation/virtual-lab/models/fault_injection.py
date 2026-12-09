"""Fault injection framework for P01 Virtual Hardware Lab."""
# SPDX-License-Identifier: MIT
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional
from enum import Enum
import time


class FaultType(Enum):
    """Types of faults that can be injected."""
    SENSOR_OPEN_CIRCUIT = "SENSOR_OPEN_CIRCUIT"
    SENSOR_SHORT_CIRCUIT = "SENSOR_SHORT_CIRCUIT"
    SENSOR_DRIFT = "SENSOR_DRIFT"
    SENSOR_NOISE = "SENSOR_NOISE"
    ACTUATOR_STUCK = "ACTUATOR_STUCK"
    ACTUATOR_OPEN_CIRCUIT = "ACTUATOR_OPEN_CIRCUIT"
    ACTUATOR_SHORT_CIRCUIT = "ACTUATOR_SHORT_CIRCUIT"
    ACTUATOR_DEGRADED = "ACTUATOR_DEGRADED"
    CAN_BUS_OFF = "CAN_BUS_OFF"
    CAN_ERROR_FRAME = "CAN_ERROR_FRAME"
    CAN_TIMEOUT = "CAN_TIMEOUT"
    ECU_RESET = "ECU_RESET"
    ECU_WATCHDOG = "ECU_WATCHDOG"
    POWER_SUPPLY_LOW = "POWER_SUPPLY_LOW"
    POWER_SUPPLY_HIGH = "POWER_SUPPLY_HIGH"


class FaultSeverity(Enum):
    """Fault severity levels."""
    MINOR = "MINOR"  # Slight degradation, system continues
    MAJOR = "MAJOR"  # Significant degradation, degraded mode
    CRITICAL = "CRITICAL"  # System failure, safety mode


@dataclass
class FaultEvent:
    """Represents a fault injection event."""
    fault_id: str
    fault_type: FaultType
    severity: FaultSeverity
    target_component: str
    start_time: float
    duration: Optional[float] = None
    parameters: dict = field(default_factory=dict)
    resolved: bool = False
    resolution_time: Optional[float] = None
    
    @property
    def end_time(self) -> Optional[float]:
        """Get fault end time."""
        if self.duration is not None:
            return self.start_time + self.duration
        return None
    
    def resolve(self, current_time: float):
        """Mark fault as resolved."""
        self.resolved = True
        self.resolution_time = current_time


@dataclass
class FaultInjectionResult:
    """Result of fault injection."""
    fault_id: str
    success: bool
    message: str
    component_state: dict = field(default_factory=dict)


class FaultInjectionFramework:
    """Framework for injecting and managing faults in VHL."""
    
    def __init__(self):
        self.active_faults: dict[str, FaultEvent] = {}
        self.fault_history: list[FaultEvent] = []
        self.fault_counter = 0
    
    def inject_fault(
        self,
        fault_type: FaultType,
        target_component: str,
        severity: FaultSeverity = FaultSeverity.MAJOR,
        duration: Optional[float] = None,
        parameters: Optional[dict] = None
    ) -> FaultInjectionResult:
        """Inject a fault into the system."""
        self.fault_counter += 1
        fault_id = f"FAULT-{self.fault_counter:04d}"
        
        fault = FaultEvent(
            fault_id=fault_id,
            fault_type=fault_type,
            severity=severity,
            target_component=target_component,
            start_time=time.time(),
            duration=duration,
            parameters=parameters or {}
        )
        
        self.active_faults[fault_id] = fault
        self.fault_history.append(fault)
        
        return FaultInjectionResult(
            fault_id=fault_id,
            success=True,
            message=f"Fault {fault_type.value} injected into {target_component}",
            component_state={"fault_active": True}
        )
    
    def resolve_fault(self, fault_id: str) -> bool:
        """Resolve an active fault."""
        if fault_id not in self.active_faults:
            return False
        
        fault = self.active_faults[fault_id]
        fault.resolve(time.time())
        del self.active_faults[fault_id]
        
        return True
    
    def resolve_all_faults(self):
        """Resolve all active faults."""
        current_time = time.time()
        for fault in list(self.active_faults.values()):
            fault.resolve(current_time)
        self.active_faults.clear()
    
    def get_active_faults(self) -> list[FaultEvent]:
        """Get list of active faults."""
        return list(self.active_faults.values())
    
    def get_fault_history(self) -> list[FaultEvent]:
        """Get complete fault history."""
        return self.fault_history.copy()
    
    def check_fault_expiration(self):
        """Check and expire faults that have exceeded their duration."""
        current_time = time.time()
        expired = []
        
        for fault_id, fault in self.active_faults.items():
            if fault.end_time is not None and current_time >= fault.end_time:
                expired.append(fault_id)
        
        for fault_id in expired:
            self.resolve_fault(fault_id)
    
    def inject_sensor_fault(
        self,
        sensor_id: str,
        fault_type: FaultType,
        severity: FaultSeverity = FaultSeverity.MAJOR,
        duration: Optional[float] = None,
        **parameters
    ) -> FaultInjectionResult:
        """Inject a sensor-specific fault."""
        return self.inject_fault(
            fault_type=fault_type,
            target_component=f"sensor:{sensor_id}",
            severity=severity,
            duration=duration,
            parameters=parameters
        )
    
    def inject_actuator_fault(
        self,
        actuator_id: str,
        fault_type: FaultType,
        severity: FaultSeverity = FaultSeverity.MAJOR,
        duration: Optional[float] = None,
        **parameters
    ) -> FaultInjectionResult:
        """Inject an actuator-specific fault."""
        return self.inject_fault(
            fault_type=fault_type,
            target_component=f"actuator:{actuator_id}",
            severity=severity,
            duration=duration,
            parameters=parameters
        )
    
    def inject_can_fault(
        self,
        bus_id: str,
        fault_type: FaultType,
        severity: FaultSeverity = FaultSeverity.CRITICAL,
        duration: Optional[float] = None,
        **parameters
    ) -> FaultInjectionResult:
        """Inject a CAN bus fault."""
        return self.inject_fault(
            fault_type=fault_type,
            target_component=f"can:{bus_id}",
            severity=severity,
            duration=duration,
            parameters=parameters
        )
    
    def inject_ecu_fault(
        self,
        ecu_id: str,
        fault_type: FaultType,
        severity: FaultSeverity = FaultSeverity.CRITICAL,
        duration: Optional[float] = None,
        **parameters
    ) -> FaultInjectionResult:
        """Inject an ECU fault."""
        return self.inject_fault(
            fault_type=fault_type,
            target_component=f"ecu:{ecu_id}",
            severity=severity,
            duration=duration,
            parameters=parameters
        )
    
    def generate_fault_report(self) -> dict:
        """Generate a comprehensive fault report."""
        return {
            "total_faults_injected": len(self.fault_history),
            "active_faults": len(self.active_faults),
            "resolved_faults": len(self.fault_history) - len(self.active_faults),
            "faults_by_type": self._count_faults_by_type(),
            "faults_by_severity": self._count_faults_by_severity(),
            "active_fault_details": [
                {
                    "fault_id": f.fault_id,
                    "fault_type": f.fault_type.value,
                    "severity": f.severity.value,
                    "target": f.target_component,
                    "start_time": f.start_time,
                    "duration": f.duration
                }
                for f in self.active_faults.values()
            ]
        }
    
    def _count_faults_by_type(self) -> dict:
        """Count faults by type."""
        counts = {}
        for fault in self.fault_history:
            fault_type = fault.fault_type.value
            counts[fault_type] = counts.get(fault_type, 0) + 1
        return counts
    
    def _count_faults_by_severity(self) -> dict:
        """Count faults by severity."""
        counts = {}
        for fault in self.fault_history:
            severity = fault.severity.value
            counts[severity] = counts.get(severity, 0) + 1
        return counts


# Predefined fault scenarios
class FaultScenarios:
    """Predefined fault scenarios for testing."""
    
    @staticmethod
    def sensor_degradation(framework: FaultInjectionFramework, sensor_id: str):
        """Inject sensor degradation fault."""
        return framework.inject_sensor_fault(
            sensor_id=sensor_id,
            fault_type=FaultType.SENSOR_DRIFT,
            severity=FaultSeverity.MINOR,
            duration=10.0,
            drift_rate=0.1
        )
    
    @staticmethod
    def sensor_failure(framework: FaultInjectionFramework, sensor_id: str):
        """Inject sensor failure fault."""
        return framework.inject_sensor_fault(
            sensor_id=sensor_id,
            fault_type=FaultType.SENSOR_OPEN_CIRCUIT,
            severity=FaultSeverity.MAJOR,
            duration=5.0
        )
    
    @staticmethod
    def actuator_stuck(framework: FaultInjectionFramework, actuator_id: str):
        """Inject actuator stuck fault."""
        return framework.inject_actuator_fault(
            actuator_id=actuator_id,
            fault_type=FaultType.ACTUATOR_STUCK,
            severity=FaultSeverity.MAJOR,
            duration=5.0
        )
    
    @staticmethod
    def can_bus_error(framework: FaultInjectionFramework, bus_id: str):
        """Inject CAN bus error."""
        return framework.inject_can_fault(
            bus_id=bus_id,
            fault_type=FaultType.CAN_ERROR_FRAME,
            severity=FaultSeverity.MAJOR,
            duration=2.0
        )
    
    @staticmethod
    def ecu_reset(framework: FaultInjectionFramework, ecu_id: str):
        """Inject ECU reset."""
        return framework.inject_ecu_fault(
            ecu_id=ecu_id,
            fault_type=FaultType.ECU_RESET,
            severity=FaultSeverity.CRITICAL,
            duration=1.0
        )
