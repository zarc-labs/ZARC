"""Offline update metadata review and isolated activation lifecycle fixture."""
import hashlib
import re

MAX_IMAGE_BYTES = 16 * 1024 * 1024


def review_image(payload, declaration, approved_digest, target, current_revision):
    """Compare against caller-supplied trusted digest; no signature or boot claim."""
    if not isinstance(payload, bytes) or not 1 <= len(payload) <= MAX_IMAGE_BYTES:
        raise ValueError("invalid image size")
    if not isinstance(declaration, dict) or set(declaration) != {"sha256", "target", "revision"}:
        raise ValueError("invalid update declaration")
    if not isinstance(target, str) or not 1 <= len(target) <= 128 or declaration["target"] != target:
        raise ValueError("target mismatch")
    if (type(current_revision) is not int or type(declaration["revision"]) is not int
            or not 0 <= current_revision < declaration["revision"] < 2**31):
        raise ValueError("revision not increasing")
    if not isinstance(approved_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", approved_digest):
        raise ValueError("invalid approved digest")
    actual = hashlib.sha256(payload).hexdigest()
    if declaration["sha256"] != actual or approved_digest != actual:
        raise ValueError("image digest mismatch")
    return {"target": target, "revision": declaration["revision"], "sha256": actual,
            "integrity": "PASS", "authenticity": "NOT RUN", "activation_authority": False}


class VirtualUpdate:
    """In-memory lifecycle model; never executes or writes firmware."""

    def __init__(self, target, revision):
        if not isinstance(target, str) or not 1 <= len(target) <= 128:
            raise ValueError("invalid target")
        if type(revision) is not int or not 0 <= revision < 2**31:
            raise ValueError("invalid revision")
        self.target = target
        self.revision = revision
        self.pending = None
        self.state = "idle"

    def stage(self, payload, declaration, approved_digest):
        if self.state != "idle":
            raise ValueError("update already pending")
        self.pending = review_image(payload, declaration, approved_digest, self.target, self.revision)
        self.state = "staged"
        return dict(self.pending)

    def trial(self):
        if self.state != "staged":
            raise ValueError("no staged update")
        self.state = "trial"

    def finish(self, healthy):
        if self.state != "trial" or type(healthy) is not bool:
            raise ValueError("invalid trial outcome")
        if healthy:
            self.revision = self.pending["revision"]
        result = {"active_revision": self.revision, "outcome": "committed" if healthy else "rolled back",
                  "scope": "virtual lifecycle only", "secure_boot": "NOT RUN", "acceptance": "NOT RUN"}
        self.pending = None
        self.state = "idle"
        return result

    def interrupt(self):
        if self.state not in ("staged", "trial"):
            raise ValueError("no pending update")
        self.pending = None
        self.state = "idle"
        return {"active_revision": self.revision, "outcome": "interrupted", "scope": "virtual lifecycle only"}
