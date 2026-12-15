# SPDX-License-Identifier: Apache-2.0
"""Independent offline CAN description check of actual staged native host results."""
from decimal import Decimal
from importlib.metadata import version
import json

from engineering.simulation import staged_migration as reference
from engineering.simulation import staged_migration_fixture as fixture
from engineering.simulation import staged_migration_native as native

PEER = "40.7.1"


def run():
    reference.require(version("cantools") == PEER, "unadmitted DBC reader version")
    import cantools
    reference.require(reference.digest(fixture.DBC) == reference.DBC_PIN, "DBC pin mismatch")
    database = cantools.database.load_string(fixture.DBC.decode("ascii"), database_format="dbc", strict=True)
    reference.require(len(database.messages) == 1, "unexpected message inventory")
    message = database.get_message_by_frame_id(42)
    reference.require(message.name == "Bench" and message.length == 2 and
                      not message.is_extended_frame and len(message.signals) == 1, "unexpected frame allocation")
    signal = message.signals[0]
    reference.require(signal.name == "Reading" and signal.unit == "count" and
                      signal.start == 0 and signal.length == 8 and
                      signal.byte_order == "little_endian" and not signal.is_signed and
                      Decimal(str(signal.scale)) == Decimal("0.5") and
                      Decimal(str(signal.offset)) == Decimal("-1"), "independent signal metadata mismatch")
    report = native.run()
    reference.require(report["result"] == "PASS_SCOPED", "native migration failed")
    stages = report["stages"]["stages"]
    reference.require([row["stage"] for row in stages] == ["baseline", "replacement", "fallback"],
                      "stage inventory mismatch")
    rows = []
    for stage in stages:
        observations = [row for row in stage["actual"] if row["transport"] == "CAN"]
        reference.require(len(observations) == 3, "missing CAN observations")
        for index, (row, expected) in enumerate(zip(observations, ("2.0", "4.0", None))):
            raw = row["payload_hex"]
            if raw is None:
                reference.require(expected is None and row["value"] is None and
                                  row["quality"] == "MISSING" and row["observed_identifier"] is None,
                                  "missing peer update incorrectly retained")
                decoded = None
            else:
                reference.require(row["observed_identifier"] == 42 and row["quality"] == "VALID",
                                  "unexpected observed frame")
                decoded = str(Decimal(str(message.decode(bytes.fromhex(raw),
                              decode_choices=False, scaling=True, allow_truncated=False)["Reading"])))
                reference.require(expected is not None and Decimal(decoded) == Decimal(expected) ==
                                  Decimal(row["value"]), "independent decoded value mismatch")
            reference.require(row["tick_ns"] == index * 5000000 and row["unit"] == "count" and
                              row["identifier"] == 42, "logical schedule/identity/unit mismatch")
            rows.append({"stage": stage["stage"], "sequence": index, "observation": row,
                         "independent_value": decoded, "verdict": "PASS_SCOPED"})
    return {"schema": "zarc.staged-migration-independent-dbc/1",
            "reader": "cantools==" + PEER, "native_report": report, "comparisons": rows,
            "result": "PASS_SCOPED", "independent_lin_parser": "NOT RUN",
            "independent_restbus": "NOT RUN", "physical": "NOT RUN", "acceptance": "NOT RUN"}


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, indent=2))
