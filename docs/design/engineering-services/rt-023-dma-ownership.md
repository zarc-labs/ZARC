# ZARC-RT-023 — candidate DMA and shared-memory ownership boundary

Adds an aligned buffer ownership state machine with mandatory target-specific preparation and completion callbacks, explicit cancellation-pending state, generation-based stale completion refusal and latched fault on boundary failure. Native driver still owns hardware access, cache/barrier implementation and synchronized completion. Test fixtures cover transition ordering and refusal, not physical DMA or cache behavior. No target acceptance claimed.
