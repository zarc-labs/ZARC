# FreeRTOS Cortex-M3 virtual firmware fixture

WP05/18, IDC14. Proposed standalone resource-constrained ECU target.
Uses the actual upstream FreeRTOS-Kernel V11.2.0 ARM_CM3 port and heap_4
at commit 0adc196d4bd52a2d91102b525b0aafc1e14a2386 (MIT). No upstream
source copied into ZARC. Startup and linker configuration target QEMU
MPS2 AN385. UART address and QEMU priority/clock model are consistent with
the upstream MPS2 demo; these are not physical board qualification settings.
See https://github.com/FreeRTOS/FreeRTOS-Kernel/tree/V11.2.0 and
https://github.com/FreeRTOS/FreeRTOS/tree/main/FreeRTOS/Demo/CORTEX_MPS2_QEMU_IAR_GCC.

Use a clean trusted kernel checkout at the exact commit, GNU Arm Embedded
compiler with newlib/nosys specs, and a QEMU executable supporting mps2-an385.
From this directory:

    sh build.sh /absolute/path/to/FreeRTOS-Kernel /tmp/zarc-freertos-build
    python run.py /absolute/path/to/qemu-system-arm /tmp/zarc-freertos-build/firmware.elf /tmp/zarc-freertos-run

The firmware tests queue capacity and empty/full refusal, FIFO order,
two scheduled tasks, tick-driven delays and receive timeout. Native UART
markers must match exactly; host stops the virtual machine only after the
completion marker, and retains log, firmware digest and QEMU version.
Keep the ZARC commit, compiler.txt, ELF/map, and exact kernel checkout
identity alongside result.json. No host devices or networks attached.
No semihosting. Use fresh output directories. Native build and QEMU
execution are NOT RUN at authoring. Startup assembly and host parser checks
are not execution evidence. No physical timing, RTOS certification,
peripheral fidelity, production ECU admission or requirement acceptance.
