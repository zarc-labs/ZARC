# SPDX-License-Identifier: Apache-2.0
"""Top-level draft OAIF consumer facade for ZARC (Programme E02).

:class:`OaifConsumer` ties together contract-surface resolution, observation
handling, lifecycle behaviour and negotiation against the draft profile. It is
a DRAFT, NON-NORMATIVE, consumer-scope scaffold. It never claims qualified-
consumer status or normative admission; OAIF normative admission is PENDING
(Programme D). When the sibling OAIF checkout is absent the consumer degrades
to an explicit SKIP with a reason rather than raising. All work is in-process;
no network, no installs, no physical qualification.
"""
from __future__ import annotations

from engineering.integration.oaif_consumer.contracts import (
    ENVELOPE_CONTRACT,
    OBSERVATION_CONTRACT,
    candidate_comparison,
    load_surface,
)
from engineering.integration.oaif_consumer.negotiation import (
    consumer_endpoint,
    negotiate_admission,
    registry_pins,
)
from engineering.integration.oaif_consumer.observation import (
    admit_envelope,
    admit_observation,
)
from engineering.integration.oaif_consumer.report import draft_markers, draft_report


class OaifConsumer:
    """A draft, non-normative typed interface adapter for OAIF contracts."""

    def __init__(self, root=None):
        self.surface = load_surface(root)
        self.available = self.surface.get("status") == "AVAILABLE"
        self.skip_reason = None if self.available else self.surface.get("reason")

    @property
    def status(self) -> str:
        return "AVAILABLE" if self.available else "SKIPPED"

    # --- observation handling (always available; typed local adapters) ---
    def admit_observation(self, record) -> bool:
        return admit_observation(record)

    def admit_envelope(self, record) -> bool:
        return admit_envelope(record)

    # --- negotiation against the draft profile ---
    def declare_endpoint(self, contract=ENVELOPE_CONTRACT, revision="1.0.0", *,
                         offered=("observation-admission",), required=()):
        """Declare this consumer's endpoint for a draft contract, or SKIP."""
        return consumer_endpoint(self.surface, contract, revision,
                                 offered=offered, required=required)

    def negotiate_with_peer(self, peer, *, contract=ENVELOPE_CONTRACT):
        """Negotiate a peer endpoint against this consumer's draft declaration.

        Returns a marked draft report. When the OAIF checkout is absent the
        result is an explicit SKIP with a reason; no negotiation is fabricated.
        """
        if not self.available:
            return draft_report("negotiation", {
                "status": "SKIPPED", "reason": self.skip_reason,
                "contract": contract,
            })
        endpoint, reason = self.declare_endpoint(contract)
        if endpoint is None:
            return draft_report("negotiation", {
                "status": "SKIPPED", "reason": reason, "contract": contract,
            })
        status, context = negotiate_admission(endpoint, peer, registry_pins(self.surface))
        return draft_report("negotiation", {
            "status": status,
            "contract": contract,
            "selection": (None if context is None else {
                "revision": context.revision,
                "digest": context.digest,
                "representation": context.representation,
                "features": list(context.features),
            }),
        })

    # --- candidate comparison ---
    def compare_candidate(self):
        return candidate_comparison(self.surface)

    # --- aggregate review ---
    def review(self):
        """Aggregate a marked draft review of the consumer's current state."""
        endpoint, endpoint_reason = self.declare_endpoint()
        payload = {
            "surface_status": self.surface.get("status"),
            "surface_reason": self.surface.get("reason"),
            "oaif_root": self.surface.get("oaif_root"),
            "oaif_commit": self.surface.get("oaif_commit"),
            "contracts": sorted(self.surface.get("contracts", {})),
            "endpoint_declared": endpoint is not None,
            "endpoint_reason": endpoint_reason,
            "candidate_comparison": self.compare_candidate(),
            "pending_prerequisites": [
                "Programme D OAIF normative admission (PENDING)",
                "Qualified-consumer status (NOT CLAIMED; scaffold evolves toward it)",
            ],
        }
        return draft_report("consumer-review", payload)


__all__ = ["OaifConsumer", "OBSERVATION_CONTRACT", "ENVELOPE_CONTRACT"]