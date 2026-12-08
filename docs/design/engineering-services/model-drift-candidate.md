# ZARC-ADOPT-067 - bounded model monitoring candidate

Status: candidate development; acceptance NOT RUN.

The selected synthetic host fixture compares one fixed-point feature mean against a caller-declared reference. The policy binds the declared model identity, feature, unit, reference mean, permitted mean deviation, minimum and maximum sample counts and maximum age. The candidate refuses a mismatched model, feature, unit, future or nonmonotonic timestamps and inventories exceeding the declared count. Stale, unavailable or invalid observations, or insufficient valid observations, produce an unavailable summary. An exact integer comparison identifies a deviation beyond the declared limit without rounding. The report retains counts and an exact rational mean difference, not the original samples.

The selected limit is a maximum of 256 samples per call and magnitude at most 1,000,000 fixed-point units; the candidate processes the bounded input once. These are development fixture limits, not approved on-device resource budgets. The caller supplies the observation window, policy and time. The candidate does not authenticate the source, monitor all distribution changes, schedule periodic execution, measure target delay, monitor actual model performance, change a model or grant inference or deployment authority. A target-specific approved policy, actual resource and latency measurements, model quality evidence and independent qualification remain open.

Run `PYTHONPATH=src:. python -m unittest -v tests.platform.test_model_drift` from a full checkout. Record actual exact-revision execution and limitations. No product acceptance is inferred.
