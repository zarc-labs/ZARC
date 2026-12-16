"""Bounded configurable native Renode IO scenario and exact guest capture parser."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import hashlib
import re

MAX_STEPS = 16
MAX_CAPTURE = 1024 * 1024
_ADC = {0: 0, 1650000: 32768, 3300000: 65535}
_FIELDS = {"button", "adc_uv", "dac_code", "pwm_bp", "timer_ms"}
_RESULT = re.compile(r"ZARC-IO RESULT ([0-9]{1,2}) ([01]) ([0-9]{1,5}) ([0-9]{1,4}) ([0-9]{1,5}) ([0-9]{1,6}) (UNUSED [0-9]{1,8}|UNAVAILABLE -?[0-9]{1,8})")


def default_scenario():
    return [
        {"button": 0, "adc_uv": 0, "dac_code": 0, "pwm_bp": 0, "timer_ms": 20},
        {"button": 1, "adc_uv": 1650000, "dac_code": 2048, "pwm_bp": 5000, "timer_ms": 30},
        {"button": 0, "adc_uv": 3300000, "dac_code": 4095, "pwm_bp": 2500, "timer_ms": 40},
    ]


def _need(condition, reason):
    if not condition:
        raise ValueError(reason)


def validate_scenario(steps):
    """Only supported ADC calibration points and independently assertable PWM duties."""
    _need(type(steps) is list and 1 <= len(steps) <= MAX_STEPS, "invalid scenario step count")
    for step in steps:
        _need(type(step) is dict and set(step) == _FIELDS, "invalid scenario fields")
        _need(all(type(value) is int for value in step.values()), "scenario values must be integers")
        _need(step["button"] in (0, 1) and step["adc_uv"] in _ADC and
              0 <= step["dac_code"] <= 4095 and step["pwm_bp"] in (0, 2500, 5000, 7500) and
              10 <= step["timer_ms"] <= 500, "scenario stimulus outside supported domain")
    return deepcopy(steps)


def plan_tsv(steps):
    """Canonical numeric plan: no shell or Robot commands in user configuration."""
    rows = validate_scenario(steps)
    return "".join("%d\t%d\t%d\t%d\t%d\t%d\n" %
                   (i, row["button"], row["adc_uv"], row["dac_code"], row["pwm_bp"], row["timer_ms"])
                   for i, row in enumerate(rows)).encode("ascii")


def observations(steps, raw):
    """Bind each actual guest marker to one ordered plan step.

    Call only after the independent Renode Robot oracle passes. Do not infer
    physical voltage, exact measured PWM duty, or stack capacity from this data.
    """
    steps = validate_scenario(steps)
    _need(type(raw) is bytes and 0 < len(raw) <= MAX_CAPTURE, "invalid IO UART capture")
    rows = []
    ready = False
    for line in raw.decode("utf-8", errors="strict").splitlines():
        if not line.startswith("ZARC-IO "):
            continue
        if line == "ZARC-IO READY":
            _need(not ready and not rows, "duplicate native boot marker")
            ready = True
            continue
        match = _RESULT.fullmatch(line)
        _need(ready and match is not None and len(rows) < len(steps), "unexpected native IO record")
        sequence, button, adc, dac, pwm, elapsed = map(int, match.groups()[:6])
        target = steps[len(rows)]
        _need(sequence == len(rows) and button == target["button"] and adc == _ADC[target["adc_uv"]]
              and dac == target["dac_code"] and pwm == target["pwm_bp"], "native IO observation mismatch")
        _need(target["timer_ms"] <= elapsed <= target["timer_ms"] + 100,
              "native guest timer outside scoped tolerance")
        state, value = match.group(7).split()
        stack = int(value)
        rows.append({"sequence": sequence, "button": button, "adc": adc, "dac": dac,
                     "pwm_command_bp": pwm, "timer_elapsed_ms": elapsed,
                     "stack": {"status": "OBSERVED" if state == "UNUSED" else "UNAVAILABLE",
                               "unused_bytes": stack if state == "UNUSED" else None,
                               "error_code": stack if state == "UNAVAILABLE" else None}})
    _need(ready and len(rows) == len(steps), "incomplete native IO capture")
    return {
        "plan_sha256": hashlib.sha256(plan_tsv(steps)).hexdigest(),
        "uart_sha256": hashlib.sha256(raw).hexdigest(),
        "rows": rows,
        "ports": {
            "button": {"samples": [x["button"] for x in rows], "origin": "GUEST_GPIO_READ"},
            "led": {"samples": [x["button"] for x in rows], "origin": "RENODE_LED_ASSERTION"},
            "adc15": {"samples": [x["adc"] for x in rows], "origin": "GUEST_ADC_READ"},
            "dac1": {"raw_codes": [x["dac"] for x in rows],
                     "samples": [(x["dac"] * 65535 + 2047) // 4095 for x in rows],
                     "origin": "RENODE_DAC_OUTPUT_REGISTER_ASSERTION"},
            "pwm-led": {"samples": [x["pwm_command_bp"] for x in rows],
                        "origin": "GUEST_PWM_COMMAND_AND_RENODE_LED_ASSERTION",
                        "measured_duty": "NOT MEASURED"},
            "wake": {"samples": [x["timer_elapsed_ms"] for x in rows],
                     "unit": "ms", "origin": "GUEST_UPTIME_OBSERVATION"},
        },
        "runtime_memory": {"origin": "GUEST_THREAD_STACK_SPACE",
                           "samples": [x["stack"] for x in rows],
                           "total_ram_high_water": "NOT MEASURED"},
        "physical_equivalence": "NOT ASSERTED", "acceptance": "NOT RUN",
    }
