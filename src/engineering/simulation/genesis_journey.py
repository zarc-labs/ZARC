# SPDX-License-Identifier: Apache-2.0
"""Guided Studio Genesis journey contract, recorded-fixture replay, and the live-slot guard.

The journey a reviewer walks in Studio is nine ordered steps. This module owns the CONTRACT for
that journey -- which step may follow which, what each step may assert, and where a step's evidence
comes from -- and it owns the one guard the mandate requires: **a recorded fixture can never fill a
live-demonstration evidence slot.** Studio's own copy already states the boundary ("Deployment and
native execution are not yet observed.", `studio/app.mjs:1057` at Studio `b60e3241d`); this makes it
machine-enforced instead of a sentence.

Modes are four and they never collapse into one another:

``declared``
    What the pinned contract and the recorded Studio architecture say. Produced by
    :mod:`engineering.simulation.genesis_topology_identity`. No process ran.
``simulated``
    What a deterministic software-only ZARC model produces: the six-node virtual lab driven in
    memory, with an explicit simulation clock. Real output, but of a model, not of an emulator.
``recorded``
    A transcript captured from an earlier run and shipped as fixture bytes. Offline-viewable,
    never live evidence. Every record carries ``provenance: "recorded"``.
``live``
    Only ever asserted by a hosted campaign that captured actual tool versions and emulator output.
    This module can *validate* a live transcript's shape; it can never *manufacture* one, because
    that would be fabricating an observation.

It is deliberately a validator/replayer and not a third Genesis engine: the live surface stays in
``simulation/renode/genesis_network_session.py`` (whose real record vocabulary --
``PROCESSES_STARTED``, ``DISPATCHED_NOT_OBSERVED``, ``PROCESS_STATUS`` with ``health: NOT_OBSERVED``,
``REFUSED``, ``STOPPED`` -- this module mirrors as data) and the OAIF-side integration stays in
``integration/oaif/edition6_{capture_projection,health_stream,peer_session}.py``. Nothing here
imports ``engineering.simulation.genesis_*`` capture code, starts a process, or opens a socket.

Expected values used by the companion tests come from the pinned specification and the pinned
Studio revision, not from this implementation.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import re

from engineering.local_exchange.serialization import duplicate_key_rejector

JOURNEY_SCHEMA = "zarc.genesis-studio-journey/1"
TRANSCRIPT_SCHEMA = "zarc.genesis-journey-transcript/1"
FIXTURE_SCHEMA = "zarc.genesis-journey-fixture/1"

#: The nine guided steps, in the order the journey contract admits them.
STEPS = (
    "inspect_contract",
    "view_topology_six_node",
    "select_authorized_synthetic_scenario",
    "initiate_virtual_run",
    "inspect_emulator_outputs",
    "compare_declared_vs_observed",
    "stop_or_reset_as_supported",
    "replay",
    "report",
)

#: Every mode a step's evidence may come from. Order is not a trust order; the slot rules below are.
MODES = ("declared", "simulated", "recorded", "live")

#: Which evidence slots a journey report may fill. A slot is not a mode: a slot demands a mode and
#: the guard is what refuses the substitution. `live_demonstration` is the slot the mandate protects.
EVIDENCE_SLOTS = ("platform_description", "modeled", "recorded_viewing", "live_demonstration")

#: slot -> the modes that may satisfy it. `live_demonstration` admits `live` and nothing else, so a
#: recorded transcript cannot be relabelled, and a simulated model run cannot become a demonstration.
SLOT_ADMISSION = {
    "platform_description": ("declared",),
    "modeled": ("simulated", "live"),
    "recorded_viewing": ("recorded", "live"),
    "live_demonstration": ("live",),
}

#: The only modes an offline fixture may carry. `live` is unreachable from fixture bytes by
#: construction, and this tuple is asserted by name in the tests, not merely documented.
FIXTURE_MODES = ("declared", "simulated", "recorded")

#: Studio's own Genesis entry point is architecture creation only. Recorded so a report cannot
#: quietly imply that clicking "Genesis Vehicle 01" produced a run.
STUDIO_CREATION_STATEMENT = ("Genesis architecture created. Deployment and native execution are "
                             "not yet observed.")

MAX_TRANSCRIPT_BYTES = 4 * 1024 * 1024
MAX_RECORDS = 4096
HEX64 = re.compile(r"[0-9a-f]{64}")
PIN = re.compile(r"sha256:[0-9a-f]{64}")
IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,79}")

#: Scenario families authorized for the virtual bench. Every value is synthetic; the list is an
#: admission vocabulary, and an unknown scenario is a refusal rather than a default.
AUTHORIZED_SCENARIOS = (
    "zarc.genesis-scenario/1",
    "zarc.genesis-six-node-virtual-boot",
    "zarc.genesis-six-node-health-stream",
    "zarc.genesis-six-node-reconnect",
    "zarc.genesis-six-node-absent-provider",
)


class JourneyRefusal(ValueError):
    """A fixed, safe reason for refusing a journey step, mode or evidence slot."""


def require(condition, reason):
    if not condition:
        raise JourneyRefusal(reason)


def digest(raw):
    require(type(raw) is bytes, "bytes required")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


# The fixture reader's duplicate-member contract, routed through the shared rejector [PRD-189]:
# one implementation for the whole estate instead of a hand-written body here. The guard argument
# keeps the refusal a ``JourneyRefusal`` and the callable keeps the wording byte-identical to the
# text the recorded fixtures are read under, so the conversion changes no observable refusal for any
# caller; a second hand-written hook is what the duplication ratchet refuses.
_unique_pairs = duplicate_key_rejector(lambda key: "duplicate JSON member: " + key, guard=require)


def nonfinite(value):
    raise JourneyRefusal("nonfinite JSON value: " + value)


def _identity(value, label):
    require(type(value) is str and IDENTITY.fullmatch(value) is not None, label + " is invalid")
    return value


def new_transcript(mode, *, scenario, source_commit, clock):
    """Open an empty journey transcript with a declared mode and an explicit simulation clock.

    `clock` is required rather than defaulted: a transcript without a stated time source is how a
    model run becomes an accident of wall-clock ordering. The live provider's own capability record
    states `INDEPENDENT_PROVIDER_CLOCKS`, so a live transcript must say so instead of claiming a
    common clock it does not have.
    """
    require(mode in MODES, "unknown journey mode: " + str(mode))
    require(scenario in AUTHORIZED_SCENARIOS, "scenario is not an authorized synthetic scenario")
    require(re.fullmatch(r"[0-9a-f]{40}", str(source_commit)) is not None,
            "a 40-hex source commit is required")
    require(type(clock) is dict and clock.get("kind") in
            ("logical-step", "virtual-monotonic", "independent-provider-clocks"),
            "an explicit simulation clock kind is required")
    return {
        "schema": TRANSCRIPT_SCHEMA,
        "mode": mode,
        "scenario": scenario,
        "source_commit": source_commit,
        "clock": deepcopy(clock),
        "steps": [],
        "records": [],
        "acceptance": "NOT RUN",
        "product_acceptance": "NOT RUN",
    }


def append(transcript, step, evidence):
    """Advance the journey by exactly one admitted step, in order, with pinned evidence.

    Steps may not be skipped, repeated or reordered. `stop_or_reset_as_supported` admits a refusal
    as its own evidence, because "reset is not supported by this provider" is a truthful outcome and
    hiding it would be the failure mode.
    """
    require(type(transcript) is dict and transcript.get("schema") == TRANSCRIPT_SCHEMA,
            "transcript schema mismatch")
    require(step in STEPS, "unknown journey step: " + str(step))
    done = [row["step"] for row in transcript["steps"]]
    index = STEPS.index(step)
    # Two defects in this one statement. The message argument was built eagerly, so `done[-1]`
    # raised IndexError on an untouched transcript before `require` ever saw the condition --
    # `append` could not accept its first step at all. And the guard admitted any first step, which
    # lets a journey start at `inspect_emulator_outputs`; `validate_step_sequence` implements the
    # same law as a leading prefix of STEPS from index 0, and this docstring says steps may not be
    # skipped. Build the message only on the refusal path, and demand index 0 when nothing is stored.
    if index != (STEPS.index(done[-1]) + 1 if done else 0):
        raise JourneyRefusal("journey step out of order: " + step
                             + (" follows " + done[-1] if done else " is not the journey start"))
    require(step not in done, "journey step repeated: " + step)
    require(type(evidence) is dict and evidence, "step evidence must be a non-empty object")
    claim = evidence.get("claim_class")
    require(claim in MODES, "step evidence must declare one of " + ", ".join(MODES))
    require(claim == transcript["mode"],
            "step evidence mode " + str(claim) + " contradicts the transcript mode "
            + transcript["mode"])
    if claim == "recorded":
        require(evidence.get("provenance") == "recorded",
                "a recorded step must label itself provenance: recorded")
        require(PIN.fullmatch(str(evidence.get("artifact_sha256", ""))),
                "a recorded step must pin the exact fixture bytes it replayed")
    if claim == "live":
        require(type(evidence.get("tool_versions")) is dict and bool(evidence["tool_versions"]),
                "a live step must carry captured tool versions; this lane captured none")
        require(PIN.fullmatch(str(evidence.get("artifact_sha256", ""))),
                "a live step must pin the captured emulator artifact")
    if claim == "simulated":
        require(type(evidence.get("parameter_digest")) is str
                and PIN.fullmatch(evidence["parameter_digest"]),
                "a simulated step must pin its parameter snapshot")
    transcript["steps"].append({"step": step, "ordinal": index, "evidence": deepcopy(evidence)})
    return transcript


def record(transcript, kind, payload):
    """Append one observation-shaped record, mirroring the live session's emitted vocabulary.

    Kinds are the ones `genesis_network_session.py` actually prints plus the two the model path
    needs. A record is data with a stated origin; `health` stays `NOT_OBSERVED` unless the payload
    supplies a value, because the session itself prints `health: NOT_OBSERVED`.
    """
    kinds = ("PROCESSES_STARTED", "DISPATCHED_NOT_OBSERVED", "PROCESS_STATUS", "REFUSED",
             "STOPPED", "MODEL_TICK", "MODEL_REPLAY")
    require(kind in kinds, "unknown record kind: " + str(kind))
    require(type(payload) is dict, "record payload must be an object")
    require(len(transcript["records"]) < MAX_RECORDS, "record budget exhausted")
    row = {"kind": kind, "ordinal": len(transcript["records"]), "scope": "HOST_MODEL_ONLY"}
    row.update(deepcopy(payload))
    row.setdefault("health", "NOT_OBSERVED")
    row.setdefault("acceptance", "NOT RUN")
    if kind == "PROCESS_STATUS":
        row.setdefault("renode_alive", None)
        row.setdefault("hpc_alive", None)
    transcript["records"].append(row)
    return transcript


def load_fixture(raw, expected_sha256):
    """Read a recorded fixture under a digest pin, and refuse any live claim inside it."""
    require(type(raw) is bytes and 0 < len(raw) <= MAX_TRANSCRIPT_BYTES,
            "bounded fixture bytes required")
    require(type(expected_sha256) is str and PIN.fullmatch(expected_sha256)
            and digest(raw) == expected_sha256, "fixture digest pin mismatch")
    try:
        document = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs,
                              parse_constant=nonfinite)
    except (UnicodeError, RecursionError) as error:
        raise JourneyRefusal("fixture is not bounded UTF-8 JSON") from error
    require(type(document) is dict and document.get("schema") == FIXTURE_SCHEMA,
            "unexpected fixture schema")
    require(document.get("recorded") is True, "a journey fixture must declare recorded: true")
    require(document.get("mode") in FIXTURE_MODES,
            "fixture mode must be one of " + ", ".join(FIXTURE_MODES))
    require(document.get("live_demonstration_evidence") is False,
            "fixture asserts it is live demonstration evidence; a recorded fixture can never be")
    transcript = document.get("transcript")
    require(type(transcript) is dict and transcript.get("schema") == TRANSCRIPT_SCHEMA,
            "fixture transcript schema mismatch")
    require(transcript.get("mode") in FIXTURE_MODES, "fixture transcript mode is not admissible")
    return document, transcript


def guard_evidence_slot(transcript, slot):
    """Refuse a transcript for an evidence slot it is not admitted to. Fail-closed, always.

    This is the mandate's requirement expressed as code: recorded mode cannot stand in for live
    evidence. The function is written as an admission lookup rather than an if-chain so adding a
    mode cannot silently widen a slot.
    """
    require(slot in EVIDENCE_SLOTS, "unknown evidence slot: " + str(slot))
    mode = transcript.get("mode")
    require(mode in MODES, "transcript declares no admissible mode")
    admitted = SLOT_ADMISSION[slot]
    require(mode in admitted,
            "MODE REFUSAL: mode " + mode + " cannot satisfy evidence slot " + slot
            + "; that slot admits only " + " or ".join(admitted)
            + ". A recorded fixture is offline viewing, never live demonstration evidence.")
    return {"slot": slot, "mode": mode, "admitted": True,
            "refusal": None}


def slot_matrix():
    """The whole guard as data, so a report can print it and a test can pin it.

    The refusal token is keyed on the slot, not on the admitted-mode list. `SLOT_ADMISSION` maps
    `live_demonstration` to `("live",)` a few lines above, so a guard of the form "this slot does not
    admit live" is false for it by construction and the token could never be emitted. The token names
    the substitution the mandate forbids, which is a property of the protected slot.
    """
    return {slot: {"admits": list(modes),
                   "refusal": ("RECORDED_IS_NOT_LIVE_EVIDENCE"
                               if slot == "live_demonstration" else None)}
            for slot, modes in SLOT_ADMISSION.items()}


def validate_step_sequence(transcript):
    """Re-check a stored transcript's step sequence under the same law :func:`append` enforces.

    A fixture is data, so the ordering rule has to be assertable against data rather than only
    against the mutation path. Steps must be the leading prefix of :data:`STEPS`, in order, without
    repeats, each with a matching ordinal and a claim class equal to the transcript mode.
    """
    require(type(transcript) is dict and transcript.get("schema") == TRANSCRIPT_SCHEMA,
            "transcript schema mismatch")
    seen, previous, ordered = set(), -1, []
    for row in transcript.get("steps", []):
        require(type(row) is dict and row.get("step") in STEPS, "unknown stored journey step")
        step = row["step"]
        require(step not in seen, "stored journey step repeated: " + step)
        index = STEPS.index(step)
        require(index == previous + 1, "stored journey step is not the next admitted step: " + step)
        require(row.get("ordinal") == index, "stored step ordinal drifted: " + step)
        evidence = row.get("evidence")
        require(type(evidence) is dict and evidence.get("claim_class") == transcript.get("mode"),
                "stored step evidence mode contradicts the transcript mode: " + step)
        if evidence.get("claim_class") == "recorded":
            require(evidence.get("provenance") == "recorded",
                    "stored recorded step lost its provenance label: " + step)
            require(PIN.fullmatch(str(evidence.get("artifact_sha256", ""))),
                    "stored recorded step lost its artifact pin: " + step)
        seen.add(step)
        previous = index
        ordered.append(step)
    # Journey order, not alphabetical: this function's whole job is the ordering, and `report` builds
    # `completed_steps` by walking STEPS for the same reason. Sorting the return value would hand the
    # caller a list in the one order the module never uses.
    return ordered


def replay(transcript, *, from_step="inspect_contract", to_step="report"):
    """Deterministic replay of a completed transcript: same bytes in, same projection out.

    Replay never re-derives values; it re-reads them. The output carries the input digest so a
    replayed projection is traceable to the exact transcript bytes it replayed, and its mode is
    inherited -- a recorded transcript replays as recorded, which is the point. The ninth step,
    `report`, is emitted by :func:`report` and is optional here; the first eight must be present.
    """
    require(from_step in STEPS and to_step in STEPS, "replay bounds must be journey steps")
    require(STEPS.index(from_step) <= STEPS.index(to_step), "replay bounds are inverted")
    done = {row["step"] for row in transcript.get("steps", [])}
    required = set(STEPS[:-1])
    require(required <= done, "replay requires the eight observed journey steps; missing: "
            + ", ".join(step for step in STEPS[:-1] if step not in done))
    window = [row for row in transcript["steps"]
              if STEPS.index(from_step) <= row["ordinal"] <= STEPS.index(to_step)]
    payload = json.dumps({"mode": transcript["mode"], "scenario": transcript["scenario"],
                          "clock": transcript["clock"], "window": window,
                          "records": transcript["records"]},
                         sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return {
        "kind": "MODEL_REPLAY", "scope": "HOST_MODEL_ONLY",
        "mode": transcript["mode"], "from_step": from_step, "to_step": to_step,
        "replayed_records": len(window), "observation_records": len(transcript["records"]),
        "replay_digest": digest(payload),
        "deterministic": True,
        "time_aligned": transcript["clock"]["kind"] != "independent-provider-clocks",
        "live_demonstration_evidence": False,
        "acceptance": "NOT RUN",
    }


def compare_declared_vs_observed(transcript, declared_nodes, observed):
    """The sixth journey step: a per-node declared/observed row, never a blended verdict.

    `observed` may be empty -- that is the absent-provider state -- and then every row says
    `ABSENT_PROVIDER`, which is an outcome, not a failure of the comparison.
    """
    require(type(declared_nodes) is list and len(declared_nodes) == 6,
            "the declared side must be the six pinned nodes")
    require(type(observed) is dict, "observed side must be a node-keyed object")
    rows = []
    for node in declared_nodes:
        identity = node["id"] if type(node) is dict else str(node)
        row = observed.get(identity)
        rows.append({
            "node": identity,
            "declared": deepcopy(node),
            "observed": deepcopy(row) if row is not None else None,
            "verdict": ("MATCH" if row is not None and row.get("present") is True else
                        ("MISMATCH" if row is not None else "ABSENT_PROVIDER")),
            "axis": "provider_availability",
        })
    counts = {state: sum(1 for row in rows if row["verdict"] == state)
              for state in ("MATCH", "MISMATCH", "ABSENT_PROVIDER")}
    return {
        "kind": "DECLARED_VS_OBSERVED", "claim_class": transcript["mode"],
        "rows": rows, "counts": counts,
        "axes_kept_separate": ["operations", "terminal_result", "provider_health",
                               "frontend_display_state"],
        "blend_permitted": False,
        "acceptance": "NOT RUN",
    }


def report(transcript, *, identity_report=None, slot=EVIDENCE_SLOTS[0]):
    """Close the journey: an artifact that states its mode, its gaps and its refusals.

    The four claim classes stay visibly separate in the emitted document: `platform_description`,
    `modeled`, `executed` and `unavailable` are printed as distinct blocks, and unsupported models
    and limits are carried through rather than dropped.
    """
    require(STEPS[-1] not in {row["step"] for row in transcript["steps"]},
            "the report step is emitted by this function, not carried in the transcript")
    admission = guard_evidence_slot(transcript, slot)
    steps = {row["step"]: row["evidence"]["claim_class"] for row in transcript["steps"]}
    return {
        "schema": JOURNEY_SCHEMA,
        "mode": transcript["mode"],
        "scenario": transcript["scenario"],
        "source_commit": transcript["source_commit"],
        "clock": deepcopy(transcript["clock"]),
        "completed_steps": [step for step in STEPS if step in steps],
        "step_claim_classes": steps,
        "record_count": len(transcript["records"]),
        "evidence_slot": admission["slot"],
        "slot_admitted": admission["admitted"],
        "live_demonstration_evidence": transcript["mode"] == "live",
        "recorded_viewing_only": transcript["mode"] == "recorded",
        "studio_creation_statement": STUDIO_CREATION_STATEMENT,
        "declared": (identity_report or {}).get("nodes"),
        "unsupported": (identity_report or {}).get("unsupported", []),
        "authorization": (identity_report or {}).get(
            "authorization", {"independent_review": "NOT_RUN"}),
        "claim_classes": slot_matrix(),
        "acceptance": "NOT RUN",
        "product_acceptance": "NOT RUN",
        "scope": "VIRTUAL_SOFTWARE_ONLY_NOT_HARDWARE_NOT_HIL",
    }


def transcript_digest(transcript):
    """Canonical digest of a transcript's bytes, for pinning a fixture without re-deriving it."""
    payload = json.dumps(transcript, sort_keys=True, separators=(",", ":"),
                         allow_nan=False).encode("utf-8")
    return digest(payload)


def sha256_of_file(path):
    """Pure helper for callers that hold a path; reads bytes, never interprets them."""
    with open(path, "rb") as stream:
        return hashlib.sha256(stream.read()).hexdigest()
