# SPDX-License-Identifier: Apache-2.0
"""Declared silicon-family reference ports and per-release support matrix.

The declaration names the declared families and registers each reference
port with its exact board, revision, toolchain, profile and conformance
verdict. The support matrix is generated only from admitted, digest-pinned
evidence; stale or unsupported entries are blocked from publication. The
matrix grants no publication authority and no acceptance.
"""
import re

DECLARATION_SCHEMA = "zarc.reference-port-declaration/1"
MATRIX_SCHEMA = "zarc.support-matrix/1"
CONFORMANCE = ("PASS", "FAIL", "NOT RUN")
MAX_PORTS = 256
MAX_FAMILIES = 64
PIN = re.compile(r"[0-9a-f]{64}")


class ReferencePortError(ValueError):
    """Invalid reference port declaration or matrix input."""


def _pin(value):
    return isinstance(value, str) and PIN.fullmatch(value) is not None


def _name(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+/-]{0,63}", value) is not None


def _port_key(port):
    return (port["family"], port["board"], port["board_revision"],
            port["toolchain"], port["toolchain_version"], port["profile"])


def validate_declaration(declaration):
    """Validate the declared family list and reference port inventory."""
    if not isinstance(declaration, dict) or set(declaration) != {"schema", "families", "ports"}:
        raise ReferencePortError("invalid declaration fields")
    if declaration["schema"] != DECLARATION_SCHEMA:
        raise ReferencePortError("unsupported declaration schema")
    families = declaration["families"]
    if not isinstance(families, list) or not 1 <= len(families) <= MAX_FAMILIES \
            or not all(_name(family) for family in families) \
            or len(set(families)) != len(families):
        raise ReferencePortError("invalid declared family list")
    ports = declaration["ports"]
    if not isinstance(ports, list) or not 1 <= len(ports) <= MAX_PORTS:
        raise ReferencePortError("invalid port inventory")
    seen = set()
    for port in ports:
        if not isinstance(port, dict) or set(port) != {
                "schema", "family", "board", "board_revision", "toolchain",
                "toolchain_version", "profile", "conformance", "evidence_sha256"}:
            raise ReferencePortError("invalid port fields")
        if port["schema"] != "zarc.reference-port/1":
            raise ReferencePortError("unsupported port schema")
        if not all(_name(port[field]) for field in
                   ("family", "board", "board_revision", "toolchain", "toolchain_version", "profile")):
            raise ReferencePortError("invalid port identity")
        if port["conformance"] not in CONFORMANCE:
            raise ReferencePortError("invalid conformance verdict")
        if port["conformance"] == "PASS" and not _pin(port["evidence_sha256"]):
            raise ReferencePortError("passing conformance requires an evidence pin")
        if port["conformance"] != "PASS" and port["evidence_sha256"] is not None:
            raise ReferencePortError("unpassed conformance cannot cite evidence")
        key = _port_key(port)
        if key in seen:
            raise ReferencePortError("duplicate reference port identity")
        seen.add(key)
    return declaration


def generate_support_matrix(declaration, *, release, current_evidence):
    """Generate the per-release matrix from admitted digest-pinned evidence.

    ``current_evidence`` maps each port identity key to the evidence digest
    that is current for this release. A port is admitted only when its family
    is declared, its conformance is PASS and its evidence digest matches the
    current authoritative evidence; every other port is blocked with a reason.
    """
    validate_declaration(declaration)
    if not _name(release):
        raise ReferencePortError("invalid release identity")
    if not isinstance(current_evidence, dict):
        raise ReferencePortError("invalid current evidence inventory")
    entries, blocked = [], []
    for port in declaration["ports"]:
        key = _port_key(port)
        entry = {"family": port["family"], "board": port["board"],
                 "board_revision": port["board_revision"], "toolchain": port["toolchain"],
                 "toolchain_version": port["toolchain_version"], "profile": port["profile"],
                 "conformance": port["conformance"], "evidence_sha256": port["evidence_sha256"]}
        if port["family"] not in declaration["families"]:
            blocked.append({**entry, "reason": "UNSUPPORTED_FAMILY"})
        elif port["conformance"] != "PASS":
            blocked.append({**entry, "reason": "CONFORMANCE_NOT_PASSED"})
        elif current_evidence.get(key) != port["evidence_sha256"]:
            blocked.append({**entry, "reason": "STALE_EVIDENCE"})
        else:
            entries.append(entry)
    return {"schema": MATRIX_SCHEMA, "release": release,
            "families": list(declaration["families"]),
            "entries": entries, "blocked": blocked,
            "publication_authority": False, "acceptance": "NOT RUN",
            "limitations": ["Generated from caller-supplied digest-pinned evidence only; "
                            "the evidence producer is not re-verified here.",
                            "Physical port conformance and independent qualification "
                            "remain separate obligations."]}
