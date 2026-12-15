"""Publish only the authored synthetic campaign's allowlisted development evidence."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from engineering.local_exchange.engineering_studio import build_preview
from engineering.local_exchange.one_to_many import FIXTURES, PROFILES, verify_record
from engineering.local_exchange.serialization import sha256_object

from .data import REPO, Site
from .layout import callout, e, page, page_head, section, status_tags, table


def project(site: Site):
    # Re-execute the exact checked-out synthetic campaign. No recipient
    # delivery, profile, source workspace or private evidence is published.
    result = build_preview(FIXTURES / "supplier-workspace", PROFILES,
                           FIXTURES / "cases" / "H0-03.json", repeats=3)
    envelope = result["overview"]
    if not verify_record(envelope):
        raise ValueError("synthetic campaign overview digest mismatch")
    record = envelope["record"]
    if (record["scope"] != "SYNTHETIC_HOST_LOCAL_LOOPBACK"
            or record["acceptance"] != "NOT RUN" or record["conformance"] != "C0"):
        raise ValueError("unsupported public evidence scope")
    projected = {
        "schema": "synthetic.portal-evidence/1", "source_commit": site.checkout,
        "campaign_sha256": record["campaign_sha256"], "overview_sha256": envelope["record_sha256"],
        "repeat_count": record["repeat_count"], "scope": record["scope"],
        "counts_per_trial": record["counts_per_trial"],
        "recipient_comparisons": [
            {"recipient_id": row["recipient_id"], "checks": [
                {"check_id": item["check_id"], "baseline": item["baseline"], "revised": item["revised"],
                 "action": item["action"]} for item in row["checks"]]}
            for row in record["recipients"]],
        "acceptance": "NOT RUN", "conformance": "C0", "commercial_benefit": "NOT MEASURED",
        "source_authentication": "NOT VERIFIED", "reuse_authorized": False,
        "native_execution": "NOT ASSERTED BY THIS RECORD",
    }
    return {"record": projected, "record_sha256": sha256_object(projected)}


def evidence(site: Site, envelope):
    record = envelope["record"]
    if (not verify_record(envelope) or record["source_commit"] != site.checkout
            or record["scope"] != "SYNTHETIC_HOST_LOCAL_LOOPBACK"
            or record["acceptance"] != "NOT RUN" or record["conformance"] != "C0"):
        raise ValueError("public evidence source or scope mismatch")
    body = page_head("Reproducible engineering evidence",
                     "This checkout ran the local synthetic supplier campaign during the portal build.",
                     meta=status_tags(site), kicker="Development evidence")
    body += section("Evidence boundary", callout("warning", "Synthetic development results only",
                    "<p>Not native ECU execution, independent recipient acceptance, or measured commercial benefit. "
                    "No mandatory tests may be waived. C0; acceptance NOT RUN.</p>"), anchor="boundary")
    body += section("Exact source and reproduction",
                    f'<p>Source commit: <code>{e(site.checkout)}</code></p>'
                    f'<p>Campaign SHA-256: <code>{e(record["campaign_sha256"])}</code></p>'
                    f'<p>Public projection SHA-256: <code>{e(envelope["record_sha256"])}</code></p>'
                    f'<p>Repeated local trials: {e(record["repeat_count"])}. '
                    '<a href="downloads/engineering-evidence.json">Machine-readable projection</a></p>'
                    f'<p><a href="{REPO}/actions?query=sha%3A{e(site.checkout)}">Exact-revision CI history</a> '
                    f'· <a href="{REPO}/blob/{e(site.checkout)}/docs/design/local-engineering/engineering-studio.md">Reproduce the local preview</a></p>'
                    '<p>Run the documented Studio command at this source revision to reproduce the deterministic campaign. '
                    'CI workflow conclusions are not inferred from page publication.</p>', anchor="provenance")
    rows = [[e(row["recipient_id"]), e(item["check_id"]), e(item["baseline"]),
             e(item["revised"]), e(item["action"])]
            for row in record["recipient_comparisons"] for item in row["checks"]]
    body += section("Recipient-specific declared comparisons",
                    table(["Recipient", "Check", "Baseline", "Revised", "Action"], rows,
                          caption="Authored synthetic configurations; not actual customer decisions"),
                    anchor="comparisons")
    body += section("Observed operation counts",
                    table(["Measure", "Count per trial"],
                          [[e(key), e(value)] for key, value in record["counts_per_trial"].items()],
                          caption="Full reference executed; commercial benefit NOT MEASURED"),
                    anchor="counts")
    return page(site, title="Engineering evidence", description="Revision-bound synthetic engineering campaign and reproduction.",
                path="engineering-evidence.html", body=body, nav="commercial")
