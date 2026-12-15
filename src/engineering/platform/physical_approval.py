# SPDX-License-Identifier: Apache-2.0
"""Verify an externally trusted, configuration-bound physical campaign plan decision."""
import json
from engineering.local_exchange.serialization import sha256_object
from engineering.services.trust import verify_detached
from .physical_records import digest, exact, identity, require

REQUIREMENTS = ("RT-010", "RT-012", "RT-013", "SVC-028", "SVC-029")


def verify_plan_decision(plan, decision_bytes, signature, public_key, *, trusted_key_sha256):
    """Authenticate a detached decision using an externally provisioned key.

    Trust provisioning and role delegation must be controlled independently.
    A valid signature binds the stated approval, not hardware measurements.
    """
    proof = verify_detached(decision_bytes, signature, public_key, trusted_key_sha256)
    def unique(pairs):
        out = {}
        for key, value in pairs:
            require(key not in out, "duplicate decision key")
            out[key] = value
        return out
    decision = json.loads(decision_bytes.decode("utf-8"), object_pairs_hook=unique)
    exact(decision, ("schema", "decision", "authority", "plan_sha256",
                     "configuration_sha256", "target", "requirements"))
    require(decision["schema"] == "zarc.g1-plan-approval/1"
            and decision["decision"] == "APPROVED"
            and identity(decision["authority"])
            and digest(decision["plan_sha256"])
            and decision["plan_sha256"] == sha256_object(plan)
            and decision["configuration_sha256"] == plan["configuration_sha256"]
            and decision["target"] == plan["target"]
            and decision["requirements"] == list(REQUIREMENTS), "plan decision mismatch")
    return {"plan_sha256": decision["plan_sha256"], "authority": decision["authority"],
            "signature": proof, "physical_acceptance": "NOT RUN"}
