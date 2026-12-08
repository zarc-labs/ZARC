# ZARC-NET-007: implement bounded zonal traffic admission and congestion accounting

Frozen requirement: ZARC-NET-007.

Selected deterministic traffic classes identify interface, application, profile and direction. Exclusive bandwidth reservations, bounded queues, wire-byte charges, drop-new congestion and expired-frame dispositions protect the real-time fixture under competing bulk traffic. Report contains allocation, workload, drop counts, high-water queue usage and logical latency. Actual physical timing, approved workload and calibrated uncertainty are not established; virtual ticks are not physical measurements.

Verification: tests/platform/test_zonal_traffic.py. No physical device is required by these tests. Acceptance NOT RUN until the configured verification and review are recorded.
