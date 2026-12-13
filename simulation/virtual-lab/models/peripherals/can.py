"""Behavioural CAN stand-in for the virtual hardware lab - NOT a CAN protocol model.

MODEL_SCOPE: behavioural-approximation, not protocol-conformant.

This module is a host-side queue and state-label helper. It does not implement
CAN 2.0A / ISO 11898-1 and must not be cited as a protocol provider, a protocol
model or as protocol-timing evidence. Concrete divergences from the standard:

* Error confinement uses one counter (``error_count``) and the thresholds
  ``MODEL_ERROR_PASSIVE_ABOVE = 10`` / ``MODEL_BUS_OFF_ABOVE = 20``. CAN 2.0A
  uses separate transmit/receive error counters (TEC/REC) with
  error-passive above 128 and bus-off above 255. The labels ACTIVE, PASSIVE and
  BUS_OFF here are names only; the numbers are not the standard's.
* A single a-priori bit dominance rule replaces arbitration: ``CANBus.broadcast``
  copies a message to every other controller in the same call, so there is no
  arbitration loss, no identifier precedence, no bus load and no collisions.
* No bit timing, sample point, synchronisation jump width, inter-frame
  spacing, error frames, overload frames or bus-off recovery sequence
  (CAN 2.0A requires 128 occurrences of 11 recessive bits before reconnecting).
  ``clear_errors`` returns a bus-off controller to ACTIVE immediately.
* ``bitrate`` and ``timestamp`` are carried as data. Nothing in this module
  converts either into a delay, so ``process_transmissions`` models zero
  propagation and ``timestamp`` is a caller-supplied label.
* ``extended`` does not change identifier width, and payload length is never
  checked against the 8-byte CAN 2.0A or 64-byte CAN FD limits; accepting a
  64-byte payload here is not CAN FD support.
* ``tx_buffer``/``rx_buffer`` are ``deque(maxlen=64)``. Overflow silently drops
  the oldest frame; a real controller reports overrun and keeps the frame.

Integration status of this directory is recorded in
``simulation/virtual-lab/models/SCOPE.json`` and enforced by
``python -m engineering.tooling.simulation.verify_model_scope``.
"""
# SPDX-License-Identifier: MIT
from dataclasses import dataclass, field
from typing import Optional
from collections import deque

MODEL_SCOPE = "behavioural-approximation, not protocol-conformant"
PROTOCOL_REFERENCE = "CAN 2.0A / ISO 11898-1"
PROTOCOL_CONFORMANT = False
# Declared model thresholds. Deliberately NOT the CAN 2.0A values below.
MODEL_ERROR_PASSIVE_ABOVE = 10
MODEL_BUS_OFF_ABOVE = 20
# Recorded for contrast only; this module never evaluates against them.
STANDARD_ERROR_PASSIVE_ABOVE = 128
STANDARD_BUS_OFF_ABOVE = 256
BUFFER_DEPTH = 64


@dataclass
class CANMessage:
    """Identifier, payload and caller-supplied label; no frame format enforcement."""
    message_id: int
    data: bytes
    extended: bool = False
    timestamp: float = 0.0
    source_ecu: str = ""


@dataclass
class CANController:
    """Host-side FIFO pair with a label that tracks ``error_count``.

    No bit timing, no arbitration, no error frames. See the module docstring for
    the threshold divergence from CAN 2.0A.
    """
    controller_id: str
    bitrate: int = 500000  # Declarative only; never used to advance time.
    tx_buffer: deque = field(default_factory=lambda: deque(maxlen=BUFFER_DEPTH))
    rx_buffer: deque = field(default_factory=lambda: deque(maxlen=BUFFER_DEPTH))
    error_count: int = 0
    bus_state: str = "ACTIVE"  # ACTIVE, PASSIVE, BUS_OFF (label approximations)
    
    def transmit(self, message: CANMessage) -> bool:
        """Transmit CAN message."""
        if self.bus_state == "BUS_OFF":
            return False
        self.tx_buffer.append(message)
        return True
    
    def receive(self) -> Optional[CANMessage]:
        """Receive CAN message from buffer."""
        if self.rx_buffer:
            return self.rx_buffer.popleft()
        return None
    
    def inject_message(self, message: CANMessage) -> None:
        """Inject message into receive buffer (from bus)."""
        self.rx_buffer.append(message)
    
    def get_pending_tx(self) -> list[CANMessage]:
        """Get pending transmit messages."""
        return list(self.tx_buffer)
    
    def clear_tx(self) -> None:
        """Clear transmit buffer."""
        self.tx_buffer.clear()
    
    def inject_error(self) -> None:
        """Relabel the state from a single counter; no CAN error frame is modelled.

        Thresholds are the declared approximations ``MODEL_ERROR_PASSIVE_ABOVE``
        (10) and ``MODEL_BUS_OFF_ABOVE`` (20), not the CAN 2.0A 128/256 values.
        """
        self.error_count += 1
        if self.error_count > MODEL_ERROR_PASSIVE_ABOVE:
            self.bus_state = "PASSIVE"
        if self.error_count > MODEL_BUS_OFF_ABOVE:
            self.bus_state = "BUS_OFF"
    
    def clear_errors(self) -> None:
        """Instantly relabel as ACTIVE; CAN 2.0A bus-off recovery is not modelled."""
        self.error_count = 0
        self.bus_state = "ACTIVE"


@dataclass
class CANBus:
    """Copy-fan-out helper labelled a bus; not a shared medium.

    Delivery is immediate and lossless apart from the silent ``maxlen`` drop in
    each controller buffer. There is no arbitration, bus occupancy, propagation
    delay or node-removal behaviour.
    """
    bus_id: str
    controllers: dict[str, CANController] = field(default_factory=dict)
    message_log: list[CANMessage] = field(default_factory=list)
    
    def connect_controller(self, controller: CANController) -> None:
        """Connect controller to bus."""
        self.controllers[controller.controller_id] = controller
    
    def broadcast(self, message: CANMessage, source_id: str) -> None:
        """Broadcast message to all connected controllers."""
        if source_id not in self.controllers:
            return
        
        self.message_log.append(message)
        
        # Deliver to all other controllers
        for ctrl_id, controller in self.controllers.items():
            if ctrl_id != source_id:
                controller.inject_message(message)
    
    def process_transmissions(self, current_time: float) -> None:
        """Relabel pending frames and fan them out in the same call.

        ``current_time`` is stamped, never waited on: delivery latency is zero by
        construction, so this is not a transmission-time model.
        """
        for ctrl_id, controller in self.controllers.items():
            pending = controller.get_pending_tx()
            for msg in pending:
                msg.timestamp = current_time
                msg.source_ecu = ctrl_id
                self.broadcast(msg, ctrl_id)
            controller.clear_tx()
