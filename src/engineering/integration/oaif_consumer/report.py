# SPDX-License-Identifier: Apache-2.0
"""Draft/non-normative report marking for the OAIF consumer.

Every output of this package is wrapped with explicit markers so that no
consumer can be mistaken for a qualified or normatively admitted one. The
markers state the review scope, the absent normative admission, the PENDING
approval dependency (Programme D), and the NOT RUN acceptance. A content
digest is computed over the report for integrity, using the canonical-
serialization digest mirrored in ``contracts`` (byte-identical to
``engineering.local_exchange.serialization.sha256_object``).
"""
from __future__ import annotations

from engineering.integration.oaif_consumer.contracts import sha256_object

REPORT_SCHEMA = "zarc.oaif-draft-consumer-report/1"
DRAFT_SCOPE = "DRAFT_CONSUMER_REVIEW"
AUTHORITY = "zarc-labs/ZARC"


def draft_markers() -> dict:
    """Return the fixed draft/non-normative marker set."""
    return {
        "scope": DRAFT_SCOPE,
        "authority": AUTHORITY,
        "normative_admission": False,
        "qualified_consumer": False,
        "acceptance": "NOT RUN",
        "independent_review": "NOT RUN",
        "physical_qualification": "NOT RUN",
        "network": "NOT_USED",
        "normative_approval": "PENDING (Programme D admission outstanding)",
    }


def draft_report(subject: str, payload: dict) -> dict:
    """Wrap a payload in a marked, digested draft report."""
    report = {
        "schema": REPORT_SCHEMA,
        "subject": subject,
        **draft_markers(),
        "payload": payload,
    }
    return {"record": report, "record_sha256": sha256_object(report)}


__all__ = ["REPORT_SCHEMA", "DRAFT_SCOPE", "AUTHORITY", "draft_markers", "draft_report"]