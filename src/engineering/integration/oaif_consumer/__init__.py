# SPDX-License-Identifier: Apache-2.0
"""Draft OAIF contract consumer for ZARC (Programme E02).

This package is a DRAFT, NON-NORMATIVE, consumer-scope typed interface
adapter. It consumes OAIF DRAFT contracts read-only from a sibling OAIF
checkout and models the review profiles as typed Python adapters:

- observation handling (``observation``),
- lifecycle behaviour (``lifecycle``),
- negotiation against the draft profile (``negotiation``),
- contract-surface resolution and candidate comparison (``contracts``),
- draft/non-normative report marking (``report``),
- the top-level facade (``consumer``).

It never claims qualified-consumer status or normative admission. OAIF
normative admission is PENDING (Programme D is still running). All outputs
are marked draft/non-normative. In-process fixtures only; no network, no
installs, no physical qualification.
"""
from engineering.integration.oaif_consumer.consumer import OaifConsumer
from engineering.integration.oaif4 import ConsumerContract
from engineering.integration.oaif_consumer.contracts import (
    resolve_oaif_root,
    load_surface,
    candidate_comparison,
)

__all__ = [
    "OaifConsumer",
    "ConsumerContract",
    "resolve_oaif_root",
    "load_surface",
    "candidate_comparison",
]
