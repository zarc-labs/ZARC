# SPDX-License-Identifier: Apache-2.0
"""Top-level OAIF consumer facade for ZARC (Programme E02).

:class:`OaifConsumer` ties together pinned-surface resolution, observation handling,
lifecycle behaviour and negotiation. It is a consumer-scope scaffold over a contract release
that upstream itself records as a review candidate, so it never claims qualified-consumer
status, normative admission, cutover or conformance.

Authority resolution is the pinned record, not a checkout. The consumer resolves
`authority.json`, hash-verifies the vendored corpus behind it, and reports an explicit
`UNRESOLVED` state when anything disagrees. There is no sibling directory to fall back on and
no degraded skip to mistake for an answer: a refusal names the paths that failed. Absence of
verification is never reported as success, and no unverified content is served.

All work is in-process over installed package data: no network, no installs, no sibling
checkout, no physical qualification.

Provenance: DELEGATED_AGENT_IMPLEMENTATION_2026-12-19. Agent-authored; no reviewer, approver or
review date is recorded and none was supplied.
"""
from __future__ import annotations

import engineering.integration.oaif.authority as auth
from engineering.integration.oaif.contracts import (
    candidate_comparison,
    load_surface,
    surface_findings,
)
from engineering.integration.oaif.negotiation import (
    consumer_endpoint,
    negotiate_admission,
    registry_pins,
)
from engineering.integration.oaif.observation import (
    ENVELOPE_CONTRACT,
    OBSERVATION_CONTRACT,
    admit_envelope,
    admit_observation,
)
from engineering.integration.oaif.report import draft_markers, draft_report

#: The review's open prerequisites are a projection of the authority record's own authorization
#: tokens rather than a restatement of them: a record that moved could otherwise be reported with
#: the previous edition's status, which is the one claim this facade must never get wrong.
OPEN_PREREQUISITES = (("normative_admission", "normative admission"),
                      ("consumer_cutover", "consumer cutover"),
                      ("rights_clearance", "rights clearance"),
                      ("independent_review", "independent review"))


class OaifConsumer:
    """A non-normative typed interface adapter over the pinned OAIF release."""

    def __init__(self, *, verify: bool = True):
        self.surface = load_surface(verify=verify)
        self.available = self.surface.get("status") == "AVAILABLE"
        self.skip_reason = None if self.available else self.surface.get("reason")
        self.findings = list(surface_findings(self.surface))

    @property
    def resolution_status(self) -> str:
        """The named resolution state of the pinned authority."""
        return "RESOLVED" if self.available else "UNRESOLVED"

    @property
    def unresolved(self) -> bool:
        """True when the authority record or the corpus behind it does not verify."""
        return not self.available

    @property
    def status(self) -> str:
        # Absence of verification is an explicit unresolved state, not a degraded skip.
        return "AVAILABLE" if self.available else "UNRESOLVED"

    # --- observation handling (typed local adapters, always available) ---
    def admit_observation(self, record) -> bool:
        return admit_observation(record)

    def admit_envelope(self, record) -> bool:
        return admit_envelope(record)

    # --- negotiation ---
    def declare_endpoint(self, contract=ENVELOPE_CONTRACT, revision="1.0.0", *,
                         offered=("observation-admission",), required=()):
        """Declare this consumer's endpoint for a contract, or the reason it cannot."""
        return consumer_endpoint(self.surface, contract, revision,
                                 offered=offered, required=required)

    def negotiate_with_peer(self, peer, *, contract=ENVELOPE_CONTRACT):
        """Negotiate a peer endpoint against this consumer's declaration.

        When the pinned surface does not verify, the result is an explicit UNRESOLVED refusal
        naming the reason; no negotiation is fabricated from an unreadable authority.
        """
        if not self.available:
            return draft_report("negotiation", {
                "status": "UNRESOLVED",
                "reason": self.skip_reason,
                "resolution_status": self.resolution_status,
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

    # --- release comparison ---
    def compare_candidate(self, other_surface=None):
        """Compare this build's surface against another surface report."""
        return candidate_comparison(self.surface,
                                    other_surface if other_surface is not None else self.surface)

    # --- aggregate review ---
    def review(self):
        """Aggregate a marked review of the consumer's current state."""
        endpoint, endpoint_reason = self.declare_endpoint()
        record = auth.authority()
        payload = {
            "surface_status": self.surface.get("status"),
            "surface_reason": self.surface.get("reason"),
            "release": record.release,
            "interface_format": record.interface_format,
            "profile": {"id": record.profile, "version": record.profile_version},
            "source_commit": record.commit,
            "source_tree": record.tree,
            "pinned_paths": len(record.files),
            "schemas": sorted(self.surface.get("contracts", {})),
            "endpoint_declared": endpoint is not None,
            "endpoint_reason": endpoint_reason,
            "resolution_status": self.resolution_status,
            "findings": list(self.findings),
            "release_comparison": self.compare_candidate(),
            "authorization": dict(record.authorization),
            "open_prerequisites": [f"{label}: {record.authorization[key]}"
                                   for key, label in OPEN_PREREQUISITES],
        }
        return draft_report("consumer-review", payload)


__all__ = ["OaifConsumer", "OBSERVATION_CONTRACT", "ENVELOPE_CONTRACT", "draft_markers"]
