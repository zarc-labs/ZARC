"""GPIO peripheral model for virtual hardware lab."""
# SPDX-License-Identifier: MIT
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class GPIOPin:
    """Single GPIO pin with input/output capability."""
    pin_id: str
    mode: str = "INPUT"  # INPUT, OUTPUT, ANALOG
    value: bool = False
    pull: str = "NONE"  # NONE, UP, DOWN
    interrupt_enabled: bool = False
    interrupt_edge: str = "NONE"  # NONE, RISING, FALLING, BOTH
    interrupt_pending: bool = False
    
    def set_output(self, value: bool) -> None:
        """Set output value."""
        if self.mode == "OUTPUT":
            old_value = self.value
            self.value = value
            if self.interrupt_enabled and old_value != value:
                if self.interrupt_edge == "BOTH" or \
                   (self.interrupt_edge == "RISING" and value) or \
                   (self.interrupt_edge == "FALLING" and not value):
                    self.interrupt_pending = True
    
    def read_input(self) -> bool:
        """Read input value."""
        return self.value
    
    def set_input(self, value: bool) -> None:
        """Set input value (from external stimulus)."""
        if self.mode == "INPUT":
            old_value = self.value
            self.value = value
            if self.interrupt_enabled and old_value != value:
                if self.interrupt_edge == "BOTH" or \
                   (self.interrupt_edge == "RISING" and value) or \
                   (self.interrupt_edge == "FALLING" and not value):
                    self.interrupt_pending = True
    
    def clear_interrupt(self) -> None:
        """Clear pending interrupt."""
        self.interrupt_pending = False


@dataclass
class GPIOPort:
    """GPIO port with multiple pins."""
    port_id: str
    pin_count: int = 16
    pins: dict[str, GPIOPin] = field(default_factory=dict)
    
    def __post_init__(self):
        """Initialize pins."""
        for i in range(self.pin_count):
            pin_id = f"{self.port_id}_PIN{i}"
            self.pins[pin_id] = GPIOPin(pin_id=pin_id)
    
    def configure_pin(self, pin_id: str, mode: str, pull: str = "NONE") -> None:
        """Configure pin mode and pull."""
        if pin_id in self.pins:
            self.pins[pin_id].mode = mode
            self.pins[pin_id].pull = pull
    
    def write_pin(self, pin_id: str, value: bool) -> None:
        """Write to output pin."""
        if pin_id in self.pins:
            self.pins[pin_id].set_output(value)
    
    def read_pin(self, pin_id: str) -> bool:
        """Read pin value."""
        if pin_id in self.pins:
            return self.pins[pin_id].read_input()
        return False
    
    def enable_interrupt(self, pin_id: str, edge: str) -> None:
        """Enable interrupt on pin."""
        if pin_id in self.pins:
            self.pins[pin_id].interrupt_enabled = True
            self.pins[pin_id].interrupt_edge = edge
    
    def get_pending_interrupts(self) -> list[str]:
        """Get list of pins with pending interrupts."""
        return [pin_id for pin_id, pin in self.pins.items() if pin.interrupt_pending]
