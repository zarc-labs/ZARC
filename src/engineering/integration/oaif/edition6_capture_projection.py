# SPDX-License-Identifier: Apache-2.0
"""Project retained Genesis warning reports into the OAIF 6 candidate contract.

Integration-layer only: this module imports nothing from `engineering.simulation`. The capture
codec is a required argument rather than an import, so the caller composes the two layers and
`872b962a`'s stated isolation is actually complete. Injection does not relax the integrity claim
-- `inspect_capture` runs the released format and digest law over exactly the bytes handed in, and
it must be handed in, so a caller cannot project rows it never inspected.
"""
import re


def project_warning(raw, capture_sha256, bundle, contract_sha256, inspect_capture):
    """Project complete central warning reports into the admitted Genesis event.

    The caller must obtain the bundle through CandidateEnvironment.admit_genesis and the capture
    inspector from the layer that owns the capture format. Capture integrity does not authenticate
    the producer or establish a common clock. No event is emitted for incomplete rounds.
    """
    if not (isinstance(contract_sha256, str)
            and re.fullmatch(r"sha256:[0-9a-f]{64}", contract_sha256)
            and bundle.contract_digest == contract_sha256):
        raise ValueError("Genesis contract pin mismatch")
    member = bundle.member("warning")
    if not (member.get("kind") == "event" and member.get("type") == "bool"
            and member.get("unit") == "1"
            and member.get("meaning") == "simulated-obstacle-warning"):
        raise ValueError("Genesis warning contract mismatch")
    capture = inspect_capture(raw, capture_sha256)
    events, refused = [], []
    for row in capture["rounds"]:
        if not row["all_zones_observed"]:
            refused.append({"sequence": row["sequence"], "reason": "INCOMPLETE_ROUND"})
            continue
        value = row["warning"]
        bundle.validate_member_value("warning", value, purpose="payload", quality="valid")
        events.append({"member": "warning", "sequence": row["sequence"],
                       "value": value, "quality": "valid"})
    return {"schema": "zarc.genesis-warning-projection/1",
            "contract_sha256": contract_sha256, "capture_sha256": capture_sha256,
            "events": events, "refused": refused,
            "producer_authenticity": "NOT_ESTABLISHED",
            "clock": "CAPTURE_SEQUENCE_ONLY", "acceptance": "NOT RUN"}
