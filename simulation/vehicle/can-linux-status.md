# Linux CAN controller status provider

Trace: ZARC-ADOPT-011, ZARC-CON-012.

Read-only iproute2 controller observations are admitted against explicitly allocated nominal and FD data bitrates, CAN MTU, interface identity and selected controller modes. Bus-off, incompatible configuration, removal or replacement invalidate the prior availability generation. Recovery requires a fresh observation and explicit approval. The provider never resets, changes or transmits on the controller. Tests mock management output; physical bit timing, driver error reporting and independent peer verification remain outstanding. Acceptance NOT RUN.

Reference: https://github.com/iproute2/iproute2/blob/v6.12.0/ip/iplink_can.c
