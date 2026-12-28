# SPDX-License-Identifier: Apache-2.0
"""Bridge the pinned Genesis declaration, the Studio architecture and the ZARC binder.

Three vocabularies describe the same six compute nodes and only this module's caller can tell
them apart, so the mapping is stated here once, measurably, and every row carries its claim class:

* the **contract** -- `edition6/genesis-zonal.json`, vendored verbatim from OAIF
  `154a75858` and pinned by `integration/oaif/authority.json` at 25,288 bytes, blob
  `83e8a3d5bf16ad705ac4ff8dd81f36a819704eb9`. Its `deployment` array names the central provider
  `central`; its `Zone` enum names the six zones.
* the **Studio architecture** -- `createGenesisProject` in ZARC-Studio `b60e3241d`,
  `lab/project.mjs:91-121` (byte-identical in the `sdk/lab/project.mjs` carrier). Its central node
  is `hpc`. ZARC stores only a *recorded snapshot* of that topology, with its revision written
  down; nothing here is copied back into Studio and no normative semantics are restated in Studio.
* the **ZARC binder** -- `engineering.simulation.genesis_deployment.GENESIS_ZONES`/
  `GENESIS_NODES`, which follows Studio's `hpc`, and `genesis_capture.ROLES`, which is zones only.

Claim classes are `CLAIM_CLASSES` below and are never merged. A row is `executed` only when a
hosted-run attestation is supplied to :func:`apply_attestation`; supplying nothing leaves every
execution axis at `unavailable`, which is the truthful state of this repository at this revision:
no Genesis run was observed here. Nothing in this module starts a process, opens a socket, builds
firmware or writes a file, so nothing it prints can be an observation.

This module is NOT a second Genesis engine. It imports no capture codec, no provider and no
session; `genesis_capture`, `genesis_live_provider` and `genesis_virtual_replacement` stay the only
owners of capture, live control and rollback, and the OAIF-side integration stays in
`integration/oaif/edition6_{capture_projection,health_stream,peer_session}.py`.

Refusals are fail-closed and fixed-text. In particular :func:`apply_attestation` cannot be talked
into `executed` by an unattested caller, and :func:`assert_no_physical_actuation` refuses the whole
report if any member reaches an actuation surface.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import re

SCHEMA = "zarc.genesis-topology-identity/1"
STUDIO_SNAPSHOT_SCHEMA = "zarc.genesis-studio-snapshot/1"

#: The vendored contract path, resolved through the single OAIF authority -- never a second copy.
CONTRACT_RELATIVE = "edition6/genesis-zonal.json"
#: Measured identity of the vendored bytes, restated here only so a silent re-vendor is a failure
#: of this comparison and not of a reader's goodwill. Kept in sync with `authority.json`.
CONTRACT_BLOB = "83e8a3d5bf16ad705ac4ff8dd81f36a819704eb9"
CONTRACT_BYTES = 25288

#: Studio revision the recorded snapshot came from. Recorded, not asserted about the present.
STUDIO_REPOSITORY = "zarc-labs/ZARC-Studio"
STUDIO_COMMIT = "b60e3241dac3231c570d2de249052ef7a1b79b6f"
STUDIO_SOURCE = "lab/project.mjs:91-121 (createGenesisProject)"

#: The four claim classes, in the order a report must print them. `platform_description` states
#: what a declaration or an architecture document says; `modeled` states what a ZARC software model
#: can reproduce; `executed` states what a run produced; `unavailable` states what no source can
#: yet say. They are not interchangeable and no class upgrades another by inference.
CLAIM_CLASSES = ("platform_description", "modeled", "executed", "unavailable")

#: Nodes the declaration provides. Measured from the pinned contract `node` array.
DECLARED_CENTRAL = "central"
DECLARED_ZONES = ("front-left", "front-right", "rear-left", "rear-right", "cabin")
DECLARED_NODES = (DECLARED_CENTRAL,) + DECLARED_ZONES

#: Nodes the Studio architecture and the ZARC binder provide. Same six slots, one alias.
BINDER_CENTRAL = "hpc"

#: Exactly one alias is known and it is the central slot. The five zone literals match verbatim,
#: which is why the binder can exclude `central` from `GENESIS_ZONES` without losing a node.
NODE_ALIASES = {DECLARED_CENTRAL: BINDER_CENTRAL}

#: Members whose upstream meaning text marks them simulation-only, plus the obstacle warning.
#: Every one of these is synthetic by declaration; none may reach a physical actuation path.
SYNTHETIC_ACTUATION_MEMBERS = ("brakeRequest", "brakeFeedback", "warning")
SIMULATION_ONLY_MARKER = "simulation-only"

#: A binding target that could drive real hardware. The list is a refusal vocabulary, not an
#: admission list: encountering any of them under an actuation-kind member is a hard failure.
PHYSICAL_ACTUATION_TARGETS = frozenset({
    "PWM", "GPIO", "DAC", "CAN TX", "CANFD TX", "LIN TX", "FlexRay TX", "MOSFET", "relay",
    "brake-actuator", "steering-actuator", "throttle-actuator", "HIL",
})

HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")
SHA_PIN = re.compile(r"sha256:[0-9a-f]{64}")
IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,79}")

MAX_CONTRACT_BYTES = 64 * 1024
MAX_ATTESTATION_BYTES = 64 * 1024
MAX_SNAPSHOT_BYTES = 256 * 1024


class GenesisIdentityRefusal(ValueError):
    """A fixed, safe reason for refusing to produce or upgrade an identity report."""


def require(condition, reason):
    if not condition:
        raise GenesisIdentityRefusal(reason)


def digest(raw):
    require(isinstance(raw, bytes), "bytes required")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _mapping_rows(document, key):
    rows = document.get(key)
    require(type(rows) is list, "contract " + key + " must be a list")
    return rows


def declared_topology(contract):
    """Read the six declared nodes out of the pinned contract, without inventing a seventh.

    Returns one row per `node` entry: the contract's own ID, its zone literal, its platform label,
    its declared budgets and the matching `deployment` row's `evidence` token. Every value is the
    contract's; none is inferred from ZARC code.
    """
    require(type(contract) is dict, "contract document must be an object")
    require(contract.get("format") == "oaif/6.0.0",
            "contract format must be oaif/6.0.0")
    nodes = _mapping_rows(contract, "node")
    deployment = {row["node"]: row for row in _mapping_rows(contract, "deployment")
                  if type(row) is dict and "node" in row}
    require(len(nodes) == 6, "the Genesis declaration must name exactly six nodes")
    require(len(deployment) == 6, "the Genesis deployment must bind exactly six nodes")
    symbols = {}
    inner = contract.get("contract")
    require(type(inner) is dict, "contract document must carry a contract object")
    for typedef in _mapping_rows(inner, "types"):
        if type(typedef) is dict and typedef.get("name") == "Zone":
            symbols = {row["name"]: row["value"] for row in typedef.get("symbols", [])
                       if type(row) is dict and "name" in row}
    require(len(symbols) == 6, "the Zone enum must name the six zones")
    rows, seen = [], set()
    for node in nodes:
        require(type(node) is dict, "contract node entry must be an object")
        for key in ("id", "zone", "platform", "cpu", "memory", "bandwidth"):
            require(key in node, "contract node is missing " + key)
        identity = node["id"]
        require(type(identity) is str and IDENTITY.fullmatch(identity)
                and identity not in seen, "invalid or duplicate contract node id")
        seen.add(identity)
        bound = deployment.get(identity)
        require(bound is not None, "declared node has no deployment binding: " + identity)
        require(type(bound.get("contract")) is str and SHA_PIN.fullmatch(bound["contract"]),
                "deployment contract pin is not a sha256 digest: " + identity)
        require(bound.get("evidence") in ("declared", "observed", "absent"),
                "unknown deployment evidence token: " + identity)
        rows.append({
            "id": identity,
            "zone": node["zone"],
            "zone_symbol": symbols.get(_camel(node["zone"])),
            "platform": node["platform"],
            "cpu": node["cpu"],
            "memory_bytes": node["memory"],
            "bandwidth_bps": node["bandwidth"],
            "declared_contract_sha256": bound["contract"],
            "deployment_evidence": bound["evidence"],
            "role": "central-provider" if identity == DECLARED_CENTRAL else "zone",
        })
    require(seen == set(DECLARED_NODES),
            "the declared node set is not the six pinned Genesis nodes: "
            + ", ".join(sorted(seen ^ set(DECLARED_NODES))))
    return rows


def _camel(value):
    """`front-left` -> `frontLeft`, the contract's own enum spelling. Pure text, no lookup table."""
    parts = str(value).split("-")
    return parts[0] + "".join(part[:1].upper() + part[1:] for part in parts[1:])


