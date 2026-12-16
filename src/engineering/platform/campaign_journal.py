"""Persist and replay digest-pinned synthetic campaign checkpoints, not firmware."""
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from .coordinated_update import CoordinatedUpdate
from .oci_layout import json_object
from .signed_campaign import run_campaign

MAX_CHECKPOINT = 256 * 1024


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _plan(nodes, order, compatibility):
    plan = CoordinatedUpdate(nodes, order, compatibility)
    return _sha(_encode({"nodes": [{"id": n.identity, "current": n.current, "target": n.target,
                                    "dependencies": sorted(n.dependencies)} for n in (plan.nodes[i] for i in order)],
                         "order": list(order), "compatibility": [{"edge": list(edge), "pairs": sorted(pairs)}
                         for edge, pairs in sorted(plan.compatibility.items())]}))


def checkpoint_campaign(nodes, order, compatibility, images, trusted_keys, steps, *, recovery_authorized=False):
    result = run_campaign(nodes, order, compatibility, images, trusted_keys, steps,
                          recovery_authorized=recovery_authorized)
    raw = _encode({"schema": "zarc.synthetic-campaign-checkpoint.v1",
                   "plan_sha256": _plan(nodes, order, compatibility), "steps": result["report"]["steps"],
                   "report_sha256": result["sha256"]})
    if len(raw) > MAX_CHECKPOINT:
        raise ValueError("checkpoint budget exceeded")
    return raw, _sha(raw), result


def write_checkpoint(path, raw):
    """Atomically replace a caller-owned checkpoint in a trusted local directory."""
    if not isinstance(raw, bytes) or not 1 <= len(raw) <= MAX_CHECKPOINT:
        raise ValueError("invalid checkpoint size")
    path = Path(path)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        if os.name == "posix":
            try:
                descriptor = os.open(path.parent, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
                try:
                    os.fsync(descriptor)
                finally:
                    os.close(descriptor)
            except (PermissionError, OSError):
                pass  # Directory fsync is not supported on all platforms
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return _sha(raw)


def resume_campaign(path, expected_checkpoint_sha256, nodes, order, compatibility, images, trusted_keys, more_steps,
                    *, recovery_authorized=False):
    """Require an independently retained digest; reverify all inputs and replay prior steps."""
    if not isinstance(expected_checkpoint_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_checkpoint_sha256):
        raise ValueError("invalid trusted checkpoint fingerprint")
    target = Path(path)
    # A missing, replaced-by-symlink or non-regular checkpoint is refused as an
    # artifact refusal, never reported as an untyped operating-system error.
    if target.is_symlink() or not target.is_file():
        raise ValueError("checkpoint artifact unavailable or not a regular file")
    with target.open("rb") as stream:
        raw = stream.read(MAX_CHECKPOINT + 1)
    if not 1 <= len(raw) <= MAX_CHECKPOINT or _sha(raw) != expected_checkpoint_sha256:
        raise ValueError("checkpoint fingerprint or size mismatch")
    saved = json_object(raw)
    if set(saved) != {"schema", "plan_sha256", "steps", "report_sha256"} or saved["schema"] != "zarc.synthetic-campaign-checkpoint.v1":
        raise ValueError("unsupported checkpoint")
    if saved["plan_sha256"] != _plan(nodes, order, compatibility):
        raise ValueError("checkpoint plan mismatch")
    if not isinstance(saved["steps"], list) or not isinstance(more_steps, tuple) or not more_steps:
        raise ValueError("invalid checkpoint or continuation steps")
    old_steps = tuple(saved["steps"])
    if not 1 <= len(old_steps) < 256 or len(old_steps) + len(more_steps) > 256:
        raise ValueError("continuation step budget exceeded")
    previous = run_campaign(nodes, order, compatibility, images, trusted_keys, old_steps,
                            recovery_authorized=recovery_authorized)
    if previous["sha256"] != saved["report_sha256"]:
        raise ValueError("checkpoint replay mismatch")
    return checkpoint_campaign(nodes, order, compatibility, images, trusted_keys, old_steps + more_steps,
                               recovery_authorized=recovery_authorized)
