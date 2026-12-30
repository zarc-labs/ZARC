# Shared-memory domain IPC example

The C11 channel supports one producer and one consumer per channel. Allocate one
channel per direction in memory mapped by both domains. The platform must
provide coherent shared memory, compatible C ABI and lock-free 32-bit atomics.
Initialize once while both domains are stopped, then attach using the expected
epoch. Never reinitialize while either domain is active. Each message contains
a nonzero topic and up to 64 bytes. Full queues reject writes without blocking.
A corrupt frame returns INCOMPATIBLE and requires quiescing and reinitializing
the channel at a new epoch.

The platform integration must provide memory mapping, access control, startup
coordination and optional interrupt/doorbell notification. This example does
not configure an interprocessor controller or establish a real-time guarantee.
Non-coherent caches require a separate platform-specific implementation.

From this directory, compile the deterministic tests using a C11 compiler.

```sh
cc -std=c11 -Wall -Wextra -Wpedantic -Werror test_domain_ipc.c -o test_domain_ipc
./test_domain_ipc
```

On a POSIX host, add `-pthread -DZARC_IPC_PTHREAD_TEST` to also exercise
100,000 ordered messages between concurrent threads. This host test does not
validate cross-core cache coherence or an actual Zephyr IPC backend.
