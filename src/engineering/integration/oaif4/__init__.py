# SPDX-License-Identifier: Apache-2.0
"""OAIF release-pinned, provider-free declaration and typed value consumer.

This is not a runtime adapter or authorization to switch legacy product contracts.
The imported semantic model is the unmodified upstream implementation at the
recorded release commit; JSON authority and source bytes are checked before use.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

_HOME = Path(__file__).resolve().parent
_PREFIX = "collection/dialect4/"
_SCOPE = "OFFLINE_DECLARATION_AND_VALUE_ONLY"


class Refusal(ValueError):
    """Input or release authority was not admitted."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise Refusal(message)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _authority() -> dict:
    try:
        authority = json.loads((_HOME / "authority.json").read_text(encoding="utf-8"))
        for local, source in (
            ("model.py", _PREFIX + "model.py"),
            ("schema.json", _PREFIX + "schema.json"),
            ("syntax-classes.json", _PREFIX + "syntax-classes.json"),
            ("UPSTREAM-NOTICE.txt", "NOTICE"),
        ):
            data = (_HOME / local).read_bytes()
            row = authority["files"][source]
            _need(len(data) == row["bytes"] and _sha(data) == row["sha256"],
                  "OAIF release authority digest mismatch: " + local)
        schema = json.loads((_HOME / "schema.json").read_text(encoding="utf-8"))
        _need(schema["properties"]["format"]["const"] == authority["format"],
              "OAIF format authority mismatch")
        return authority
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as error:
        raise Refusal("OAIF release authority not available") from error


def authority() -> dict:
    """Return a fresh verified copy of the exact source pin and local limits."""
    return _authority()


def read_bounded(path: Path) -> bytes:
    limit = _authority()["limits"]["source_bytes"]
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    _need(0 < len(data) <= limit, "JSON source byte limit")
    return data


def _strict_json(data: bytes, limits: dict) -> Any:
    """Cross-language local ingestion subset: JSON scalars, safe integer tokens,
    no duplicates, invalid UTF-8/Unicode, floating tokens or oversized trees.
    These are consumer ingress limits; the upstream value semantics are not changed.
    """
    _need(type(data) is bytes and 0 < len(data) <= limits["source_bytes"],
          "JSON source byte limit")
    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeDecodeError as error:
        raise Refusal("JSON source is not UTF-8") from error
    _need(not text.startswith("\ufeff"), "JSON BOM refused")
    # Count nesting before the host decoder allocates a recursive parse tree.
    level = 0
    in_string = escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in "[{":
            level += 1
            _need(level <= limits["json_depth"], "JSON nesting limit")
        elif char in "]}":
            level -= 1
    def pairs(items):
        result = {}
        for key, value in items:
            _need(key not in result, "duplicate JSON member")
            result[key] = value
        return result
    def integer(token):
        _need(len(token) <= 17, "JSON integer outside exact range")
        result = int(token)
        _need(abs(result) <= (1 << 53) - 1, "JSON integer outside exact range")
        return result
    def unsupported(_token):
        raise Refusal("non-integer JSON number refused; use exact numeric strings")
    try:
        result = json.loads(text, object_pairs_hook=pairs, parse_int=integer,
                            parse_float=unsupported, parse_constant=unsupported)
    except (json.JSONDecodeError, RecursionError) as error:
        raise Refusal("invalid JSON source") from error
    pending = [result]
    count = 0
    while pending:
        value = pending.pop()
        count += 1
        _need(count <= limits["json_nodes"], "JSON node limit")
        if type(value) is str:
            try:
                value.encode("utf-8", errors="strict")
            except UnicodeEncodeError as error:
                raise Refusal("invalid Unicode scalar") from error
        elif type(value) is dict:
            pending.extend(value.keys())
            pending.extend(value.values())
        elif type(value) is list:
            pending.extend(value)
    return result


def roles(member: dict) -> dict[str, str]:
    kind = member["interaction"]
    if kind in ("observation", "notification"):
        result = {"value": member["value"]}
    elif kind == "sample_series":
        result = {"value": member["sample"]}
    elif kind == "calculation":
        result = {key: member[key] for key in ("request", "result")}
    elif kind == "local_action":
        result = {key: member[key] for key in ("goal", "feedback", "result")}
    else:
        raise Refusal("unsupported interaction")
    result.update(("error:" + key, typ) for key, typ in member.get("errors", {}).items())
    return result


