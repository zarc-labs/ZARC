# SPDX-License-Identifier: MIT
"""Fixed synthetic graph over dedicated virtual CAN FD and private loopback IP."""
from contextlib import ExitStack
from hashlib import sha256
import socket
from struct import Struct
from time import monotonic_ns

from . import communication_socketcan as can
from .reference_socket_campaign import LocalRoutes
from .reference_host_campaign import run_host_campaign
from .reference_topology import fingerprint

PAYLOAD = Struct("!HHi")


class VirtualGraphRoutes(LocalRoutes):
    def __init__(self):
        super().__init__()
        from .reference_vehicle_demo import build_demo
        topology, _, _, _, _ = build_demo()
        self.protocols = {n["id"]: n["protocol"] for n in topology["networks"]}
        if set(self.protocols.values()) != {"canfd", "ethernet"}:
            raise ValueError("unsupported fixed graph protocol")
        self.ids = {link: i for i, link in enumerate(self.links)}
        self.stack = ExitStack()

    def __enter__(self):
        self.index = can.virtual_interface()
        try:
            self.tx = self.stack.enter_context(socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW))
            self.rx = self.stack.enter_context(socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW))
            for peer in (self.tx, self.rx):
                peer.settimeout(2)
                peer.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
                peer.bind((can.INTERFACE,))
            self.rx.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FILTER,
                               Struct("=II").pack(can.FIXTURE_ID, can.CAN_SFF_DATA_MASK))
            self.ip_tx = self.stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
            self.ip_rx = self.stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
            for peer in (self.ip_tx, self.ip_rx):
                peer.settimeout(2)
                peer.bind(("127.0.0.1", 0))
            self.ip_tx.connect(self.ip_rx.getsockname())
            self.ip_rx.connect(self.ip_tx.getsockname())
            return self
        except BaseException:
            self.stack.close()
            raise

    def __exit__(self, *exc):
        self.stack.close()

    def __call__(self, link, sequence, value):
        key = (sequence, link)
        if (link not in self.links or type(sequence) is not int or not 0 <= sequence < self.steps
                or key in self.seen or type(value) is not int or abs(value) > 1000000):
            raise ValueError("invalid graph transfer")
        route = self.links[link]
        for hop, network in enumerate(route["networks"]):
            payload = PAYLOAD.pack(sequence, self.ids[link], value)
            protocol = self.protocols[network]
            start = monotonic_ns()
            if protocol == "canfd":
                if can.virtual_interface() != self.index:
                    raise RuntimeError("virtual CAN interface changed")
                raw = can.encode(payload, fd=True)
                if self.tx.send(raw) != len(raw):
                    raise RuntimeError("incomplete virtual CAN send")
                observed = self.rx.recv(can.FD.size + 1)
                fd, received = can.decode(observed)
                if not fd or can.virtual_interface() != self.index:
                    raise RuntimeError("virtual CAN FD admission lost")
                transport = "LINUX_VCAN_FD"
            else:
                if self.ip_tx.send(payload) != len(payload):
                    raise RuntimeError("incomplete loopback send")
                received = self.ip_rx.recv(PAYLOAD.size + 1)
                transport = "IPV4_LOOPBACK_UDP_NOT_ETHERNET_WIRE"
            end = monotonic_ns()
            if received != payload:
                raise ValueError("graph hop payload mismatch")
            value = PAYLOAD.unpack(received)[2]
            self.records.append({"sequence": sequence, "connection": list(link), "route": route["id"],
                                 "network": network, "hop": hop, "value": value,
                                 "payload_hex": received.hex(), "transport": transport,
                                 "host_elapsed_ns": end - start})
        self.seen.add(key)
        return value


def verify_virtual_graph(report, frames):
    routes = VirtualGraphRoutes()
    if len(frames) != routes.steps or type(report) is not dict:
        raise ValueError("invalid virtual graph inventory")
    records = report.get("records")
    if type(records) is not list:
        raise ValueError("missing graph records")
    expected = []
    for i, frame in enumerate(frames):
        if frame["sequence"] != i:
            raise ValueError("frame sequence mismatch")
        for link, route in routes.links.items():
            value = frame["inputs"][link[2]][link[3]]
            for hop, network in enumerate(route["networks"]):
                expected.append({"sequence": i, "connection": list(link), "route": route["id"],
                                 "network": network, "hop": hop, "value": value,
                                 "payload_hex": PAYLOAD.pack(i, routes.ids[link], value).hex(),
                                 "transport": "LINUX_VCAN_FD" if routes.protocols[network] == "canfd"
                                 else "IPV4_LOOPBACK_UDP_NOT_ETHERNET_WIRE"})
    if len(records) != len(expected):
        raise ValueError("incomplete virtual graph transcript")
    for row, want in zip(records, expected):
        if (type(row) is not dict or set(row) != set(want) | {"host_elapsed_ns"}
                or type(row["host_elapsed_ns"]) is not int or row["host_elapsed_ns"] < 0
                or {k: row[k] for k in want} != want):
            raise ValueError("virtual graph transcript mismatch")
    if report != {"connection_deliveries": routes.steps * len(routes.links),
                  "hop_deliveries": len(records), "records_sha256": fingerprint(records), "records": records}:
        raise ValueError("virtual graph report digest mismatch")
    return {k: report[k] for k in ("connection_deliveries", "hop_deliveries", "records_sha256")}


def run_virtual_graph(*, observer=None):
    with VirtualGraphRoutes() as routes:
        host = run_host_campaign(transport=routes, observer=observer)
        report = routes.report()
    frames = host["record"]["host_graph"]["record"]["graph_run"]["record"]["frames"]
    verify_virtual_graph(report, frames)
    record = {"schema": "zarc.virtual-graph/1", "host_run": host, "delivery": report,
              "transport": "DEDICATED_VCAN_FD_AND_LOOPBACK_IP",
              "wire_execution": "NOT RUN", "target_execution": "NOT RUN",
              "acceptance": "NOT RUN", "conformance": "C0"}
    return {"record": record, "record_sha256": fingerprint(record)}
