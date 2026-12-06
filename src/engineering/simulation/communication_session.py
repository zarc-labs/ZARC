# SPDX-License-Identifier: MIT
"""Bounded in-process communication fixture; no wire or native timing claims."""
from copy import deepcopy
from dataclasses import dataclass


# Abstract application payload bounds, not wire encodings or complete profiles.
LIMITS = {"can": 8, "canfd": 64, "lin": 8, "ethernet": 1500}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def name(value):
    return type(value) is str and 0 < len(value) <= 64 and value == value.strip()


def integer(value, low, high):
    return type(value) is int and low <= value <= high


@dataclass(frozen=True)
class Link:
    id: str
    protocol: str
    members: tuple[str, ...]
    capacity: int = 16
    ttl_ticks: int = 4


class CommunicationSession:
    """Explicit endpoint allocation, bounded FIFO, link-local reset and expiry."""

    def __init__(self, links):
        require(type(links) is tuple and 0 < len(links) <= 64, "invalid link inventory")
        self._links = {}
        for link in links:
            require(isinstance(link, Link) and name(link.id) and link.id not in self._links,
                    "invalid or duplicate link")
            require(type(link.protocol) is str and link.protocol in LIMITS, "unsupported profile")
            require(type(link.members) is tuple and 2 <= len(link.members) <= 64
                    and all(name(member) for member in link.members)
                    and len(set(link.members)) == len(link.members), "invalid endpoints")
            require(integer(link.capacity, 1, 256) and integer(link.ttl_ticks, 1, 65536),
                    "invalid queue or freshness budget")
            self._links[link.id] = link
        self._state = "CONFIGURED"
        self._tick = 0
        self._sequence = 0
        self._reset_links()

    def _reset_links(self):
        self._status = {key: {"up": True, "epoch": 0, "queue": [], "latest": {},
                             "delivered": 0, "expired": 0, "rejected_full": 0,
                             "invalidated": 0} for key in self._links}

    def _running(self):
        require(self._state == "RUNNING", "session not running")

    def _link(self, key):
        require(name(key) and key in self._links, "unknown link")
        return self._links[key], self._status[key]

    def start(self):
        require(self._state in ("CONFIGURED", "STOPPED"), "start not admitted")
        self._state = "RUNNING"

    def stop(self):
        self._running()
        for state in self._status.values():
            self._invalidate(state)
        self._state = "STOPPED"

    @staticmethod
    def _invalidate(state):
        state["invalidated"] += len(state["queue"])
        state["queue"].clear()
        state["latest"].clear()
        state["epoch"] += 1

    def set_link(self, key, up):
        self._running()
        _, state = self._link(key)
        require(type(up) is bool, "invalid availability")
        if up != state["up"]:
            self._invalidate(state)
            state["up"] = up

    def send(self, key, sender, receiver, payload):
        self._running()
        link, state = self._link(key)
        require(name(sender) and name(receiver) and sender != receiver
                and sender in link.members and receiver in link.members, "unallocated endpoint")
        require(type(payload) is bytes and 0 < len(payload) <= LIMITS[link.protocol],
                "payload outside abstract profile")
        require(state["up"], "link unavailable")
        if len(state["queue"]) >= link.capacity:
            state["rejected_full"] += 1
            raise ValueError("queue full; new message rejected")
        self._sequence += 1
        state["queue"].append({"sequence": self._sequence, "sender": sender, "receiver": receiver,
                               "payload": payload.hex(), "produced_tick": self._tick,
                               "epoch": state["epoch"]})
        return self._sequence

    def step(self, ticks=1):
        self._running()
        require(integer(ticks, 1, 65536), "invalid logical time advance")
        self._tick += ticks
        delivered = []
        for key in sorted(self._links):
            link, state = self._link(key)
            if not state["up"]:
                continue
            for event in state["queue"]:
                age = self._tick - event["produced_tick"]
                if age > link.ttl_ticks:
                    state["expired"] += 1
                    continue
                observation = dict(event, link=key, received_tick=self._tick, age_ticks=age,
                                   clock="SESSION_LOGICAL_TICK", validity="VALID_LOGICAL_ONLY")
                state["latest"][(event["sender"], event["receiver"])] = observation
                state["delivered"] += 1
                delivered.append(observation)
            state["queue"].clear()
            state["latest"] = {pair: event for pair, event in state["latest"].items()
                               if self._tick - event["produced_tick"] <= link.ttl_ticks}
        return deepcopy(sorted(delivered, key=lambda event: event["sequence"]))

    def observe(self):
        links = {}
        for key, link in self._links.items():
            state = self._status[key]
            links[key] = {"protocol": link.protocol, "members": list(link.members),
                          "capacity": link.capacity, "ttl_ticks": link.ttl_ticks,
                          "max_payload_bytes": LIMITS[link.protocol], "up": state["up"],
                          "epoch": state["epoch"], "pending": len(state["queue"]),
                          "delivered": state["delivered"], "expired": state["expired"],
                          "rejected_full": state["rejected_full"], "invalidated": state["invalidated"],
                          "latest": [dict(event, age_ticks=self._tick - event["produced_tick"])
                                     for event in state["latest"].values()]}
        return deepcopy({"state": self._state, "tick": self._tick, "links": links,
                         "mode": "FUNCTIONAL_MODEL", "clock": "SESSION_LOGICAL_TICK",
                         "native_execution": "NOT RUN", "independent_peer": "NOT RUN",
                         "acceptance": "NOT RUN"})
