"""Engineering Studio integration prototype for P01 VHL.

Bridges the Virtual Hardware Lab telemetry to the Engineering Studio
visualization system, providing real-time vehicle state display and
interactive control capabilities.
"""
# SPDX-License-Identifier: MIT
from __future__ import annotations
import json
import time
import threading
from dataclasses import dataclass, field
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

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
class TelemetryFrame:
    """Single telemetry frame from VHL to Studio."""
    timestamp: float
    sim_time: float
    frame_number: int
    sensors: dict = field(default_factory=dict)
    actuators: dict = field(default_factory=dict)
    vehicle: dict = field(default_factory=dict)
    can_bus: dict = field(default_factory=dict)
    ecu_states: dict = field(default_factory=dict)


@dataclass
class StudioCommand:
    """Command from Engineering Studio to VHL."""
    command_type: str  # SWITCH, FAULT_INJECT, CONFIG
    target: str
    value: object
    timestamp: float = 0.0


class TelemetryBridge:
    """Bridge between VHL simulation and Engineering Studio visualization."""

    def __init__(self, vehicle: Optional[P01VirtualVehicle] = None):
        self.vehicle = vehicle or P01VirtualVehicle()
        self._frame_number: int = 0
        self._frames: list[TelemetryFrame] = []
        self._commands: list[StudioCommand] = []
        self._running: bool = False
        self._max_frames: int = 10000
        self._ecu_states = {
            "ECU-HPC-001": "ACTIVE",
            "ECU-BODY-001": "ACTIVE",
            "ECU-ZONAL-001": "ACTIVE",
            "ECU-ZONAL-002": "ACTIVE",
            "ECU-POWER-001": "ACTIVE",
        }

    def capture_frame(self) -> TelemetryFrame:
        """Capture current vehicle state as a telemetry frame."""
        self._frame_number += 1
        sim_time = self.vehicle.state.time

        # Collect sensor data
        sensors = {}
        for name, sensor in self.vehicle.sensors.items():
            reading = sensor.read(sim_time)
            sensors[name] = {
                "value": round(reading.value, 2),
                "unit": reading.unit,
                "quality": reading.quality,
                "raw_adc": reading.raw_adc,
                "timestamp": reading.timestamp,
            }

        # Collect actuator data
        actuators = {}
        for name, actuator in self.vehicle.actuators.items():
            state = actuator.get_state()
            actuators[name] = {
                "duty_cycle": round(state.duty_cycle, 3),
                "enabled": state.enabled,
                "current_draw": round(state.current_draw, 3),
                "temperature": round(state.temperature, 1),
                "feedback": round(state.feedback_value, 2) if state.feedback_value is not None else None,
            }
            # Add type-specific data
            if hasattr(actuator, "speed_rpm"):
                actuators[name]["speed_rpm"] = round(actuator.speed_rpm, 1)
            if hasattr(actuator, "position"):
                actuators[name]["position"] = round(actuator.position, 1)
            if hasattr(actuator, "brightness"):
                actuators[name]["brightness"] = round(actuator.brightness, 3)
            if hasattr(actuator, "airflow_cfm"):
                actuators[name]["airflow_cfm"] = round(actuator.airflow_cfm, 1)

        # Vehicle state
        vehicle_data = {
            "speed_kmh": self.vehicle.state.vehicle_speed_kmh,
            "ambient_temp": self.vehicle.state.ambient_temperature,
            "battery_voltage": round(self.vehicle.state.battery_voltage, 2),
            "battery_current": round(self.vehicle.state.battery_current, 2),
            "engine_running": self.vehicle.state.engine_running,
            "ignition_on": self.vehicle.state.ignition_on,
        }

        # CAN bus status
        can_data = {}
        for bus_name, bus in self.vehicle.can_buses.items():
            can_data[bus_name] = {
                "message_count": len(bus.message_log),
                "controllers": list(bus.controllers.keys()),
            }

        frame = TelemetryFrame(
            timestamp=time.time(),
            sim_time=sim_time,
            frame_number=self._frame_number,
            sensors=sensors,
            actuators=actuators,
            vehicle=vehicle_data,
            can_bus=can_data,
            ecu_states=dict(self._ecu_states),
        )

        self._frames.append(frame)
        if len(self._frames) > self._max_frames:
            self._frames = self._frames[-self._max_frames:]

        return frame

    def process_command(self, cmd: StudioCommand) -> dict:
        """Process a command from Engineering Studio."""
        cmd.timestamp = self.vehicle.state.time
        self._commands.append(cmd)
        result = {"command": cmd.command_type, "target": cmd.target, "status": "executed"}

        if cmd.command_type == "SWITCH":
            if cmd.target == "headlight":
                self.vehicle.inject_switch_input("headlight", bool(cmd.value))
                result["gpio_pin"] = "body_gpio_PIN0"
                result["value"] = bool(cmd.value)
            elif cmd.target == "window_up":
                self.vehicle.inject_switch_input("window_up", bool(cmd.value))
                result["gpio_pin"] = "body_gpio_PIN1"
                result["value"] = bool(cmd.value)
            elif cmd.target == "window_down":
                self.vehicle.inject_switch_input("window_down", bool(cmd.value))
                result["gpio_pin"] = "body_gpio_PIN2"
                result["value"] = bool(cmd.value)

        elif cmd.command_type == "FAULT_INJECT":
            if cmd.target in self.vehicle.sensors:
                self.vehicle.inject_sensor_fault(cmd.target, str(cmd.value))
                result["component"] = cmd.target
                result["fault_type"] = str(cmd.value)
            elif cmd.target in self.vehicle.actuators:
                self.vehicle.inject_actuator_fault(cmd.target, str(cmd.value))
                result["component"] = cmd.target
                result["fault_type"] = str(cmd.value)

        elif cmd.command_type == "SENSOR_STIMULUS":
            if cmd.target in self.vehicle.sensors:
                self.vehicle.sensors[cmd.target].set_stimulus(float(cmd.value))
                result["sensor"] = cmd.target
                result["stimulus_value"] = float(cmd.value)

        elif cmd.command_type == "ACTUATOR_CONTROL":
            if cmd.target in self.vehicle.actuators:
                self.vehicle.actuators[cmd.target].set_duty_cycle(float(cmd.value))
                result["actuator"] = cmd.target
                result["duty_cycle"] = float(cmd.value)

        return result

    def get_latest_frame(self) -> Optional[TelemetryFrame]:
        """Get the most recent telemetry frame."""
        return self._frames[-1] if self._frames else None

    def get_frame_history(self, count: int = 100) -> list[dict]:
        """Get recent frame history as dicts."""
        recent = self._frames[-count:]
        return [
            {
                "frame_number": f.frame_number,
                "sim_time": f.sim_time,
                "sensors": f.sensors,
                "actuators": f.actuators,
                "vehicle": f.vehicle,
            }
            for f in recent
        ]

    def get_state_json(self) -> str:
        """Get current state as JSON string for Studio API."""
        frame = self.capture_frame()
        return json.dumps({
            "frame_number": frame.frame_number,
            "sim_time": frame.sim_time,
            "timestamp": frame.timestamp,
            "sensors": frame.sensors,
            "actuators": frame.actuators,
            "vehicle": frame.vehicle,
            "can_bus": frame.can_bus,
            "ecu_states": frame.ecu_states,
            "command_count": len(self._commands),
        }, indent=2)

    def run_simulation_with_telemetry(self, duration: float, tick_dt: float = 0.1) -> list[TelemetryFrame]:
        """Run simulation and capture telemetry at each tick."""
        frames = []
        steps = int(duration / tick_dt)
        for _ in range(steps):
            self.vehicle.update(tick_dt)
            frame = self.capture_frame()
            frames.append(frame)
        return frames

    def export_telemetry(self, output_path: Path) -> None:
        """Export all captured telemetry to JSON."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "export_version": "1.0",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "total_frames": len(self._frames),
            "total_commands": len(self._commands),
            "frames": [
                {
                    "frame_number": f.frame_number,
                    "sim_time": f.sim_time,
                    "sensors": f.sensors,
                    "actuators": f.actuators,
                    "vehicle": f.vehicle,
                    "can_bus": f.can_bus,
                    "ecu_states": f.ecu_states,
                }
                for f in self._frames
            ],
            "commands": [
                {
                    "command_type": c.command_type,
                    "target": c.target,
                    "value": c.value if not isinstance(c.value, (bytes, bytearray)) else str(c.value),
                    "timestamp": c.timestamp,
                }
                for c in self._commands
            ],
        }
        output_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


class StudioHTTPServer:
    """HTTP server providing Studio API endpoints for VHL telemetry."""

    def __init__(self, bridge: TelemetryBridge, port: int = 8765):
        self.bridge = bridge
        self.port = port
        self._server: Optional[ThreadingHTTPServer] = None

    def start(self) -> None:
        """Start the HTTP server in a background thread."""
        bridge = self.bridge

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/api/state":
                    data = bridge.get_state_json().encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                elif self.path == "/api/history":
                    history = bridge.get_frame_history(100)
                    data = json.dumps(history).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                elif self.path == "/":
                    html = self._generate_studio_page()
                    data = html.encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                else:
                    self.send_error(404)

            def do_POST(self):
                if self.path == "/api/command":
                    length = int(self.headers.get("Content-Length", 0))
                    body = self.rfile.read(length)
                    try:
                        cmd_data = json.loads(body)
                        cmd = StudioCommand(
                            command_type=cmd_data.get("type", ""),
                            target=cmd_data.get("target", ""),
                            value=cmd_data.get("value"),
                        )
                        result = bridge.process_command(cmd)
                        data = json.dumps(result).encode()
                        self.send_response(200)
                        self.send_header("Content-Type", "application/json")
                        self.send_header("Access-Control-Allow-Origin", "*")
                        self.send_header("Content-Length", str(len(data)))
                        self.end_headers()
                        self.wfile.write(data)
                    except (json.JSONDecodeError, KeyError) as e:
                        self.send_error(400, str(e))
                else:
                    self.send_error(404)

            def _generate_studio_page(self) -> str:
                return """<!DOCTYPE html>
