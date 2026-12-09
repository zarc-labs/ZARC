# Virtual lab monitoring

Real-time observation and evidence collection during virtual vehicle execution.

## Purpose

The monitoring layer collects observable behavior from the virtual vehicle during execution, including UART output, network traffic, signal values, resource utilization and timing information.

## Monitoring targets

- **UART / serial output**: Firmware debug and diagnostic messages
- **Network traffic**: CAN, CAN FD, LIN, FlexRay, Automotive Ethernet messages
- **Signal values**: GPIO, ADC, PWM states and transitions
- **Resource utilization**: CPU load, memory usage, bus bandwidth
- **Timing information**: Task execution times, interrupt latencies, network delays
- **Fault conditions**: Error counters, watchdog events, communication timeouts

## Current status

- Individual monitoring tools exist for separate verification suites
- No unified monitoring infrastructure for complete vehicle execution
- Evidence collection is not yet centralized

## Design goals

- Non-intrusive observation that does not affect virtual hardware behavior
- Timestamped, correlated evidence from all virtual ECUs and networks
- Evidence format suitable for traceability to SRS requirements
- Support for both real-time observation and post-mortem analysis
- Comparison with physical hardware evidence when available

## Limitations

- Virtual hardware timing does not represent physical hardware timing
- Some monitoring points may require simulator-specific instrumentation
- Evidence comparison between virtual and physical requires careful interpretation

## Retired standalone tooling

The standalone synthetic host resource and clock-reporting utilities have been retired from the active tree. They were not connected to the active CI or native target campaigns; their historical source remains available in the pre-cleanup revision. This does not close any monitoring or timing qualification gap.
