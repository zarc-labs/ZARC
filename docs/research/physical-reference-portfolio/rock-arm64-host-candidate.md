# Issue #887 — CPU-only ARM64 HOST/H1 selection increment

Public documentation consulted 2026-12-13. Board families, not admitted exact SKUs:
| Candidate | SoC | Vendor-described wired Ethernet | Disposition |
|---|---|---|---|
| Existing Linux host | Unselected | Unverified | Prefer already available lawful host |
| ROCK 5B | RK3588 | 2.5 GbE | Candidate |
| ROCK 5A | RK3588S | 1 GbE | Candidate |
| ROCK 5C standard | RK3588S2 | 1 GbE | Candidate |
| ROCK 5C Lite | RK3582 | 1 GbE family description; exact SKU confirm | Separate candidate |
| ROCK 3A | RK3568 | 1 GbE | Candidate |
| ROCK 3C | RK3566 | 1 GbE | Candidate |

Sources: https://docs.radxa.com/en/rock5/rock5b/getting-started/introduction ; https://docs.radxa.com/en/rock5/rock5a/getting-started/introduction ; https://docs.radxa.com/en/rock5/rock5c/getting-started/introduction ; https://docs.radxa.com/en/rock3/rock3a ; https://docs.radxa.com/en/rock3/rock3c ; https://docs.radxa.com/en/software-support-matrix/rockchip . Linux v7.0 arch/arm64/boot/dts/rockchip/rk3588-rock-5b.dts inspected blob da13dafcbc823b8b732f6b162ff2e15d9ea0532d declares Radxa ROCK 5B. This is not a booted image. No RAM SKU, carrier revision, boot media, storage, cooling, USB configuration, accessory-inclusive quote, power supply or serial recovery capability admitted; all remain unknown at exact configuration level. Compare actual upstream and BSP revisions/config/patches/rootfs hashes, update ownership and security support before admission. Required minimum for the candidate H1 scope: CPU, local storage, wired peer communication and recoverable console; GPU/NPU/video not required.

New focused GitHub workflow builds the selected portable package, runs CTest, installs it into a fresh prefix and builds/runs its existing SDK consumer on a hosted AArch64 runner with architecture assertion, no accelerator dependencies. Retains source, host and artifact identity. Hosted AArch64 software execution does not constitute a physical ROCK test or complete native suite. Exact supported runner availability is unverified until run. Three cold boots and three peer restart/link loss trials, readiness/fresh snapshot, resource limits and PL-010 disposition remain NOT RUN. #890 boot rights, #831 admission and #832 funding gates stay intact.
