"""Local synthetic Engineering Studio preview backed by existing verification engines."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
from html import escape
from pathlib import Path

from .one_to_many import FIXTURES, PROFILES, ROOT, _profiles, verify_record
from .one_to_many_campaign import run_campaign
from .serialization import load_json, sha256_file, sha256_object, write_json, write_text

DELIVERY_SCHEMA = "synthetic.one-to-many-delivery/1"
CAPABILITIES = ["declared-limit-check", "sha256-pin", "scoped-synthetic-observation"]


def build_preview(workspace, profiles_path, case_path, repeats=3):
    """Local service API: run producer/reference/recipient checks and project allowed output."""
    workspace, profiles_path, case_path = map(Path, (workspace, profiles_path, case_path))
    result = run_campaign(workspace, profiles_path, case_path, repeats)
    campaign = result["campaign"]
    if not verify_record(campaign):
        raise ValueError("campaign digest mismatch")
    record = campaign["record"]
    if (record["scope"] != "SYNTHETIC_HOST_LOCAL_LOOPBACK"
            or record["development_checks"] != "PASS" or record["acceptance"] != "NOT RUN"
            or record["conformance"] != "C0"):
        raise ValueError("unexpected campaign scope")
    pin = record["profile_file_sha256"]
    digest = sha256_file(profiles_path)
    if digest != pin:
        raise ValueError(
            f"profile identity changed before load: {profiles_path} hashes to {digest} but the "
            f"campaign record's profile_file_sha256 is {pin}; pass the profile file the campaign "
            f"ran against, or re-run the campaign")
    profiles = {p["recipient_id"]: p for p in _profiles(load_json(profiles_path))}
    digest = sha256_file(profiles_path)
    if digest != pin:
        raise ValueError(
            f"profile identity changed while loading: {profiles_path} hashed to {pin} before the "
            f"read and to {digest} after it; the file moved under the run, so repeat it against a "
            f"profile that is not being written")
    producer = record["result"]["producer_evidence"]
    if not verify_record(producer):
        raise ValueError("producer digest mismatch")
    summary = producer["record"]
    if not summary["equivalent_to_full_reference"] or summary["source_manifest_sha256"] != record["source_manifest_sha256"]:
        raise ValueError("campaign and producer disagree")
    reviews = {r["recipient_id"]: r for r in record["result"]["recipient_reviews"]}
    deliveries, rows = {}, []
    for envelope in summary["recipient_records"]:
        if not verify_record(envelope):
            raise ValueError("recipient digest mismatch")
        rec = envelope["record"]
        recipient = rec["recipient_id"]
        if recipient in deliveries or recipient not in profiles or recipient not in reviews:
            raise ValueError("unexpected recipient inventory")
        profile, review = profiles[recipient], reviews[recipient]
        if (rec["profile_sha256"] != sha256_object(profile)
                or review["source_record_sha256"] != envelope["record_sha256"]
                or review["reference_equivalence"] != "MATCHED LOCAL SYNTHETIC SOURCE"
                or review["review_checks"] != "PASS" or review["acceptance"] != "NOT RUN"):
            raise ValueError("recipient identity or review mismatch")
        delivery = {"schema": DELIVERY_SCHEMA, "required_capabilities": list(CAPABILITIES),
                    "record_envelope": envelope}
        deliveries[recipient] = {
            "delivery": delivery, "profile": profile,
            "local_pins": {"delivery_sha256": sha256_object(delivery),
                           "source_manifest_sha256": record["source_manifest_sha256"],
                           "pin_authority": "LOCAL_SYNTHETIC_LOOPBACK_ONLY"},
        }
        rows.append({"recipient_id": recipient, "configuration_id": rec["configuration_id"],
                     "checks": [{"check_id": item["check_id"],
                                 "baseline": item["baseline"]["record"]["result"],
                                 "revised": item["observation"]["record"]["result"],
                                 "action": item["action"]} for item in rec["checks"]],
                     "review_required": review["review_required"],
                     "recipient_decision": "NOT_RECORDED",
                     "delivery_sha256": sha256_object(delivery)})
    if set(deliveries) != set(profiles) or set(reviews) != set(profiles):
        raise ValueError("incomplete recipient inventory")
    public = {"schema": "synthetic.engineering-studio-preview/1",
              "campaign_sha256": campaign["record_sha256"],
              "source_manifest_sha256": record["source_manifest_sha256"],
              "repeat_count": record["repeat_count"], "scope": record["scope"],
              "counts_per_trial": record["counts_per_trial"],
              "h0_impact": summary["h0_impact"], "recipients": rows,
              "reference_equivalence": "MATCHED LOCAL SYNTHETIC SOURCE",
              "source_authentication": "NOT VERIFIED", "commercial_benefit": "NOT MEASURED",
              "reuse_authorized": False, "acceptance": "NOT RUN", "conformance": "C0"}
    return {"overview": {"record": public, "record_sha256": sha256_object(public)},
            "deliveries": deliveries, "benchmark": result["benchmark"]}


def render_preview(envelope):
    """Static, offline presentation only. Every displayed result derives from the sealed summary."""
    if not verify_record(envelope):
        raise ValueError("overview digest mismatch")
    record = envelope["record"]
    if (record["schema"] != "synthetic.engineering-studio-preview/1"
            or record["scope"] != "SYNTHETIC_HOST_LOCAL_LOOPBACK"
            or record["acceptance"] != "NOT RUN" or record["conformance"] != "C0"):
        raise ValueError("unexpected overview scope")
    def cell(value):
        return "<td>" + escape(str(value)) + "</td>"
    count_rows = "".join("<tr>" + cell(key) + cell(value) + "</tr>"
                         for key, value in record["counts_per_trial"].items())
    comparisons = "".join("<tr>" + "".join(cell(v) for v in (
        row["recipient_id"], row["configuration_id"], check["check_id"], check["baseline"],
        check["revised"], check["action"])) + "</tr>"
        for row in record["recipients"] for check in row["checks"])
    impacts = "".join("<details><summary>" + escape(key) + "</summary><ul>"
                      + "".join("<li>" + escape(str(v)) + "</li>" for v in values)
                      + "</ul></details>" for key, values in record["h0_impact"].items())
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ZARC Engineering Studio — local preview</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f1f5f9;color:#182538;font:16px/1.5 system-ui,sans-serif}}
header{{background:#182538;color:white;padding:2rem max(1rem,calc((100vw - 1060px)/2))}}
main{{max-width:1060px;margin:auto;padding:1.5rem}}section{{background:white;border:1px solid #cbd5e1;border-radius:12px;padding:1.25rem;margin-bottom:1rem}}
h1,h2{{line-height:1.2}}p,code{{overflow-wrap:anywhere}}table{{border-collapse:collapse;width:100%;font-size:.9rem}}
td,th{{padding:.65rem;text-align:left;border-bottom:1px solid #e2e8f0}}.scroll{{overflow:auto}}
summary{{cursor:pointer;padding:.4rem}}.scope{{font-weight:600}}
</style></head><body><header><h1>ZARC Engineering Studio</h1>
<p>Local synthetic engineering preview · Acceptance NOT RUN · C0</p></header><main>
<section><h2>Campaign evidence</h2><p class="scope">{escape(record["scope"])}</p>
<p>Repeated runs: {escape(str(record["repeat_count"]))}. Source authentication: NOT VERIFIED.
Commercial benefit: NOT MEASURED. No mandatory test waiver or reuse authorization.</p>
<p>Campaign SHA-256: <code>{escape(record["campaign_sha256"])}</code></p>
<p>Source manifest SHA-256: <code>{escape(record["source_manifest_sha256"])}</code></p>
<p>Overview SHA-256: <code>{escape(envelope["record_sha256"])}</code></p>
<p><a href="overview.json">Machine-readable overview</a> · <a href="benchmark.json">Synthetic timing report</a></p></section>
<section><h2>Recipient comparisons</h2><div class="scroll"><table>
<thead><tr><th>Recipient</th><th>Configuration</th><th>Check</th><th>Baseline</th><th>Revised</th><th>Action</th></tr></thead>
<tbody>{comparisons}</tbody></table></div><p>These are declared-value checks, not independent manufacturer decisions or native ECU observations.</p></section>
<section><h2>Change impact</h2>{impacts}</section>
<section><h2>Actual check counts per trial</h2><table><thead><tr><th>Measure</th><th>Count</th></tr></thead><tbody>{count_rows}</tbody></table>
<p>Counts concern synthetic computations only. The full reference is executed in every trial.</p></section>
</main></body></html>
"""


def write_preview(output, result):
    output = Path(output).resolve()
    build = (ROOT / "build").resolve()
    if output == build or not output.is_relative_to(build):
        raise ValueError("output must be a new subdirectory of build/")
    # Never overwrite existing evidence or a previous preview.
    output.mkdir(parents=True, exist_ok=False)
    overview = result["overview"]
    write_json(output / "overview.json", overview)
    write_json(output / "benchmark.json", result["benchmark"])
    write_text(output / "index.html", render_preview(overview))
    for recipient, item in result["deliveries"].items():
        if not recipient or any(c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-" for c in recipient):
            raise ValueError("invalid output identity")
        target = output / "recipients" / recipient
        for key, filename in (("delivery", "delivery.json"), ("profile", "profile.json"),
                              ("local_pins", "local-pins.json")):
            write_json(target / filename, item[key])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "engineering-studio")
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    try:
        # Only the existing authored synthetic workspace is admitted by this CLI.
        result = build_preview(FIXTURES / "supplier-workspace", PROFILES,
                               FIXTURES / "cases" / "H0-03.json", args.repeats)
        write_preview(args.out, result)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(2, f"Studio preview refused: {exc}\n")
    print(f"Generated offline preview at {args.out / 'index.html'}; acceptance NOT RUN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
