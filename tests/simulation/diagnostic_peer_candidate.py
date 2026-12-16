# SPDX-License-Identifier: Apache-2.0
"""Fixed offline synthetic catalog exercise. No transport, address input or vehicle I/O."""
import hashlib
from importlib.metadata import version
import json
from pathlib import Path

from engineering.simulation import diagnostic_uds as uds

PEER = "1.25.1"
DESCRIPTION = {"schema": "zarc.synthetic-readonly-description/1",
               "catalog": "zarc-uds-readonly/1", "identifier": 4660,
               "encoding": "64 unsigned bytes", "length": 64,
               "expected_hex": bytes(range(64)).hex()}
CASES = (
    ("supported", bytes.fromhex("221234"), True, bytes.fromhex("621234") + bytes(range(64)), 0),
    ("unknown", bytes.fromhex("220001"), True, bytes.fromhex("7f2231"), 0x31),
    ("unsupported", bytes.fromhex("2e"), True, bytes.fromhex("7f2e11"), 0x11),
    ("authority_unavailable", bytes.fromhex("221234"), False, bytes.fromhex("7f2233"), 0x33),
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify_description(description):
    require(description == DESCRIPTION and uds.CATALOG_VERSION == DESCRIPTION["catalog"],
            "catalog/description mismatch")


def run():
    verify_description(DESCRIPTION)
    require(version("udsoncan") == PEER, "unadmitted independent decoder version")
    from udsoncan import Response
    from udsoncan.services import ReadDataByIdentifier
    catalog = uds.ReadOnlyUDS({4660: bytes(range(64))})
    rows = []
    for name, request, authorized, expected, code in CASES:
        actual = catalog.exchange(request, authorized=authorized)
        response = Response.from_payload(actual)
        require(response.valid and response.service is not None and
                response.service.request_id() == request[0] and response.code == code and
                response.positive == (code == 0) and actual == expected,
                "independent response disagreement: " + name)
        decoded = None
        if code == 0:
            response = ReadDataByIdentifier.interpret_response(
                response, 4660, {4660: ">64B"}, tolerate_zero_padding=False)
            values = response.service_data.values
            require(set(values) == {4660} and tuple(values[4660]) == tuple(range(64)),
                    "independent DID value disagreement")
            decoded = list(values[4660])
        rows.append({"case": name, "request_hex": request.hex(), "actual_hex": actual.hex(),
                     "expected_hex": expected.hex(), "response_code": code, "decoded": decoded,
                     "verdict": "PASS_SCOPED"})
    # Description is also a negative fixture: a silently changed length must fail.
    try:
        verify_description({**DESCRIPTION, "length": 63})
    except ValueError:
        pass
    else:
        raise ValueError("description mismatch was accepted")
    return {"schema": "zarc.diagnostic-independent-decode/1",
            "source_sha256": hashlib.sha256(Path(uds.__file__).read_bytes()).hexdigest(),
            "description_sha256": hashlib.sha256(json.dumps(DESCRIPTION, sort_keys=True,
                separators=(",", ":")).encode()).hexdigest(), "description": DESCRIPTION,
            "decoder": "udsoncan==" + PEER, "cases": rows, "description_mismatch": "REFUSED",
            "scope": "OFFLINE_SYNTHETIC_UDS_PAYLOADS", "virtual_transport": "NOT RUN",
            "odx": "OPEN", "dtc_mapping": "NOT ALLOCATED", "physical": "NOT RUN",
            "acceptance": "NOT RUN", "result": "PASS_SCOPED"}


if __name__ == "__main__":
    first, second = run(), run()
    require(first == second, "normalized repeat disagreement")
    print(json.dumps(first, sort_keys=True, indent=2))