class ConsumerContract:
    """Validated, immutable-by-copy release-dialect contract, never a provider."""

    def __init__(self, source: bytes, *, source_sha256: str | None = None):
        pin = _authority()
        if source_sha256 is not None:
            _need(type(source) is bytes and _sha(source) == source_sha256,
                  "contract source digest mismatch")
        # No unverified sibling checkout or remote source is imported.
        from . import model
        try:
            declaration = _strict_json(source, pin["limits"])
            self._contract = model.Contract(declaration)
            self._document = self._contract.declaration()
            self._canonical = model.canonical(self._document).encode("utf-8")
        except model.ModelError as error:
            raise Refusal(str(error)) from error
        self._source_sha256 = _sha(source)
        self._digest = _sha(self._canonical)
        self._pin = pin

    @property
    def declaration_sha256(self) -> str:
        return self._digest

    def canonical_bytes(self) -> bytes:
        return self._canonical

    def declaration(self) -> dict:
        return self._contract.declaration()

    def inspect(self) -> dict:
        return {
            "status": "ACCEPTED", "scope": _SCOPE, "format": self._pin["format"],
            "release": self._pin["release"], "oaif_commit": self._pin["source_commit"],
            "identity": self._document["identity"], "revision": self._document["revision"],
            "source_sha256": self._source_sha256, "declaration_sha256": self._digest,
            "interactions": {name: {"kind": member["interaction"],
                                     "availability": member["availability"],
                                     "roles": roles(member)}
                             for name, member in self._document["interactions"].items()},
            "consumer_cutover": "NOT_AUTHORIZED", "qualification": "NOT_RUN",
        }

    def admit(self, interaction: str, role: str, source: bytes, *,
              declaration_sha256: str) -> dict:
        _need(declaration_sha256 == self._digest, "declaration digest mismatch")
        member = self._document["interactions"].get(interaction)
        _need(member is not None, "unknown interaction")
        typed_roles = roles(member)
        _need(role in typed_roles, "unknown interaction role")
        from . import model
        value = _strict_json(source, self._pin["limits"])
        try:
            self._contract.value(typed_roles[role], value)
        except model.ModelError as error:
            raise Refusal(str(error)) from error
        canonical = model.canonical(value).encode("utf-8")
        return {"status": "ACCEPTED", "scope": _SCOPE, "format": self._pin["format"],
                "identity": self._document["identity"], "revision": self._document["revision"],
                "declaration_sha256": self._digest, "interaction": interaction, "role": role,
                "type": typed_roles[role], "value": value, "value_sha256": _sha(canonical),
                "consumer_cutover": "NOT_AUTHORIZED", "qualification": "NOT_RUN"}


def verify_source_tree(root: Path) -> dict[str, ConsumerContract]:
    """Fail closed on any release file mismatch; validate all pinned declarations.
    Git commit/byte pins are local trust anchors, not proof of upstream authenticity.
    """
    pin = _authority()
    for path, row in pin["files"].items():
        with (root / path).open("rb") as stream:
            data = stream.read(row["bytes"] + 1)
        _need(len(data) == row["bytes"] and _sha(data) == row["sha256"],
              "OAIF source digest mismatch: " + path)
    result = {}
    for path in pin["declarations"]:
        contract = ConsumerContract((root / path).read_bytes(),
                                    source_sha256=pin["files"][path]["sha256"])
        name = contract.declaration()["identity"]
        _need(name not in result, "duplicate declaration identity")
        result[name] = contract
    return result


def verify_corpus(contracts: dict[str, ConsumerContract], source: bytes) -> dict:
    """Replay generated upstream cases; require both verdicts for every typed role."""
    pin = _authority()
    _need(0 < len(source) <= pin["limits"]["source_bytes"] and source.endswith(b"\n"),
          "incomplete or oversized corpus")
    expected = {(name, member, role, typ, verdict)
                for name, contract in contracts.items()
                for member, decl in contract.declaration()["interactions"].items()
                for role, typ in roles(decl).items() for verdict in ("accept", "reject")}
    seen = set()
    for line in source[:-1].split(b"\n"):
        case = _strict_json(line, pin["limits"])
        _need(type(case) is dict, "malformed corpus case")
        common = {"format", "contract", "revision", "declaration_sha256",
                  "interaction", "role", "type", "expected", "value"}
        verdict = case.get("expected")
        _need(verdict in ("accept", "reject") and
              set(case) == common | ({"error"} if verdict == "reject" else set()),
              "malformed corpus case fields")
        _need(case["format"] == "oaif.conformance-corpus/" + pin["format"].split("/", 1)[1],
              "corpus format mismatch")
        key = (case["contract"], case["interaction"], case["role"], case["type"], verdict)
        _need(all(type(item) is str for item in key) and key in expected and key not in seen,
              "unknown or duplicate corpus role")
        contract = contracts[case["contract"]]
        _need(case["revision"] == contract.declaration()["revision"] and
              case["declaration_sha256"] == contract.declaration_sha256,
              "corpus declaration identity mismatch")
        _need(verdict != "reject" or (type(case["error"]) is str and bool(case["error"])),
              "missing rejection diagnostic")
        try:
            payload = json.dumps(case["value"], ensure_ascii=False, allow_nan=False).encode("utf-8")
            contract.admit(case["interaction"], case["role"], payload,
                           declaration_sha256=case["declaration_sha256"])
            accepted = True
        except Refusal:
            accepted = False
        _need(accepted == (verdict == "accept"), "corpus verdict mismatch")
        seen.add(key)
    _need(seen == expected, "corpus coverage incomplete")
    return {"status": "PASS", "scope": _SCOPE, "declarations": len(contracts),
            "cases": len(seen), "consumer_cutover": "NOT_AUTHORIZED", "qualification": "NOT_RUN"}
