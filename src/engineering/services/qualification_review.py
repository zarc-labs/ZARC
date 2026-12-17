# SPDX-License-Identifier: Apache-2.0
"""Validate signed, scope-bound qualification review inputs without approving them."""
import re

from engineering.local_exchange.serialization import canonical_bytes, sha256_bytes, sha256_object
from .configuration_applicability import CLAUSE_ROWS, CONTROLLED_SCOPES, REGISTER_ROWS, controlled_profile
from .trust import verify_detached, MAX_RECORD

MAX_TOTAL_BYTES = 64 * 1024 * 1024
MAX_ARTIFACTS_PER_CASE = 32
# The controlled register Scope set; a planned obligation may not carry a prose scope.
SCOPES = set(CONTROLLED_SCOPES)
ENVIRONMENTS = {"SYNTHETIC_HOST", "SIL", "HIL", "PHYSICAL", "ENGINEERING_REVIEW", "INDEPENDENT_WORKFLOW"}
VERDICTS = {"PASS", "FAIL", "INCONCLUSIVE", "UNAVAILABLE", "NOT RUN"}
DECISIONS = {"CONCUR", "REJECT", "HOLD"}
RECORDED_BASIS = "RECORDED_REQUIREMENT"
INHERITED_BASIS = "INHERITED_PARENT_CONTEXT; INDEPENDENT_CLAUSE_PLANNING_NOT_PERFORMED"
WORKLIST_ROWS = REGISTER_ROWS + CLAUSE_ROWS


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def pin(value, length=64):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{%d}" % length, value) is not None


def identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value) is not None


def exact(value, fields, reason):
    require(type(value) is dict and set(value) == set(fields), reason)


def validate_worklist(rows):
    require(isinstance(rows, list) and len(rows) == WORKLIST_ROWS, "incomplete qualification worklist")
    by_id = {}
    fields = ("id", "parent_id", "scope", "gate", "profile", "component", "interfaces",
              "method", "acceptance_criterion", "execution", "approval")
    # Previously pinned worklists have no planning_basis field. Keep their
    # serialized values intact and accept one consistent shape per worklist.
    explicit_basis = isinstance(rows[0], dict) and "planning_basis" in rows[0]
    if explicit_basis:
        fields += ("planning_basis",)
    for row in rows:
        exact(row, fields, "invalid qualification worklist row")
        require(all(isinstance(value, str) for value in row.values())
                and identifier(row["id"]) and row["id"] not in by_id and row["scope"] in SCOPES
                and controlled_profile(row["profile"])
                and row["acceptance_criterion"].strip() and row["method"].strip()
                and row["execution"] == "NOT RUN" and row["approval"] == "NOT RECORDED",
                "invalid or duplicate planned item")
        by_id[row["id"]] = row
    parents = {key for key, row in by_id.items() if not row["parent_id"]}
    clauses = set(by_id) - parents
    require(len(parents) == REGISTER_ROWS and len(clauses) == CLAUSE_ROWS
            and all(by_id[key]["parent_id"] in parents for key in clauses),
            "requirement and clause inventory mismatch")
    if explicit_basis:
        for key in parents:
            row = by_id[key]
            require(row["gate"].strip() and row["planning_basis"] == RECORDED_BASIS,
                    "invalid requirement planning basis")
        for key in clauses:
            row = by_id[key]
            parent = by_id[row["parent_id"]]
            require(row["planning_basis"] == INHERITED_BASIS
                    and row["gate"] == parent["gate"] and row["profile"] == parent["profile"],
                    "invalid inherited clause planning context")
    return by_id


