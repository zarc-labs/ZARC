# SPDX-License-Identifier: Apache-2.0
"""Top-level draft OAIF consumer facade for ZARC (Programme E02).

:class:`OaifConsumer` ties together contract-surface resolution, observation
handling, lifecycle behaviour and negotiation against the draft profile. It is
a DRAFT, NON-NORMATIVE, consumer-scope scaffold. It never claims qualified-
consumer status or normative admission; OAIF normative admission is PENDING
(Programme D).

Authority resolution is pin-verified (migration decision D3). The consumer no
longer degrades when the sibling OAIF checkout is absent: ``resolve_pin_verified_root``
resolves against ``docs/governance/oaif-2-0-0-candidate-pin.json``, the sibling
checkout is only a cache whose bytes must hash to the pin's recorded digests,
and an absent, unreadable, malformed or mismatched authority yields an explicit
named UNRESOLVED state rather than a soft skip. A refusal stays a refusal:
nothing is fabricated and no unverified sibling content is served.

All work is in-process; no network, no installs, no physical qualification.

Provenance: DELEGATED_AGENT_IMPLEMENTATION_2026-12-19. Agent-authored; no
reviewer, approver or review date is recorded and none was supplied.
"""
from __future__ import annotations

from engineering.integration.oaif_consumer.contracts import (
    ENVELOPE_CONTRACT,
    OBSERVATION_CONTRACT,
    candidate_comparison,
    load_surface,
    resolve_pin_verified_root,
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
        # Authority resolution is separate from DRAFT surface resolution and is
        # never satisfied by an unverified sibling checkout.
        self.pin_resolution = resolve_pin_verified_root(root)

    @property
    def resolution_status(self) -> str:
        """The named pin-verified resolution state (RESOLVED or UNRESOLVED_*)."""
        return self.pin_resolution.get("state")

    @property
    def unresolved(self) -> bool:
        """True when the authority record is absent, malformed or mismatched."""
        return not self.pin_resolution.get("resolved")

    @property
    def status(self) -> str:
        # Absence is an explicit unresolved failure, not a degraded skip.
        if self.unresolved:
            return "UNRESOLVED"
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

        Returns a marked draft report. When the DRAFT surface is unavailable the
        result is an explicit UNRESOLVED refusal naming both the surface reason
        and the authority resolution state; no negotiation is fabricated.
        """
        if not self.available:
            return draft_report("negotiation", {
                "status": "UNRESOLVED",
                "reason": self.skip_reason,
                "resolution_status": self.resolution_status,
                "resolution_reason": self.pin_resolution.get("reason"),
                "contract": contract,
            })
        endpoint, reason = self.declare_endpoint(contract)
        if endpoint is None:
            return draft_report("negotiation", {
                "status": "UNRESOLVED", "reason": reason,
                "resolution_status": self.resolution_status,
                "contract": contract,
            })
        status, context = negotiate_admission(endpoint, peer, registry_pins(self.surface))
        return draft_report("negotiation", {
            "status": status,
            "contract": contract,
            "resolution_status": self.resolution_status,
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
            "resolution_status": self.resolution_status,
            "authority_resolution": self._authority_resolution_record(),
            "candidate_comparison": self.compare_candidate(),
            "pending_prerequisites": [
                "Programme D OAIF normative admission (PENDING)",
                "Qualified-consumer status (NOT CLAIMED; scaffold evolves toward it)",
                "OAIF 2.0.0 candidate pin record (depends on PR #1535 landing)",
            ],
        }
        return draft_report("consumer-review", payload)

    def _authority_resolution_record(self) -> dict:
        """Summarise the pin-verified resolution for the aggregate review record.

        Reports what was and was not verified. The semantic ``contract_digests``
        are never re-derived here, so ``contract_digests_verified`` stays False
        with the reason named: a file-digest pass is not a semantic pass.
        """
        resolution = self.pin_resolution
        return {
            "state": resolution.get("state"),
            "reason": resolution.get("reason"),
            "pin_path": resolution.get("pin_path"),
            "pin_present": resolution.get("pin_present"),
            "revision": resolution.get("revision"),
            "candidate_version": resolution.get("candidate_version"),
            "cache_root": resolution.get("cache_root"),
            "artifact_count": resolution.get("artifact_count"),
            "verified_artifact_count": resolution.get("verified_artifact_count"),
            "mismatch_count": len(resolution.get("mismatches") or []),
            "missing_artifact_count": len(resolution.get("missing_artifacts") or []),
            "contract_digest_count": resolution.get("contract_digest_count"),
            "contract_digests_verified": resolution.get("contract_digests_verified"),
            "contract_digests_note": resolution.get("contract_digests_note"),
            "consumer_cutover": resolution.get("consumer_cutover"),
        }


__all__ = ["OaifConsumer", "OBSERVATION_CONTRACT", "ENVELOPE_CONTRACT"]