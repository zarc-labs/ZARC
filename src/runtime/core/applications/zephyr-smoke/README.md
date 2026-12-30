# ZARC Zephyr runtime smoke application

This application links the ZARC native runtime, observation codec and bounded
queue directly into a Zephyr image. It composes two services, starts them,
dispatches a simulated observation through the queue and resource broker,
checks the output, and stops the runtime. It emits
`ZARC-ZEPHYR-SMOKE PASS` only after all checks succeed.

From a configured Zephyr west workspace with the Zephyr SDK installed,
replace ZARC_ROOT with the absolute path to the ZARC checkout:

```sh
west build -b mps2/an385 ZARC_ROOT/src/runtime/core/applications/zephyr-smoke -d build/zarc-smoke
west build -d build/zarc-smoke -t run
```

For automated console verification, use Zephyr's twister against this
application with a supported runnable platform. The configured platforms are
mps2/an385 and native_sim/native/64. A build alone is not a runtime pass.

This smoke application exercises the real ZARC code on Zephyr with a modeled
resource broker. It does not configure Ethernet, CAN or multicore IPC.
