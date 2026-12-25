"""Summarize supplied stack, heap and pool high-water observations for ZARC-RT-012.

The law moved to :mod:`engineering.platform.runtime_memory_summary`, verbatim, and this module
re-exports it so that every existing import path keeps resolving to the same function object.
The move is what retires the last `platform` -> `simulation` statement recorded as debt in
[docs/architecture/package-layering.md](../../../docs/architecture/package-layering.md):
`engineering.platform.memory_runtime_evidence` binds a timed review to this summary, so the
accounting rule has to sit at or below `platform`, and it computes over caller-supplied pinned
records rather than running any simulation.
"""
# SPDX-License-Identifier: Apache-2.0
from engineering.platform.runtime_memory_summary import (
    MAX_BYTES, MAX_REGIONS, MAX_SAMPLES, MAX_TIME, summarize_runtime_memory,
)