def review_inputs(worklist, campaign, submissions, artifacts, public_keys, *,
                  expected_worklist_sha256, expected_campaign_sha256):
    """Review integrity and declared independence for selected cases.

    External pins and keys must come from the accountable qualification owner.
    Distinct keys/organizations are necessary, not sufficient, for actual
    independence. No product acceptance, qualification authority or approval
    is generated. Unselected items remain open, not implicitly inapplicable.
    """
    require(pin(expected_worklist_sha256) and sha256_object(worklist) == expected_worklist_sha256,
            "worklist fingerprint mismatch")
    rows = validate_worklist(worklist)
    exact(campaign, ("schema", "source_commit", "requirements_manifest_sha256",
                     "configuration_sha256", "worklist_sha256", "cases"), "invalid campaign")
    require(pin(expected_campaign_sha256) and sha256_object(campaign) == expected_campaign_sha256
            and campaign["schema"] == "zarc.qualification-review-campaign/1"
            and pin(campaign["source_commit"], 40)
            and pin(campaign["requirements_manifest_sha256"])
            and pin(campaign["configuration_sha256"])
            and campaign["worklist_sha256"] == expected_worklist_sha256, "campaign identity mismatch")
    cases = campaign["cases"]
    require(type(cases) is dict and 1 <= len(cases) <= len(rows) and set(cases) <= set(rows),
            "invalid selected case inventory")
    for identity, case in cases.items():
        exact(case, ("criterion_sha256", "environment", "test_id", "expected_result_sha256",
                     "producer", "reviewer", "scope_review_sha256"), "invalid case allocation")
        require(case["criterion_sha256"] == sha256_object(rows[identity])
                and case["environment"] in ENVIRONMENTS and identifier(case["test_id"])
                and pin(case["expected_result_sha256"]) and pin(case["scope_review_sha256"]),
                "case allocation differs from worklist or lacks pins")
        for field in ("producer", "reviewer"):
            actor = case[field]
            exact(actor, ("identity", "organization", "key_sha256"), "invalid actor allocation")
            require(identifier(actor["identity"]) and identifier(actor["organization"])
                    and pin(actor["key_sha256"]), "invalid actor identity")
        a, b = case["producer"], case["reviewer"]
        require(all(a[key] != b[key] for key in ("identity", "organization", "key_sha256")),
                "producer and reviewer must be separately allocated")
    require(type(artifacts) is dict and len(artifacts) <= len(cases)*(MAX_ARTIFACTS_PER_CASE+1)
            and all(pin(key) and type(raw) is bytes and 0 < len(raw) <= MAX_RECORD
                    for key, raw in artifacts.items()), "invalid artifact inventory")
    require(sum(len(raw) for raw in artifacts.values()) <= MAX_TOTAL_BYTES, "artifact budget exceeded")
    require(all(sha256_bytes(raw) == key for key, raw in artifacts.items()), "artifact fingerprint mismatch")
    require(type(public_keys) is dict and len(public_keys) <= 2*len(cases)
            and all(pin(key) and type(raw) is bytes and 0 < len(raw) <= 16384
                    and sha256_bytes(raw) == key for key, raw in public_keys.items()),
            "invalid external key inventory")
    require(isinstance(submissions, list) and len(submissions) <= len(cases), "invalid submission inventory")
    seen, dispositions, used_artifacts = set(), {}, set()
    for entry in submissions:
        exact(entry, ("producer_record", "producer_signature", "review_record", "review_signature"),
              "invalid signed submission")
        record = entry["producer_record"]
        exact(record, ("schema", "campaign_sha256", "case_id", "source_commit",
                       "configuration_sha256", "criterion_sha256", "environment", "test_id",
                       "producer", "expected_result_sha256", "raw_sha256", "source_result",
                       "deviation"), "invalid producer record")
        identity = record["case_id"]
        require(identifier(identity) and identity in cases and identity not in seen,
                "unexpected or duplicate case submission")
        seen.add(identity)
        case = cases[identity]
        require(record["schema"] == "zarc.qualification-observation/1"
                and record["campaign_sha256"] == expected_campaign_sha256
                and all(record[key] == campaign[key] for key in ("source_commit", "configuration_sha256"))
                and all(record[key] == case[key] for key in ("criterion_sha256", "environment", "test_id",
                                                           "producer", "expected_result_sha256")),
                "observation scope mismatch")
        require(record["source_result"] in VERDICTS and isinstance(record["deviation"], str)
                and len(record["deviation"]) <= 4096
                and (record["source_result"] == "PASS" or bool(record["deviation"].strip())),
                "invalid source result or missing deviation")
        raw = record["raw_sha256"]
        require(isinstance(raw, list) and 1 <= len(raw) <= MAX_ARTIFACTS_PER_CASE
                and all(pin(key) and key in artifacts for key in raw)
                and len(set(raw)) == len(raw) and case["expected_result_sha256"] in artifacts,
                "missing or duplicate observation or expected-result bytes")
        used_artifacts.update(raw)
        used_artifacts.add(case["expected_result_sha256"])
        data = canonical_bytes(record)
        producer_key = case["producer"]["key_sha256"]
        require(producer_key in public_keys and type(entry["producer_signature"]) is bytes,
                "missing producer key or signature")
        verify_detached(data, entry["producer_signature"], public_keys[producer_key], producer_key)
        review = entry["review_record"]
        exact(review, ("schema", "campaign_sha256", "case_id", "producer_record_sha256",
                       "reviewer", "decision", "finding"), "invalid reviewer record")
        require(review["schema"] == "zarc.qualification-review-observation/1"
                and review["campaign_sha256"] == expected_campaign_sha256 and review["case_id"] == identity
                and review["producer_record_sha256"] == sha256_bytes(data)
                and review["reviewer"] == case["reviewer"] and review["decision"] in DECISIONS
                and isinstance(review["finding"], str) and 1 <= len(review["finding"].strip()) <= 4096,
                "review record does not bind observation")
        reviewer_key = case["reviewer"]["key_sha256"]
        require(reviewer_key in public_keys and type(entry["review_signature"]) is bytes,
                "missing reviewer key or signature")
        verify_detached(canonical_bytes(review), entry["review_signature"], public_keys[reviewer_key], reviewer_key)
        # Even concurrence with a failed test cannot produce a positive state.
        state = ("REVIEW_INPUT_CONSISTENT" if record["source_result"] == "PASS"
                 and review["decision"] == "CONCUR" and not record["deviation"].strip() else "HOLD")
        dispositions[identity] = {"state": state, "source_result": record["source_result"],
                                  "review_decision": review["decision"], "finding": review["finding"],
                                  "deviation": record["deviation"], "environment": record["environment"],
                                  "producer_record_sha256": sha256_bytes(data),
                                  "review_record_sha256": sha256_object(review),
                                  "raw_sha256": list(raw), "signature_verification": "PASS"}
    require(set(artifacts) == used_artifacts, "unreferenced artifact bytes")
    report_rows = []
    for identity, row in rows.items():
        result = dispositions.get(identity, {"state": "MISSING" if identity in cases else "OTHER_SCOPE_OPEN"})
        report_rows.append({"id": identity, "parent_id": row["parent_id"], "scope": row["scope"],
                            "criterion_sha256": sha256_object(row), **result, "acceptance": "NOT RUN"})
    counts = {state: sum(row["state"] == state for row in report_rows)
              for state in ("REVIEW_INPUT_CONSISTENT", "HOLD", "MISSING", "OTHER_SCOPE_OPEN")}
    report = {"schema": "zarc.qualification-review-input-report/1",
              "campaign_sha256": expected_campaign_sha256, "worklist_sha256": expected_worklist_sha256,
              "counts": counts, "rows": report_rows,
              "selected_input_result": "HOLD" if counts["HOLD"] or counts["MISSING"] else "REVIEW_REQUIRED",
              "declared_independence": "DISTINCT_ALLOCATED_KEYS_AND_ORGANIZATIONS",
              "actual_independence": "NOT VERIFIED", "measurement_authenticity": "NOT VERIFIED",
              "qualification_authority": False, "acceptance": "NOT RUN"}
    return {**report, "report_sha256": sha256_object(report)}
