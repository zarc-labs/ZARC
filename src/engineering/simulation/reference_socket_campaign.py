"""Actual local datagram delivery for each allocated reference graph hop."""
# SPDX-License-Identifier: Apache-2.0
from hashlib import sha256
import json
import socket
from .reference_host_campaign import run_host_campaign
from .reference_topology import fingerprint
from .reference_vehicle_demo import build_demo


class LocalRoutes:
    """Private socketpairs; no external endpoint, CAN/Ethernet or timing claim."""
    def __init__(self):
        topology, _, campaign, _, _ = build_demo()
        routes = {r["id"]: r for r in topology["routes"]}
        self.links = {tuple(b["connection"]): routes[b["route"]] for b in campaign["route_bindings"]}
        self.steps = campaign["graph"]["steps"]
        self.pairs = {}
        self.records = []
        self.seen = set()

    def __enter__(self):
        try:
            for network in sorted({n for r in self.links.values() for n in r["networks"]}):
                tx, rx = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
                self.pairs[network] = (tx, rx)
                tx.settimeout(1)
                rx.settimeout(1)
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *exc):
        for pair in self.pairs.values():
            for sock in pair:
                sock.close()
        self.pairs.clear()

    def __call__(self, link, sequence, value):
        key = (sequence, link)
        if (link not in self.links or type(sequence) is not int or not 0 <= sequence < self.steps
                or key in self.seen or type(value) is not int or abs(value) > 1000000):
            raise ValueError("unallocated, duplicate or invalid graph transfer")
        route = self.links[link]
        for hop, network in enumerate(route["networks"]):
            tx, rx = self.pairs[network]
            record = {"sequence": sequence, "connection": list(link), "route": route["id"],
                      "network": network, "hop": hop, "value": value}
            raw = json.dumps(record, sort_keys=True, separators=(",", ":")).encode()
            if tx.send(raw) != len(raw):
                raise ValueError("incomplete datagram send")
            received = rx.recv(4096)
            if received != raw:
                raise ValueError("datagram delivery mismatch")
            value = json.loads(received)["value"]
            self.records.append({**record, "datagram_sha256": sha256(received).hexdigest()})
        self.seen.add(key)
        return value

    def report(self):
        expected = {(i, link) for i in range(self.steps) for link in self.links}
        if self.seen != expected:
            raise ValueError("incomplete graph transfer inventory")
        return {"connection_deliveries": len(self.seen), "hop_deliveries": len(self.records),
                "records_sha256": fingerprint(self.records), "records": self.records.copy()}


def verify_delivery(delivery, frames):
    """Compare every retained hop with the actual connected-input observations."""
    routes = LocalRoutes()
    if len(frames) != routes.steps:
        raise ValueError("incomplete frame inventory")
    expected = []
    for i, frame in enumerate(frames):
        if frame["sequence"] != i:
            raise ValueError("frame sequence mismatch")
        for link, route in routes.links.items():
            value = frame["inputs"][link[2]][link[3]]
            for hop, network in enumerate(route["networks"]):
                record = {"sequence": i, "connection": list(link), "route": route["id"],
                          "network": network, "hop": hop, "value": value}
                raw = json.dumps(record, sort_keys=True, separators=(",", ":")).encode()
                expected.append({**record, "datagram_sha256": sha256(raw).hexdigest()})
    if delivery != {"connection_deliveries": routes.steps * len(routes.links),
                    "hop_deliveries": len(expected), "records_sha256": fingerprint(expected),
                    "records": expected}:
        raise ValueError("delivery transcript does not match observed inputs")
    return {k: delivery[k] for k in ("connection_deliveries", "hop_deliveries", "records_sha256")}


def run_socket_campaign(*, observer=None):
    with LocalRoutes() as transport:
        host = run_host_campaign(transport=transport, observer=observer)
        delivery = transport.report()
    verify_delivery(delivery, host["record"]["host_graph"]["record"]["graph_run"]["record"]["frames"])
    record = {"schema": "zarc.reference-socket-campaign/1", "host_run": host,
              "delivery": delivery, "transport": "AF_UNIX_LOCAL_DATAGRAM_SOCKETPAIR",
              "scope": "LOGICAL_ROUTE_HOP_DELIVERY", "target_execution": "NOT RUN",
              "wire_execution": "NOT RUN", "acceptance": "NOT RUN", "conformance": "C0"}
    return {"record": record, "record_sha256": fingerprint(record)}


if __name__ == "__main__":
    print(json.dumps(run_socket_campaign(), indent=2, sort_keys=True))
