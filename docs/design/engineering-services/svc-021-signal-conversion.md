# ZARC-SVC-021 — candidate typed integer signal conversion with explicit units and quality

Uses the existing typed observation validator at both boundaries. Explicit rational source/target scales, unit multiplier/offset, signed range, ties-away rounding and reject/saturate policy preserve observation identity, timestamp and unavailable/invalid quality. Exact range checks precede rounding; unavailable values use the fixture zero placeholder. Approved mapping, independent peer golden-vector comparison and native target integration remain outstanding.
