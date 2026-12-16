# SPDX-License-Identifier: Apache-2.0
"""Retain raw ABI observations from the existing isolated CAN fixture.

This deliberately does not open general-purpose network interfaces.
"""
from .communication_socketcan import exchange, decode, FIXTURE_ID
from .reference_topology import fingerprint


def acquire_fixture():
    rows = []
    result = exchange(observer=rows.append)
    if len(rows) != 2 or len(result["observations"]) != 2:
        raise ValueError("Incomplete native virtual CAN fixture")
    for index, row in enumerate(rows):
        fd, payload = decode(bytes.fromhex(row["abi_hex"]))
        if (row["sequence"] != index or row["identifier"] != FIXTURE_ID
                or row["protocol"] != ("canfd" if fd else "can")
                or row["payload_hex"] != payload.hex()
                or result["observations"][index] != {"fd":fd,"payload_hex":payload.hex()}):
            raise ValueError("Raw fixture observation mismatch")
    record = {"schema":"zarc.studio-native-can-fixture/1","observations":rows,
              "transport":"DEDICATED_LINUX_VCAN","physical_wire":"NOT RUN",
              "ethernet":"NOT RUN","acceptance":"NOT RUN"}
    return {"record":record,"record_sha256":fingerprint(record)}
