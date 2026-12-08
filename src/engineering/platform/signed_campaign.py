"""Offline signed-image preflight and synthetic coordinated activation."""
import hashlib
import json
from .coordinated_update import CoordinatedUpdate
from .signed_update_review import verify_signed_update
from .update_review import MAX_IMAGE_BYTES


def run_campaign(nodes, order, compatibility, images, trusted_keys, steps, *, recovery_authorized=False):
    """All images must pass preflight before any virtual activation; no device I/O."""
    campaign = CoordinatedUpdate(nodes, order, compatibility)
    identities = set(campaign.nodes)
    if not isinstance(images, dict) or set(images) != identities:
        raise ValueError("image allocation mismatch")
    if not isinstance(trusted_keys, dict) or set(trusted_keys) != identities:
        raise ValueError("trusted key allocation mismatch")
    if not isinstance(steps, tuple) or not 1 <= len(steps) <= 256:
        raise ValueError("invalid campaign steps")
    total = 0
    evidence = {}
    for identity in order:
        item = images[identity]
        if not isinstance(item, tuple) or len(item) != 3 or not isinstance(item[0], bytes):
            raise ValueError("invalid image tuple")
        total += len(item[0])
        if total > MAX_IMAGE_BYTES:
            raise ValueError("campaign image budget exceeded")
        node = campaign.nodes[identity]
        review = verify_signed_update(*item, trusted_keys[identity], target=identity, current_revision=node.current)
        if review["revision"] != node.target:
            raise ValueError("signed revision differs from planned target")
        evidence[identity] = review
    for step in steps:
        if not isinstance(step, dict) or set(step) != {"node", "outcome"}:
            raise ValueError("invalid campaign step")
        identity, outcome = step["node"], step["outcome"]
        if outcome == "virtual recovery":
            before = campaign.observe()["versions"]
            result = campaign.rollback_last(identity, recovery_authorized=recovery_authorized)
            expected = dict(before)
            expected[identity] = campaign.nodes[identity].current
            if result["versions"] != expected:
                raise RuntimeError("virtual recovery invariant violated")
            continue
        if identity != campaign.observe()["next_node"] or identity is None:
            raise ValueError("unexpected campaign node")
        if outcome == "resume":
            campaign.resume()
            continue
        if outcome not in ("offline", "interrupted", "unhealthy", "healthy"):
            raise ValueError("unsupported synthetic outcome")
        before = campaign.observe()["versions"]
        result = campaign.advance(identity, available=outcome != "offline", healthy=outcome == "healthy",
                                  interrupted=outcome == "interrupted")
        expected = dict(before)
        if outcome == "healthy":
            expected[identity] = campaign.nodes[identity].target
        if result["versions"] != expected:
            raise RuntimeError("virtual rollback or activation invariant violated")
    result = campaign.observe()
    report = {"schema": "zarc.signed-campaign.v1", "preflight": evidence, "steps": [dict(s) for s in steps],
              "result": result, "virtual_revision_invariant": "PASS", "trust_provisioning": "NOT RUN",
              "durable_rollback": "NOT RUN", "acceptance": "NOT RUN"}
    return {"report": report, "sha256": hashlib.sha256(json.dumps(report, sort_keys=True, separators=(",", ":")).encode()).hexdigest()}