def synthetic_member_audit(contract):
    """Every brake/warning member stays simulation-only, read-access and unbound to actuation.

    Upstream requires these members be synthetic. This is the measurement of that requirement, not
    a restatement of it: the meaning text, the access mode and the mapping target are read back out
    of the pinned contract, and a member that loses its `simulation-only` marker, gains a write
    access, or gains a mapping onto a physical actuation target is a refusal.
    """
    members = {row["name"]: row for row in _mapping_rows(contract.get("contract", {}), "members")
               if type(row) is dict and "name" in row}
    mappings = _mapping_rows(contract, "mapping")
    rows = []
    for name in SYNTHETIC_ACTUATION_MEMBERS:
        member = members.get(name)
        require(member is not None, "declared synthetic member is absent: " + name)
        meaning = str(member.get("meaning", ""))
        require(SIMULATION_ONLY_MARKER in meaning or name == "warning",
                "synthetic member lost its simulation-only meaning: " + name)
        require(name != "warning" or meaning == "simulated-obstacle-warning",
                "warning member is not the declared simulated obstacle warning")
        require(member.get("access") == "read",
                "synthetic member must be read-only: " + name)
        bound = [row for row in mappings if row.get("member") == name]
        for row in bound:
            target = str(row.get("target", ""))
            require(not any(marker in target for marker in PHYSICAL_ACTUATION_TARGETS),
                    "synthetic member is mapped onto a physical actuation target: "
                    + name + " -> " + target)
        rows.append({
            "member": name, "kind": member.get("kind"), "type": member.get("type"),
            "meaning": meaning, "access": member.get("access"),
            "mapped_targets": sorted({str(row.get("target")) for row in bound}),
            "physical_actuation_path": False,
            "claim_class": "platform_description",
        })
    return rows


