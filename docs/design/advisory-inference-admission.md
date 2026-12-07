# Advisory inference admission

ZARC-ADOPT-054/056/059: `AdvisoryProvider` admits only bounded declarative
linear artifacts with separately pinned metadata and input fingerprints, exact
model identity, supported schema, preprocessing, precision and runtime version.
A dedicated child process executes the selected built-in evaluator; timeout,
unavailable provider and mismatched output withdraw the advisory. Explicit
stop/start invalidates output and advances provider epoch. Output expires
against the local monotonic clock; concurrent operations refuse busy. No
arbitrary executable model loading or execution authority. No calibrated
target timing, deterministic workload isolation measurement, externally
authenticated provenance, general runtime compatibility or production approval.
