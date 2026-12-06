# Functional virtual ECU lab

This isolated reference implements a configurable inventory of up to 64 ECU identities,
declared ARM/RISC-V ISA labels and memory sizes, up to 128 named peripherals per
ECU, and a deterministic logical-tick event queue. Configuration is atomic;
invalid fields, unallocated ports, out-of-range values and past ticks are rejected.
Start, stop, reset, step and observation are available. Events sharing one tick
apply in insertion order. GPIO is a binary value; ADC/DAC use unsigned 16-bit
codes; PWM uses basis points; timer is an unsigned 31-bit value. These are
abstract fixture domains, not specifications for selected production hardware.

No instructions execute, memory is declared rather than emulated, and peripheral
values do not represent electrical behavior, waveforms, autonomous timers or
hardware conversion accuracy. No real-time, native Renode/QEMU, distributed
clock synchronization, product ECU allocation, or acceptance claim. This is
separate from the existing recorded and native Renode interfaces until their
contracts are reconciled. Functional tests cover configuration, lifecycle,
ordering and refusal behavior.
