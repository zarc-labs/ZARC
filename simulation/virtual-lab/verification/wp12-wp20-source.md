# WP-12 through WP-20: native integration source campaign

This campaign extends existing reference components; it neither changes the
controlled SRS 5.0.0 nor closes any acceptance criterion.

| Work package | Source integration | Remaining boundary |
| --- | --- | --- |
| WP-12 | Native Linux two-CPU affinity, native Zephyr two-context bounded queue, replica compare, mixed guest grants | Vendor hardware lockstep/split-lock, actual AMP memory/interrupt allocations and physical interference |
| WP-13 | Existing QEMU guest provider with independent peer restart/stop fixture; explicit optional ARM64 KVM Linux guest profile | Actual KVM execution and reviewed device/memory/interrupt isolation, physical-state correlation |
| WP-14 | Native two-path observation receiver, expiry, epoch, duplicate/conflict refusal, actual isolated UDP loopback failover regression | Independent native automotive paths, selected profile and independent peer/authority verification |
| WP-15 | Native Zephyr runtime PM get/put, reference count, failed resume and timer-driven wake on virtual fixture device | System suspend and wake-capable peripheral drivers, network management, frequency transitions and energy |
| WP-16 | Bounded authorized read-only diagnostic session connected to offline P01 journal inspection | Full approved diagnostic service catalog, selected native UDS/DoIP/SOVD/ODX profiles and independent authorized clients |
| WP-17 | Same native guest firmware built for ARM M3, RV32 and RV64, mixed live guest observations and independent reset; RV64 native application test profile | Executed mixed campaign and selected board/peripheral/physical admission |
| WP-18 | Explicit pinned optional PyTorch CUDA worker, independent numerical reference, no CPU substitution, advisory-only and timeout behavior | Actual GPU and approved DSP/NPU backends, independent interference/resource and deadline evidence |
| WP-19 | Touched source corrections, strict GCC native C screening and C++ warning-as-error guest build | Exact-revision full-tree screening, manual coding-rule review and all findings disposition |
| WP-20 | 26 controlled requirement context links and source validation for all nine packages | Full criterion-level mapping of every applicable requirement and clause, independent evidence |

## Source checks, independently of hosted CI

Use a clean checkout with GCC (including its analyzer), CMake, Python and
the existing host dependencies. Create a fresh output directory:

Historical campaign command (retired from the active tree; [historical script](https://github.com/zarc-labs/ZARC/blob/69bcacce7b4f9faa0a9d655793781e1e10d76ee9/simulation/virtual-lab/verification/run-wp12-wp20-source.sh)):

    export ZARC_EXPECTED_COMMIT="$(git rev-parse HEAD)"
    bash simulation/virtual-lab/verification/run-wp12-wp20-source.sh /tmp/zarc-wp-source

The trace report checks candidate test/source selectors against the frozen
requirement and clause inventory and lists everything outside this
campaign's context. A link is not a verdict. Optional CUDA execution only
runs when ZARC_CUDA_RUNTIME_VERSION specifies an installed, explicitly pinned
CUDA build and the GPU is available; no substitute CPU result is accepted.

## Native target campaign

With the existing pinned Zephyr 4.2.0 workspace and SDK 0.17.2, set
WEST_WORKSPACE, ZEPHYR_SDK_INSTALL_DIR, QEMU_BINARY, QEMU_RISCV32_BINARY,
QEMU_RISCV64_BINARY and ZARC_EXPECTED_COMMIT to the admitted local paths
and revision. Run:

    bash simulation/providers/runtime-qemu/run-mixed.sh /tmp/zarc-mixed

The mixed runner retains exact image/configuration/tool hashes and actual
guest protocol results. The native application suite also admits RV64.
Run the separate device-runtime power fixture with the pinned upstream
Twister board runner. For the Linux guest, the existing
simulation/os-profiles/linux-virt runner supports an explicit
--acceleration kvm option only on an ARM64 host with /dev/kvm; there is
no silent TCG fallback. The TCG and KVM profiles are different configurations.

Neither replica comparison nor guest logical grants constitute hardware
lockstep or exact heterogeneous clock synchronization. The UDP test uses
loopback only. The diagnostic inspector opens no remote listener and never
mutates stored records. AI outputs carry no physical-resource authority.