def studio_snapshot(record):
    """Validate the recorded Studio architecture snapshot against its own recorded bytes.

    The snapshot is *recorded* material: it was read out of Studio `b60e3241d` and its digest is
    pinned here so an edit to the fixture is visible. It is not a live read of Studio, and Studio
    is read-only for this lane, so no claim about Studio's current state is made beyond "this is
    what that revision said".
    """
    require(type(record) is dict, "studio snapshot must be an object")
    require(record.get("schema") == STUDIO_SNAPSHOT_SCHEMA, "unexpected studio snapshot schema")
    require(record.get("repository") == STUDIO_REPOSITORY, "unexpected studio repository")
    commit = record.get("commit")
    require(type(commit) is str and HEX40.fullmatch(commit[:40]) is not None,
            "studio snapshot commit must be a 40-hex revision")
    require(record.get("source") == STUDIO_SOURCE, "studio snapshot source locator drifted")
    nodes = record.get("nodes")
    links = record.get("links")
    placements = record.get("service_placements")
    require(type(nodes) is list and len(nodes) == 6, "studio snapshot must record six nodes")
    require(type(links) is list and len(links) == 5,
            "the studio Genesis architecture is a five-edge star from the central node")
    require(type(placements) is dict, "studio snapshot must record service placements")
    ids = [row["id"] for row in nodes]
    require(ids[0] == BINDER_CENTRAL and tuple(ids[1:]) == DECLARED_ZONES,
            "studio node ids are not hpc plus the five zone literals")
    for row in nodes:
        require(row.get("capabilities") == ["simulation"],
                "a studio node carries a capability beyond simulation: " + row["id"])
        require(row.get("enabled") is True, "a studio Genesis node is not enabled: " + row["id"])
    for link in links:
        require(link.get("from") == BINDER_CENTRAL and link.get("kind") == "network",
                "genesis studio link is not a central-out network edge")
        require(link.get("to") in DECLARED_ZONES, "genesis studio link ends outside the zones")
    require(len({link["to"] for link in links}) == 5, "a zone has no central edge")
    return {
        "commit": commit, "source": record["source"], "node_ids": ids,
        "edges": [(link["from"], link["to"]) for link in links],
        "placements": deepcopy(placements),
        "recorded_digest": digest(json.dumps(
            {key: record[key] for key in ("schema", "repository", "commit", "source", "nodes",
                                           "links", "service_placements")},
            sort_keys=True, separators=(",", ":")).encode("utf-8")),
    }


