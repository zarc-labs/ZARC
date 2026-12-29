# Intra-ECU IPC candidate

The `zarc/ipc.h` API carries the existing 20-byte ZARC request between a
single producer and single consumer using a bounded eight-slot ring. Allocate
one channel per direction. Initialize once before starting either endpoint.
A full channel returns ZARC_FULL and an empty channel returns ZARC_UNAVAILABLE.
The consumer must apply its own authenticated-principal policy with
zarc_admit before performing an effect. Transport delivery grants no authority.

The implementation requires identical C ABI, lock-free unsigned atomics and
coherent shared memory with release/acquire ordering. The platform must
provide shared-memory mapping, isolation, cache coherence and endpoint
scheduling. Do not initialize or reset while either endpoint is running.
This is a candidate transport, with no safety qualification or hardware
mailbox, interrupt, DMA, noncoherent-cache or heterogeneous-ABI binding.

Linux CI compiles with GCC and Clang and exercises full/empty handling,
100,000 ordered threaded admissions and 100,000 messages between processes
through shared memory. Run locally on Linux with

```sh
cc -std=c11 -Wall -Wextra -Werror -pedantic -pthread \
  -I src/runtime/core/include src/runtime/core/src/core.c \
  src/runtime/core/src/ipc.c src/runtime/core/tests/test_ipc.c -o /tmp/zarc-ipc-test
/tmp/zarc-ipc-test
```

The Linux process test uses a shared mmap on one host. It does not establish
communication between independently booted QEMU or Renode cores. Those
platforms require explicit memory-map, interrupt and cache bindings and
separate end-to-end tests.