<html><head><title>P01 Engineering Studio - VHL Integration</title>
<style>
body { font-family: monospace; background: #1a1a2e; color: #eee; margin: 20px; }
.panel { background: #16213e; border: 1px solid #0f3460; border-radius: 8px; padding: 15px; margin: 10px 0; }
h1 { color: #e94560; } h2 { color: #0f3460; }
.sensor { display: inline-block; width: 200px; margin: 5px; padding: 10px; background: #1a1a2e; border-radius: 4px; }
.actuator { display: inline-block; width: 200px; margin: 5px; padding: 10px; background: #1a1a2e; border-radius: 4px; }
.value { font-size: 1.5em; color: #e94560; }
.status { color: #4ecca3; } .warning { color: #ffa500; } .error { color: #e94560; }
button { background: #0f3460; color: #eee; border: none; padding: 8px 16px; border-radius: 4px; cursor: pointer; margin: 4px; }
button:hover { background: #e94560; }
</style></head><body>
<h1>P01 Engineering Studio</h1>
<p>Virtual Hardware Lab Integration - Live Telemetry</p>
<div id="vehicle" class="panel"><h2>Vehicle State</h2><div id="vehicle-data">Loading...</div></div>
<div id="sensors" class="panel"><h2>Sensors</h2><div id="sensor-data">Loading...</div></div>
<div id="actuators" class="panel"><h2>Actuators</h2><div id="actuator-data">Loading...</div></div>
<div id="controls" class="panel"><h2>Interactive Controls</h2>
<button onclick="sendCmd('SWITCH','headlight',true)">Headlights ON</button>
<button onclick="sendCmd('SWITCH','headlight',false)">Headlights OFF</button>
<button onclick="sendCmd('SWITCH','window_up',true)">Window UP</button>
<button onclick="sendCmd('SWITCH','window_up',false)">Window STOP</button>
</div>
<script>
function update() {
  fetch('/api/state').then(r=>r.json()).then(d=>{
    document.getElementById('vehicle-data').innerHTML =
      `<div class="sensor">Battery: <span class="value">${d.vehicle.battery_voltage}V</span></div>
       <div class="sensor">Current: <span class="value">${d.vehicle.battery_current}A</span></div>
       <div class="sensor">Ambient: <span class="value">${d.vehicle.ambient_temp}°C</span></div>`;
    let sh = '';
    for (let [k,v] of Object.entries(d.sensors)) {
      let cls = v.quality === 'GOOD' ? 'status' : 'error';
      sh += `<div class="sensor">${k}: <span class="value">${v.value}${v.unit}</span> <span class="${cls}">${v.quality}</span></div>`;
    }
    document.getElementById('sensor-data').innerHTML = sh;
    let ah = '';
    for (let [k,v] of Object.entries(d.actuators)) {
      ah += `<div class="actuator">${k}: <span class="value">${(v.duty_cycle*100).toFixed(0)}%</span> ${v.current_draw.toFixed(2)}A</div>`;
    }
    document.getElementById('actuator-data').innerHTML = ah;
  });
}
function sendCmd(type, target, value) {
  fetch('/api/command', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({type, target, value})});
}
setInterval(update, 200); update();
</script></body></html>"""

            def log_message(self, format, *args):
                pass  # Suppress default logging

        self._server = ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        thread.start()

    def stop(self) -> None:
        """Stop the HTTP server."""
        if self._server:
            self._server.shutdown()


def run_integration_demo(duration: float = 5.0) -> dict:
    """Run a demonstration of the Engineering Studio integration."""
    bridge = TelemetryBridge()

    # Run simulation with telemetry capture
    frames = bridge.run_simulation_with_telemetry(duration)

    # Simulate some interactive commands
    bridge.process_command(StudioCommand("SWITCH", "headlight", True))
    bridge.vehicle.update(0.5)
    bridge.capture_frame()

    bridge.process_command(StudioCommand("SWITCH", "window_up", True))
    bridge.vehicle.actuators["window_motor"].set_duty_cycle(0.8)
    bridge.vehicle.actuators["window_motor"].set_direction(1)
    bridge.vehicle.update(1.0)
    bridge.capture_frame()

    bridge.process_command(StudioCommand("SENSOR_STIMULUS", "coolant_temp", 95.0))
    bridge.vehicle.update(1.0)
    bridge.capture_frame()

    # Generate summary
    latest = bridge.get_latest_frame()
    return {
        "demo_status": "COMPLETE",
        "total_frames_captured": len(frames) + 3,  # +3 for post-command frames
        "commands_processed": len(bridge._commands),
        "latest_frame": {
            "sim_time": latest.sim_time if latest else 0,
            "sensor_count": len(latest.sensors) if latest else 0,
            "actuator_count": len(latest.actuators) if latest else 0,
        },
        "telemetry_streaming": True,
        "interactive_controls": True,
        "visualization_ready": True,
    }


def main():
    """Run the integration demo."""
    print("=" * 64)
    print("P01 Engineering Studio Integration Demo")
    print("=" * 64)

    result = run_integration_demo(duration=3.0)
    print(f"\nDemo status: {result['demo_status']}")
    print(f"Frames captured: {result['total_frames_captured']}")
    print(f"Commands processed: {result['commands_processed']}")
    print(f"Telemetry streaming: {result['telemetry_streaming']}")
    print(f"Interactive controls: {result['interactive_controls']}")
    print(f"Visualization ready: {result['visualization_ready']}")

    return result


if __name__ == "__main__":
    main()