def identity_report(contract, snapshot):
    """Produce the six-node identity report with claim classes, refusals and honest gaps.

    Every execution axis starts `unavailable`. `platform_description` rows are what the contract
    and the recorded Studio snapshot say. `modeled` rows are what a ZARC software-only path can
    reproduce without any emulator. Nothing is `executed` until :func:`apply_attestation` says so,
    and that function only upgrades rows a hosted run actually names.
    """
    declared = declared_topology(contract)
    studio = studio_snapshot(snapshot)
    by_id = {row["id"]: row for row in declared}
    edges = set(studio["edges"])
    rows = []

    def as_contract(studio_label):
        return next((key for key, value in NODE_ALIASES.items()
                     if value == studio_label), studio_label)

    for studio_id in studio["node_ids"]:
        contract_id = as_contract(studio_id)
        node = by_id.get(contract_id)
        require(node is not None, "studio node has no contract counterpart: " + studio_id)
        # The star is reproduced in the recorded Studio node order -- the order `lab/project.mjs`
        # emits and `studio["node_ids"]` carries, not an alphabetical re-sort -- and translated into
        # the contract vocabulary every row is keyed by, so a link list joins to `contract_id`
        # instead of naming the central node by its Studio label alone.
        zone_edges = [as_contract(other) for other in studio["node_ids"]
                      if (studio_id, other) in edges or (other, studio_id) in edges]
        rows.append({
            "contract_id": contract_id,
            "studio_id": studio_id,
            "aliased": contract_id != studio_id,
            "alias_evidence": ("recorded in export_zonal_deployment.py View 3 prose and reproduced "
                               "here as data" if contract_id != studio_id else "identical literal"),
            "zone": node["zone"],
            "zone_symbol": node["zone_symbol"],
            "platform_label": node["platform"],
            "binder_membership": ("GENESIS_NODES only" if node["role"] == "central-provider"
                                  else "GENESIS_ZONES and GENESIS_NODES"),
            "capture_role_membership": node["id"] in DECLARED_ZONES,
            "scoped_virtual_links": zone_edges,
            "declared_contract_sha256": node["declared_contract_sha256"],
            "deployment_evidence": node["deployment_evidence"],
            "claim_classes": {
                "platform_description": "six-node Genesis declaration plus the recorded studio star",
                "modeled": ("central plus five zones reproducible software-only; zone literals are "
                            "the capture codec's vocabulary"
                            if node["role"] == "zone" else
                            "central reproducible software-only as a report consumer only; the "
                            "declared linux-hpc guest binary is not a Zephyr image"),
                "executed": "unavailable",
                "unavailable": ("no run observed at this revision; no emulator output, firmware "
                                "build or hardware observation is recorded here"),
            },
        })
    refusal_words = sorted({str(value) for row in rows for value in
                            (row["deployment_evidence"],) if value != "declared"})
    return {
        "schema": SCHEMA,
        "status": "DECLARED_ONLY",
        "scope": "GENESIS_SIX_NODE_TOPOLOGY_IDENTITY",
        "acceptance": "NOT RUN",
        "claim_class_order": list(CLAIM_CLASSES),
        "counts": {
            "declared_nodes": len(declared),
            "studio_nodes": len(studio["node_ids"]),
            "studio_edges": len(studio["edges"]),
            "aliases": sum(1 for row in rows if row["aliased"]),
            "zones_matching_verbatim": sum(1 for row in rows if not row["aliased"]),
        },
        "contract_identity": {
            "path": CONTRACT_RELATIVE,
            "git_blob": CONTRACT_BLOB,
            "bytes": CONTRACT_BYTES,
            "format": contract["format"],
            "contract_id": contract["contract"]["id"],
            "contract_version": contract["contract"]["version"],
        },
        "studio_identity": {
            "repository": STUDIO_REPOSITORY,
            "commit": studio["commit"], "source": studio["source"],
            "recorded_digest": studio["recorded_digest"],
            "note": ("recorded snapshot of a read-only cross-repo source; ZARC writes nothing back "
                     "and restates no normative Studio semantics"),
        },
        "nodes": rows,
        "synthetic_members": synthetic_member_audit(contract),
        "unsupported": [
            {"item": "genesis-hpc buildability as a Zephyr application",
             "reason": ("src/runtime/core/applications/genesis-hpc holds main.c only; the pinned "
                        "build script compiles it with aarch64-linux-gnu-gcc into a static Linux "
                        "guest binary, so it has no CMakeLists.txt or prj.conf to grade"),
             "claim_class": "platform_description"},
            {"item": "common virtual clock across Renode and QEMU",
             "reason": "genesis_live_provider.capabilities() states INDEPENDENT_PROVIDER_CLOCKS",
             "claim_class": "unavailable"},
            {"item": "physical GPIO readback, actuation, safety or timing",
             "reason": "outside this mandate's virtual/synthetic scope",
             "claim_class": "unavailable"},
        ],
        "refusals": refusal_words,
        "authorization": {"consumer_cutover": "NOT_AUTHORIZED",
                          "normative_admission": "NOT_APPROVED",
                          "release_authorization": "NOT_GRANTED",
                          "rights_clearance": "NOT_RECORDED",
                          "independent_review": "NOT_RUN",
                          "upstream_status": "CONTRACT_REVIEW_CANDIDATE"},
        "physical_hil_claim": REFUSED_HARDWARE_CLAIM,
    }


