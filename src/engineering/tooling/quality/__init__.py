# SPDX-License-Identifier: Apache-2.0
"""Gates that measure the engineering tooling surface itself.

Two commands live here: `check_tooling_surface` reconciles the tool catalog
with the `__main__` guards that actually exist in `src/engineering`, and
`measure_coverage` runs the bounded Python coverage claim. Both are pure
measurement: neither authoring nor approving anything.
"""
