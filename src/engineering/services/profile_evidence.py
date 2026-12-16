"""Build configuration-bound, domain-separated assurance evidence checklists."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import re

COMMON = ("test_reports", "tool_confidence", "independence_record")
WORK_PRODUCTS = {
    "safety": ("plan", "hazard_analysis", "safety_case") + COMMON,
    "security": ("tara", "security_controls", "residual_risk") + COMMON,
}
RESULTS = {"PASS", "FAIL", "INCONCLUSIVE", "UNAVAILABLE", "NOT RUN"}
MAX_ARTIFACT_BYTES = 16 * 1024 * 1024
MAX_TOTAL_BYTES = 64 * 1024 * 1024


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def pin(value, length=64):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{%d}" % length, value) is not None


def identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value) is not None


def exact(value, fields, reason):
    require(type(value) is dict and set(value) == set(fields), reason)


def build(configuration, *, source_commit, expected_configuration_sha256,
          allocations, records, artifacts):
    """Return a review-input pack, never a certification or independent verdict.

    The expected configuration digest and allocations come from the accountable
    configuration owner. Evidence bytes are resolved by digest. Each domain
    needs its own record, even when it references a shared artifact.
    """
    require(type(configuration) is dict and pin(source_commit, 40)
            and pin(expected_configuration_sha256)
            and fingerprint(configuration) == expected_configuration_sha256,
            "configuration identity mismatch")
    domains = configuration.get("selected_assurance_domains")
    require(type(domains) is list and len(domains) <= len(WORK_PRODUCTS)
            and all(isinstance(d, str) and d in WORK_PRODUCTS for d in domains)
            and len(set(domains)) == len(domains), "invalid domain selection")
    selected = sorted(domains)
    exact(allocations, selected, "allocation outside selected domains or missing domain")
    slots = set()
    for domain in selected:
        exact(allocations[domain], WORK_PRODUCTS[domain], "incomplete domain checklist")
        for product, allocation in allocations[domain].items():
            exact(allocation, ("owner", "due_gate"), "invalid responsibility allocation")
            require(identifier(allocation["owner"]) and identifier(allocation["due_gate"]),
                    "invalid owner or due gate")
            slots.add((domain, product))
    require(type(artifacts) is dict and len(artifacts) <= len(slots)
            and all(pin(key) and type(raw) is bytes and 0 < len(raw) <= MAX_ARTIFACT_BYTES
                    for key, raw in artifacts.items()), "invalid artifact inventory")
    require(sum(map(len, artifacts.values())) <= MAX_TOTAL_BYTES, "artifact budget exceeded")
    require(all(hashlib.sha256(raw).hexdigest() == key for key, raw in artifacts.items()),
            "artifact digest mismatch")
    require(type(records) is list and len(records) <= len(slots), "invalid record inventory")
    supplied, used = {}, set()
    for record in records:
        exact(record, ("domain", "work_product", "configuration_sha256", "source_commit",
                       "artifact_sha256", "source_result", "finding"), "invalid evidence record")
        domain, product = record["domain"], record["work_product"]
        require(isinstance(domain, str) and isinstance(product, str)
                and (domain, product) in slots and (domain, product) not in supplied,
                "unexpected or duplicate domain work product")
        require(record["configuration_sha256"] == expected_configuration_sha256
                and record["source_commit"] == source_commit, "evidence scope mismatch")
        digest = record["artifact_sha256"]
        require(pin(digest) and digest in artifacts, "unresolved supporting artifact")
        require(isinstance(record["source_result"], str) and record["source_result"] in RESULTS
                and isinstance(record["finding"], str) and 1 <= len(record["finding"].strip()) <= 4096,
                "invalid domain conclusion")
        supplied[domain, product] = record
        used.add(digest)
    require(used == set(artifacts), "unallocated supporting artifact")
    packs = {}
    for domain in selected:
        rows = []
        for product in WORK_PRODUCTS[domain]:
            record = supplied.get((domain, product))
            row = {"work_product": product, **allocations[domain][product], "acceptance": "NOT RUN"}
            if record is None:
                row.update(state="MISSING", artifact_sha256=None, source_result="NOT RUN",
                           finding="Evidence not supplied")
            else:
                row.update(state="REVIEW_REQUIRED" if record["source_result"] == "PASS" else "HOLD",
                           **{key: record[key] for key in ("artifact_sha256", "source_result", "finding")})
            rows.append(row)
        packs[domain] = {"rows": rows, "checklist_state": "HOLD" if any(
            row["state"] != "REVIEW_REQUIRED" for row in rows) else "REVIEW_REQUIRED",
            "independent_review": "NOT RUN", "acceptance": "NOT RUN"}
    result = {"schema": "zarc.profile-evidence-pack/1", "source_commit": source_commit,
              "configuration_sha256": expected_configuration_sha256,
              "selected_domains": selected, "packs": packs,
              "applicability": "SELECTED" if selected else "NO_DOMAIN_SELECTED",
              "certification_authority": False, "acceptance": "NOT RUN"}
    return {**result, "pack_sha256": fingerprint(result)}