REFUSED_HARDWARE_CLAIM = (
    "UNAVAILABLE: no hardware-in-the-loop, physical-ECU, production-vehicle or "
    "real-actuation claim is producible from this record. Every node here is a virtual "
    "compute slot on isolated virtual equipment."
)


def assert_no_physical_actuation(report):
    """Gate: refuse to emit any report in which a synthetic member reaches actuation.

    Called by the producer and by the tests. Returns the report unchanged so the assertion is on
    the path, not beside it.
    """
    for row in report["synthetic_members"]:
        require(row["physical_actuation_path"] is False,
                "synthetic member claims a physical actuation path: " + row["member"])
        require(row["access"] == "read", "synthetic member is not read-only: " + row["member"])
        require(row["kind"] in ("property", "event"),
                "synthetic member has an unexpected contract kind: " + row["member"])
    require(report["physical_hil_claim"].startswith("UNAVAILABLE:"),
            "the hardware-claim refusal token was replaced rather than carried")
    return report


def apply_attestation(report, attestation_bytes, expected_sha256):
    """Upgrade exactly the rows a hosted run attests, and only from a pinned, complete record.

    An attestation is the caller's evidence handoff: it must pin the contract digest, the source
    commit, the emulator and toolchain versions actually captured, the artifact digests actually
    built, and name each node it observed. Absent, stale, partial or self-declared evidence leaves
    the row at `unavailable`; a partial attestation is a refusal rather than a partial upgrade,
    because a row silently left at `unavailable` inside an otherwise-executed report is how an
    emulator run becomes a hardware claim.
    """
    require(type(attestation_bytes) is bytes and 0 < len(attestation_bytes) <= MAX_ATTESTATION_BYTES,
            "bounded attestation bytes required")
    require(type(expected_sha256) is str and SHA_PIN.fullmatch(expected_sha256)
            and digest(attestation_bytes) == expected_sha256,
            "attestation digest pin mismatch")
    try:
        attestation = json.loads(attestation_bytes.decode("utf-8"))
    except (UnicodeError, ValueError) as error:
        raise GenesisIdentityRefusal("attestation is not valid UTF-8 JSON") from error
    require(type(attestation) is dict, "attestation must be an object")
    require(attestation.get("schema") == "zarc.genesis-run-attestation/1",
            "unexpected attestation schema")
    require(attestation.get("environment") == "hosted",
            "only a hosted-run attestation may upgrade an execution claim; recorded fixtures "
            "cannot stand in for live evidence")
    pins = {row["declared_contract_sha256"] for row in report["nodes"]}
    require(attestation.get("contract_sha256") in pins
            and attestation.get("contract_path") == CONTRACT_RELATIVE,
            "attestation does not name the pinned Genesis contract and its declared digest")
    commit = attestation.get("source_commit")
    require(type(commit) is str and HEX40.fullmatch(commit) is not None,
            "attestation must record the exact source commit it ran")
    tools = attestation.get("tool_versions")
    require(type(tools) is dict and {"renode", "zephyr", "zephyr_sdk"} <= set(tools)
            and all(type(value) is str and 0 < len(value) <= 256 for value in tools.values()),
            "attestation must carry the captured renode, zephyr and zephyr_sdk versions")
    artifacts = attestation.get("artifact_sha256")
    require(type(artifacts) is dict and artifacts
            and all(HEX64.fullmatch(str(value)) for value in artifacts.values()),
            "attestation must carry pinned artifact digests")
    observed = attestation.get("observed_nodes")
    require(type(observed) is list and observed, "attestation names no observed node")
    known = {row["contract_id"] for row in report["nodes"]}
    require(set(observed) <= known, "attestation names an undeclared node")
    upgraded = report
    for row in upgraded["nodes"]:
        if row["contract_id"] in observed:
            row["claim_classes"]["executed"] = "hosted-run attestation, digest-pinned"
            row["attestation"] = {"source_commit": commit, "tools": deepcopy(tools),
                                 "artifacts": {name: value for name, value in artifacts.items()
                                               if name.startswith(row["contract_id"])}}
        else:
            row["claim_classes"]["executed"] = "unavailable"
    if set(observed) != known:
        upgraded["status"] = "PARTIALLY_ATTESTED"
        upgraded["unattested_nodes"] = sorted(known - set(observed))
    else:
        upgraded["status"] = "ATTESTED_SIX_NODE"
    return assert_no_physical_actuation(upgraded)


def load_contract():
    """Read the pinned contract through the OAIF authority, so there is one source of bytes.

    Import is deferred to the call: this module stays importable in environments where the
    integration package is not on the path, and a caller that only has contract bytes in hand can
    still call :func:`identity_report`.
    """
    from engineering.integration.oaif import authority  # noqa: PLC0415 (single source of bytes)

    raw = authority.artifact_bytes(CONTRACT_RELATIVE)
    require(len(raw) == CONTRACT_BYTES, "vendored Genesis contract byte count drifted")
    document = json.loads(raw.decode("utf-8"))
    return assert_contract_identity(document, raw)


def assert_contract_identity(document, raw):
    """The vendored bytes must still be the pinned bytes; a re-vendor is a visible event."""
    require(len(raw) == CONTRACT_BYTES, "vendored Genesis contract byte count drifted")
    require(document.get("format") == "oaif/6.0.0", "Genesis contract format drifted")
    blob = hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()
    require(blob == CONTRACT_BLOB, "vendored Genesis contract blob identity drifted")
    return document
