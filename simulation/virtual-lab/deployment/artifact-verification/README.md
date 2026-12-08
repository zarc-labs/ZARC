# Artifact verification

Binary identity verification between virtual and physical deployment artifacts.

## Purpose

This directory contains evidence and verification procedures that confirm virtual and physical deployments use identical binary artifacts.

## Binary identity requirements

1. Same source revision
2. Same compiler and linker
3. Same target configuration and device tree
4. Same OS and drivers
5. Same application and middleware
6. Same bootloader and firmware memory layout
7. Same artifact SHA-256
8. No simulator-specific replacement of production software
9. No recompilation during virtual deployment
10. No hidden substitution with host Python or C++ implementations

## Verification procedure

For each deployed artifact:

1. Record the artifact SHA-256 at build time
2. Record the artifact SHA-256 at virtual deployment
3. Record the artifact SHA-256 at physical deployment
4. Verify all three hashes match
5. Record the build manifest (toolchain, source revision, configuration)

## Current status

- No artifacts have been built for virtual deployment
- Binary identity verification is pending production-target builds
- Virtual and physical deployment paths must use identical artifacts

## Limitations

- If physical flashing uses a BIN or HEX derived from an ELF, both must be generated during the original build
- The loaded memory contents must be demonstrably equivalent
- Hardware models, external stimuli and observation tools can differ; the deployed software must not
