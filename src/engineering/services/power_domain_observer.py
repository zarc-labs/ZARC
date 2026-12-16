# SPDX-License-Identifier: Apache-2.0
"""Observe allocated low-voltage power-domain sequencing, without actuation."""
from copy import deepcopy
from engineering.local_exchange.serialization import sha256_object
from .composition import (MAX_BUDGET, is_bounded_integer, is_valid_identifier,
                          has_unique_identifiers, validate_exact_fields, sort_dependencies)

MAX_DOMAINS = 32
MODES = {"OFF", "ON", "FAULT", "UNKNOWN"}


class PowerDomainObserver:
    """Single serialized owner of a synthetic sequencing review.

    The caller supplies already authorized intent and trusted observations.
    A proposal is not an actuator command. Independent hardware protection
    is outside this interface and must not depend on its execution.
    """

    def __init__(self, policy, *, expected_policy_sha256):
        validate_exact_fields(policy, ("schema", "domains", "aggregate_current_ma"))
        if policy["schema"] != "zarc.power-domain-observation-policy/1" or sha256_object(policy) != expected_policy_sha256:
            raise ValueError("policy identity mismatch")
        domains = policy["domains"]
        if (not isinstance(domains, dict) or not 1 <= len(domains) <= MAX_DOMAINS
                or not is_bounded_integer(policy["aggregate_current_ma"])
                or not policy["aggregate_current_ma"]):
            raise ValueError("invalid bounded allocation")
        for identity, row in domains.items():
            validate_exact_fields(row, ("dependencies", "steady_current_ma", "inrush_current_ma",
                                        "voltage_min_mv", "voltage_max_mv", "temperature_max_mc",
                                        "fresh_ticks", "transition_ticks", "fallback"))
            numeric = ("steady_current_ma", "inrush_current_ma", "voltage_min_mv", "voltage_max_mv",
                       "temperature_max_mc", "fresh_ticks", "transition_ticks")
            if (not is_valid_identifier(identity) or not has_unique_identifiers(row["dependencies"])
                    or not all(is_bounded_integer(row[key]) for key in numeric)
                    or not 0 < row["steady_current_ma"] <= row["inrush_current_ma"] <= policy["aggregate_current_ma"]
                    or not 0 < row["voltage_min_mv"] <= row["voltage_max_mv"]
                    or not row["fresh_ticks"] or not row["transition_ticks"]
                    or row["fallback"] not in ("HOLD_FOR_REVIEW", "REQUEST_OFF_REVIEW")):
                raise ValueError("invalid domain allocation")
        self._order = sort_dependencies({key: row["dependencies"] for key, row in domains.items()})
        self._policy = deepcopy(policy)
        self._digest = expected_policy_sha256
        self._tick = 0
        self._ticket = 0
        self._observations = dict.fromkeys(domains)
        self._pending = None
        self._last = None
        self._holds = {}

    def _domain(self, identity):
        if not isinstance(identity, str) or identity not in self._observations:
            raise ValueError("unknown power domain")
        return self._policy["domains"][identity]

    def _quality(self, identity):
        policy = self._domain(identity)
        value = self._observations[identity]
        if value is None or self._tick - value["tick"] > policy["fresh_ticks"]:
            return "UNKNOWN"
        return value["quality"]

    def _raw_state(self, identity):
        return self._observations[identity]["state"] if self._quality(identity) == "VALID" else "UNKNOWN"

    def _available(self):
        result = {}
        for identity in self._order:
            deps = self._domain(identity)["dependencies"]
            result[identity] = (self._raw_state(identity) == "ON" and identity not in self._holds
                                and self._observations[identity]["current_ma"] <= self._domain(identity)["steady_current_ma"]
                                and (self._pending is None or self._pending["domain"] != identity)
                                and all(result[dep] for dep in deps))
        return result

    def _hold(self, identity, reason):
        affected = {identity}
        for other in self._order:
            if affected.intersection(self._domain(other)["dependencies"]):
                affected.add(other)
        for other in affected:
            self._holds.setdefault(other, {"reason": reason if other == identity else "DEPENDENCY_HELD",
                                           "fallback": self._domain(other)["fallback"]})
        if self._pending is not None and self._pending["domain"] in affected:
            self._last = {**self._pending, "result": reason}
            self._pending = None

    def advance(self, tick, *, trusted):
        if trusted is not True or not is_bounded_integer(tick) or tick < self._tick:
            raise ValueError("untrusted or regressed clock")
        self._tick = tick
        if self._pending is not None and tick >= self._pending["deadline"]:
            self._hold(self._pending["domain"], "TRANSITION_TIMEOUT")
        for identity in self._order:
            obs = self._observations[identity]
            if obs is not None and self._quality(identity) == "UNKNOWN":
                self._hold(identity, "FEEDBACK_EXPIRED")

    def observe(self, identity, *, epoch, sequence, state, voltage_mv, current_ma,
                temperature_mc, trusted):
        row = self._domain(identity)
        if (trusted is not True or state not in MODES
                or not is_bounded_integer(epoch) or not epoch
                or not is_bounded_integer(sequence) or not sequence):
            raise ValueError("invalid feedback identity")
        prior = self._observations[identity]
        restart = prior is not None and epoch > prior["epoch"]
        if prior is None or restart:
            if sequence != 1:
                raise ValueError("new feedback epoch requires initial sample")
        elif epoch != prior["epoch"] or sequence != prior["sequence"] + 1:
            raise ValueError("stale or discontinuous feedback")
        values = (voltage_mv, current_ma, temperature_mc)
        if state in ("FAULT", "UNKNOWN"):
            if any(value is not None for value in values):
                raise ValueError("unavailable feedback must not contain usable measurements")
            quality = "FAULT" if state == "FAULT" else "UNKNOWN"
        else:
            if (not all(type(v) is int for v in values)
                    or not 0 <= voltage_mv <= MAX_BUDGET or not 0 <= current_ma <= MAX_BUDGET
                    or not -MAX_BUDGET <= temperature_mc <= MAX_BUDGET):
                raise ValueError("invalid measurement units or range")
            starting = (self._pending is not None and self._pending["domain"] == identity
                        and self._pending["target"] == "ON")
            ceiling = row["inrush_current_ma"] if starting else row["steady_current_ma"]
            valid = (temperature_mc <= row["temperature_max_mc"] and
                     ((state == "OFF" and voltage_mv == 0 and current_ma == 0) or
                      (state == "ON" and row["voltage_min_mv"] <= voltage_mv <= row["voltage_max_mv"]
                       and current_ma <= ceiling)))
            quality = "VALID" if valid else "OUT_OF_ALLOCATION"
        self._observations[identity] = {"epoch": epoch, "sequence": sequence, "tick": self._tick,
                                        "state": state, "voltage_mv": voltage_mv,
                                        "current_ma": current_ma, "temperature_mc": temperature_mc,
                                        "quality": quality}
        if restart:
            self._hold(identity, "FEEDBACK_RESTART")
        elif quality != "VALID":
            self._hold(identity, "FEEDBACK_" + quality)
        elif (prior is not None and prior["state"] != state and
              (self._pending is None or self._pending["domain"] != identity
               or self._pending["target"] != state)):
            self._hold(identity, "UNEXPECTED_STATE_CHANGE")
        # Counterpart samples are sequential logical observations. An observed
        # aggregate above the allocation is a hold, not a simultaneous calibrated
        # electrical measurement. Never clear a hold from a later low sample.
        observed_on = [other for other in self._order if self._raw_state(other) == "ON"]
        if sum(self._observations[other]["current_ma"] for other in observed_on) > self._policy["aggregate_current_ma"]:
            for other in observed_on:
                self._hold(other, "AGGREGATE_CURRENT_EXCEEDED")
        # A dependency may turn off outside an admitted transition. Do not
        # report already-on dependents as available or clear a prior hold.
        for other in self._order:
            if self._raw_state(other) == "ON" and any(self._raw_state(dep) != "ON"
                                                        for dep in self._domain(other)["dependencies"]):
                self._hold(other, "DEPENDENCY_UNAVAILABLE")

    def request(self, identity, target, *, authorized):
        row = self._domain(identity)
        if (authorized is not True or target not in ("ON", "OFF") or self._pending is not None
                or identity in self._holds or self._raw_state(identity) not in ("ON", "OFF")
                or self._raw_state(identity) == target):
            raise ValueError("transition not admitted")
        if target == "ON":
            available = self._available()
            if not all(available[dep] for dep in row["dependencies"]):
                raise ValueError("startup dependencies not available")
            if any(self._raw_state(other) not in ("ON", "OFF") for other in self._order):
                raise ValueError("aggregate allocation cannot be established")
            reserved = row["inrush_current_ma"] + sum(self._domain(other)["steady_current_ma"]
                        for other in self._order if other != identity and self._raw_state(other) == "ON")
            if reserved > self._policy["aggregate_current_ma"]:
                raise ValueError("aggregate current allocation exceeded")
        else:
            if any(identity in self._domain(other)["dependencies"] and self._raw_state(other) != "OFF"
                   for other in self._order):
                raise ValueError("dependent shutdown not established")
            reserved = None
        if self._ticket >= MAX_BUDGET or self._tick > MAX_BUDGET - row["transition_ticks"]:
            raise ValueError("transition inventory exhausted")
        self._ticket += 1
        obs = self._observations[identity]
        self._pending = {"ticket": self._ticket, "domain": identity, "target": target,
                         "epoch": obs["epoch"], "sequence": obs["sequence"],
                         "deadline": self._tick + row["transition_ticks"],
                         "reserved_current_ma": reserved}
        return deepcopy(self._pending)

    def confirm(self, ticket, *, authorized):
        pending = self._pending
        if (authorized is not True or type(ticket) is not int or pending is None
                or ticket != pending["ticket"]):
            raise ValueError("inactive transition")
        identity = pending["domain"]
        obs = self._observations[identity]
        row = self._domain(identity)
        if (self._raw_state(identity) != pending["target"] or obs["epoch"] != pending["epoch"]
                or obs["sequence"] <= pending["sequence"] or identity in self._holds
                or (pending["target"] == "ON" and (obs["current_ma"] > row["steady_current_ma"]
                    or not all(self._available()[dep] for dep in row["dependencies"])))):
            raise ValueError("fresh steady-state feedback required")
        self._last = {**pending, "result": "OBSERVATIONS_MATCH"}
        self._pending = None

    def reconcile(self, identity, *, authorized):
        self._domain(identity)
        if (authorized is not True or identity not in self._holds or self._pending is not None
                or self._raw_state(identity) != "OFF"
                or any(identity in self._domain(other)["dependencies"] and self._raw_state(other) != "OFF"
                       for other in self._order)):
            raise ValueError("recovery requires observed off state")
        self._holds.pop(identity)

    def snapshot(self):
        return {"policy_sha256": self._digest, "tick": self._tick,
                "observations": deepcopy(self._observations), "available": self._available(),
                "holds": deepcopy(self._holds), "pending": deepcopy(self._pending),
                "last_transition": deepcopy(self._last), "physical_authority": False,
                "independent_protection": "EXTERNAL", "acceptance": "NOT RUN"}
