# SPDX-License-Identifier: MIT
"""Transactional editor for caller-selected virtual topology and firmware profiles."""
from copy import deepcopy
from .reference_topology import fingerprint, validate_reference_topology


class TopologyEditor:
    def __init__(self, topology, catalog, *, expected_topology_sha256, expected_catalog_sha256):
        validate_reference_topology(topology, catalog,
            expected_topology_sha256=expected_topology_sha256,
            expected_catalog_sha256=expected_catalog_sha256)
        self._catalog = deepcopy(catalog)
        self._catalog_pin = expected_catalog_sha256
        self._topology = deepcopy(topology)

    def snapshot(self):
        return deepcopy(self._topology)

    def replace(self, *, ecus, networks, routes):
        """Apply a complete atomic edit, including dependent links and routes."""
        candidate = dict(self.snapshot(), ecus=deepcopy(ecus),
                         networks=deepcopy(networks), routes=deepcopy(routes))
        check = validate_reference_topology(candidate, self._catalog,
            expected_topology_sha256=fingerprint(candidate),
            expected_catalog_sha256=self._catalog_pin)
        self._topology = candidate
        return check

    def allocate(self, ecu_id, profile_id, capabilities):
        """Allocate only firmware identities from the admitted profile catalog."""
        draft = self.snapshot()
        for ecu in draft["ecus"]:
            if ecu["id"] == ecu_id:
                ecu.update(profile=profile_id, capabilities=deepcopy(capabilities))
                return self.replace(ecus=draft["ecus"], networks=draft["networks"],
                                    routes=draft["routes"])
        raise ValueError("Unknown ECU")

    def graph(self):
        """Return graphical node and edge inventory, with firmware digest labels."""
        profiles = {p["id"]: p for p in self._catalog["profiles"]}
        draft = self.snapshot()
        nodes = [{"key": "ecu:" + e["id"], "label": e["id"], "kind": "ecu",
                  "firmware_sha256": profiles[e["profile"]]["firmware_sha256"],
                  "provider": profiles[e["profile"]]["provider"]} for e in draft["ecus"]]
        nodes += [{"key": "bus:" + n["id"], "label": n["id"], "kind": n["protocol"]}
                  for n in draft["networks"]]
        edges = [{"source": "ecu:" + member, "destination": "bus:" + n["id"]}
                 for n in draft["networks"] for member in n["members"]]
        return {"nodes": nodes, "edges": edges, "execution": "NOT RUN"}
