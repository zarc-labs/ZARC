"""CAN peripheral model for virtual hardware lab."""
# SPDX-License-Identifier: MIT
from dataclasses import dataclass, field
from typing import Optional
from collections import deque


@dataclass
class CANMessage:
    """CAN bus message."""
    message_id: int
    data: bytes
    extended: bool = False
    timestamp: float = 0.0
    source_ecu: str = ""


@dataclass
class CANController:
    """CAN controller with transmit/receive buffers."""
    controller_id: str
    bitrate: int = 500000  # 500 kbps default
    tx_buffer: deque = field(default_factory=lambda: deque(maxlen=64))
    rx_buffer: deque = field(default_factory=lambda: deque(maxlen=64))
    error_count: int = 0
    bus_state: str = "ACTIVE"  # ACTIVE, PASSIVE, BUS_OFF
    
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
        """Inject error for fault testing."""
        self.error_count += 1
        if self.error_count > 10:
            self.bus_state = "PASSIVE"
        if self.error_count > 20:
            self.bus_state = "BUS_OFF"
    
    def clear_errors(self) -> None:
        """Clear errors and reset state."""
        self.error_count = 0
        self.bus_state = "ACTIVE"


@dataclass
class CANBus:
    """CAN bus connecting multiple controllers."""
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
        """Process all pending transmissions."""
        for ctrl_id, controller in self.controllers.items():
            pending = controller.get_pending_tx()
            for msg in pending:
                msg.timestamp = current_time
                msg.source_ecu = ctrl_id
                self.broadcast(msg, ctrl_id)
            controller.clear_tx()
