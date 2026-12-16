# SPDX-License-Identifier: Apache-2.0
"""Policy-bound virtual vehicle mode and network availability coordination."""
from copy import deepcopy
from engineering.local_exchange.serialization import sha256_object
from .composition import (MAX_BUDGET, is_bounded_integer, is_valid_identifier,
                          has_unique_identifiers, validate_exact_fields, sort_dependencies)

MODES = {"NORMAL", "SLEEP", "WAKE", "SERVICE", "DEGRADED"}
KINDS = {"HOST", "CONTROLLER", "SERVICE", "NETWORK"}
STATES = {"AVAILABLE", "SLEEPING", "STOPPED", "DEGRADED", "UNAVAILABLE"}
MAX_ENDPOINTS = 64
MAX_WAKE_EVENTS = 64


class VehicleModeCoordinator:
    """Single serialized owner; logical observations, never physical commands.

    Policy digest is provided externally. Authorization and trusted observation
    flags represent decisions of the calling integration, not authentication.
    A confirmed mode records matching fresh observations only.
    """

    def __init__(self, policy, *, expected_policy_sha256):
        validate_exact_fields(policy, ("schema", "initial_mode", "endpoints", "modes",
                                      "transitions", "transition_ticks", "wake_capacity"))
        if sha256_object(policy) != expected_policy_sha256 or policy["schema"] != "zarc.vehicle-mode-policy/1":
            raise ValueError("policy identity mismatch")
        if (not is_bounded_integer(policy["transition_ticks"]) or not policy["transition_ticks"]
                or not is_bounded_integer(policy["wake_capacity"], MAX_WAKE_EVENTS) or not policy["wake_capacity"]):
            raise ValueError("invalid bounded policy")
        endpoints = policy["endpoints"]
        if not isinstance(endpoints, dict) or not 1 <= len(endpoints) <= MAX_ENDPOINTS:
            raise ValueError("invalid endpoint inventory")
        for key, endpoint in endpoints.items():
            validate_exact_fields(endpoint, ("kind", "dependencies", "fresh_ticks", "wake_reasons"))
            if (not is_valid_identifier(key) or endpoint["kind"] not in KINDS
                    or not has_unique_identifiers(endpoint["dependencies"])
                    or not has_unique_identifiers(endpoint["wake_reasons"])
                    or len(endpoint["wake_reasons"]) > MAX_WAKE_EVENTS
                    or not is_bounded_integer(endpoint["fresh_ticks"]) or not endpoint["fresh_ticks"]
                    or (endpoint["kind"] != "NETWORK" and endpoint["wake_reasons"])):
                raise ValueError("invalid endpoint policy")
        self._order = sort_dependencies({k: v["dependencies"] for k, v in endpoints.items()})
        validate_exact_fields(policy["modes"], MODES)
        for expected in policy["modes"].values():
            validate_exact_fields(expected, endpoints)
            for key, state in expected.items():
                if state not in STATES:
                    raise ValueError("invalid mode state")
                if state == "AVAILABLE" and any(expected[d] != "AVAILABLE" for d in endpoints[key]["dependencies"]):
                    raise ValueError("available endpoint has unavailable dependency")
        validate_exact_fields(policy["transitions"], MODES)
        for mode, targets in policy["transitions"].items():
            if not has_unique_identifiers(targets) or not set(targets) <= MODES - {mode}:
                raise ValueError("invalid mode transition")
        if policy["initial_mode"] not in MODES:
            raise ValueError("invalid initial mode")
        self._policy = deepcopy(policy)
        self._digest = expected_policy_sha256
        self._mode = policy["initial_mode"]
        self._tick = 0
        self._ticket = 0
        self._pending = None
        self._last_transition = None
        self._observations = {key: None for key in endpoints}
        # A dependency incarnation changes on restart or availability boundary.
        # Track the transitive closure so a leaf cannot regain availability from
        # a stale report merely because an intermediate service reports again.
        self._incarnation = dict.fromkeys(endpoints, 0)
        self._ancestors = {}
        for key in self._order:
            parents = endpoints[key]["dependencies"]
            self._ancestors[key] = sorted(set(parents).union(
                *(self._ancestors[d] for d in parents)))
        self._wake_last = {key: 0 for key, ep in endpoints.items() if ep["kind"] == "NETWORK"}
        self._wake_loss = set()
        self._wakes = []
        self._wake_drops = 0

    def _endpoint(self, key):
        if not isinstance(key, str) or key not in self._observations:
            raise ValueError("unknown endpoint")
        return self._policy["endpoints"][key]

    def _matches(self, mode, *, after=None):
        expected = self._policy["modes"][mode]
        ready = {}
        for key in self._order:
            obs = self._observations[key]
            ep = self._policy["endpoints"][key]
            ready[key] = (obs is not None and obs["state"] == expected[key]
                          and self._tick - obs["tick"] <= ep["fresh_ticks"]
                          and (after is None or obs["serial"] > after[key])
                          and (expected[key] != "AVAILABLE" or
                               (all(ready[d] for d in ep["dependencies"]) and
                                all(obs["dependency_incarnations"][d] == self._incarnation[d]
                                    for d in self._ancestors[key]))))
        return ready

    def advance(self, tick, *, trusted):
        if trusted is not True or not is_bounded_integer(tick) or tick < self._tick:
            raise ValueError("untrusted or regressed logical clock")
        self._tick = tick
        if self._pending is not None and tick >= self._pending["deadline"]:
            self._last_transition = {"ticket": self._pending["ticket"], "target": self._pending["target"],
                                     "result": "TIMEOUT"}
            self._pending = None

    def observe(self, endpoint, *, epoch, sequence, state, trusted):
        ep = self._endpoint(endpoint)
        if (trusted is not True or not is_bounded_integer(epoch) or not epoch
                or not is_bounded_integer(sequence) or not sequence or state not in STATES):
            raise ValueError("invalid observation")
        prev = self._observations[endpoint]
        if prev is None or epoch > prev["epoch"]:
            if sequence != 1:
                raise ValueError("new epoch requires initial observation")
            restart = prev is not None
        else:
            if epoch != prev["epoch"] or sequence != prev["sequence"] + 1:
                raise ValueError("stale or discontinuous observation")
            restart = False
        serial = 1 if prev is None else prev["serial"] + 1
        if serial > MAX_BUDGET:
            raise ValueError("observation inventory exhausted")
        if (prev is None or restart or
                (prev["state"] == "AVAILABLE") != (state == "AVAILABLE")):
            self._incarnation[endpoint] = serial
        self._observations[endpoint] = {"epoch": epoch, "sequence": sequence, "state": state,
                                        "tick": self._tick, "serial": serial,
                                        "dependency_incarnations": {
                                            d: self._incarnation[d] for d in self._ancestors[endpoint]}}
        if restart:
            if ep["kind"] == "NETWORK":
                self._wake_last[endpoint] = 0
                self._wake_loss.add(endpoint)
            if self._pending is not None:
                self._last_transition = {"ticket": self._pending["ticket"], "target": self._pending["target"],
                                         "result": "ENDPOINT_RESTART"}
                self._pending = None

    def request(self, target, *, authorized):
        if (authorized is not True or not isinstance(target, str)
                or target not in self._policy["transitions"][self._mode] or self._pending is not None):
            raise ValueError("mode transition refused")
        if target != "DEGRADED" and not all(self._matches(self._mode).values()):
            raise ValueError("current mode not established")
        window = self._policy["transition_ticks"]
        if self._ticket == MAX_BUDGET or self._tick > MAX_BUDGET - window:
            raise ValueError("transition inventory exhausted")
        self._ticket += 1
        self._pending = {"ticket": self._ticket, "target": target, "deadline": self._tick + window,
                         "baseline": {key: 0 if obs is None else obs["serial"]
                                      for key, obs in self._observations.items()}}
        return self._ticket

    def confirm(self, ticket, *, authorized):
        p = self._pending
        if authorized is not True or p is None or type(ticket) is not int or p["ticket"] != ticket:
            raise ValueError("inactive or unauthorized transition")
        if not all(self._matches(p["target"], after=p["baseline"]).values()):
            raise ValueError("target lacks fresh matching observations")
        self._mode = p["target"]
        self._last_transition = {"ticket": ticket, "target": self._mode, "result": "OBSERVATIONS_MATCH"}
        self._pending = None

    def wake(self, endpoint, *, epoch, sequence, reason, trusted):
        ep = self._endpoint(endpoint)
        obs = self._observations[endpoint]
        if (trusted is not True or ep["kind"] != "NETWORK" or reason not in ep["wake_reasons"]
                or obs is None or type(epoch) is not int or epoch != obs["epoch"]
                or self._tick - obs["tick"] > ep["fresh_ticks"]
                or not is_bounded_integer(sequence) or not sequence):
            raise ValueError("invalid or unallocated wake observation")
        previous = self._wake_last[endpoint]
        if sequence <= previous:
            return "STALE_OR_REPEAT"
        self._wake_last[endpoint] = sequence
        if sequence != previous + 1:
            self._wake_loss.add(endpoint)
        if len(self._wakes) == self._policy["wake_capacity"]:
            self._wake_drops = min(MAX_BUDGET, self._wake_drops + 1)
            self._wake_loss.add(endpoint)
            return "FULL"
        self._wakes.append({"endpoint": endpoint, "epoch": epoch, "sequence": sequence,
                            "reason": reason, "tick": self._tick})
        return "RECORDED"

    def drain_wakes(self, *, authorized):
        if authorized is not True:
            raise ValueError("wake retrieval not authorized")
        result = deepcopy(self._wakes)
        self._wakes.clear()
        return result

    def reconcile_wakes(self, endpoint, *, epoch, sequence_floor, trusted):
        self._endpoint(endpoint)
        obs = self._observations[endpoint]
        if (trusted is not True or endpoint not in self._wake_loss or obs is None
                or type(epoch) is not int or epoch != obs["epoch"]
                or self._tick - obs["tick"] > self._policy["endpoints"][endpoint]["fresh_ticks"]
                or not is_bounded_integer(sequence_floor) or sequence_floor < self._wake_last[endpoint]
                or any(event["endpoint"] == endpoint for event in self._wakes)):
            raise ValueError("wake reconciliation refused")
        self._wake_last[endpoint] = sequence_floor
        self._wake_loss.remove(endpoint)

    def snapshot(self):
        matches = self._matches(self._mode)
        return {"policy_sha256": self._digest, "tick": self._tick,
                "mode": self._mode, "mode_observations_match": all(matches.values()),
                "endpoint_matches": matches, "endpoints": deepcopy(self._observations),
                "pending": deepcopy(self._pending), "last_transition": deepcopy(self._last_transition),
                "wake_pending": len(self._wakes), "wake_drops": self._wake_drops,
                "wake_loss_unresolved": sorted(self._wake_loss),
                "physical_authority": False, "acceptance": "NOT RUN"}
