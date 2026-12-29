# SPDX-License-Identifier: Apache-2.0
"""ZARC-side operation registry for the Studio provider bridge.

`interfaces/schemas/studio-bridge/provider-protocol.json` is a 388-byte header. Measured at
ZARC `a4e693ab` it names a protocol version, a supported range, a compatibility rule, a scope
sentence and the fail-closed token ``acceptance: NOT RUN``. It enumerates **no** request, no
response, no event, no artifact reference and no clock or unit convention. Meanwhile the actual
client at ZARC-Studio `b60e3241dac3231c570d2de249052ef7a1b79b6f` does all of those things:

* `runtime/bridge.mjs:20-59` spawns ``python -I -B runtime/bridge.py <action> --source <abs>
  --commit <40-hex> --timeout <int>`` and reads one JSON document from stdout;
* `runtime/bridge.py:891` admits exactly two actions, ``discover`` and ``run``;
* `runtime/bridge.mjs:17` refuses interactive control outright --
  ``'This provider does not expose interactive control through the bridge.'`` -- for
  ``step``, ``stimulus``, ``reset``, ``pause``, ``live-control`` and ``physical-health`` on every
  provider (`runtime/bridge.mjs:404-406`);
* `runtime/bridge.mjs:432-443` publishes exactly two session snapshots (CONFIGURED, then a
  terminal result), so there is no progress stream and no observation event on the wire;
* `runtime/bridge.mjs:15,62,112-128` make artifacts a flat ``artifacts_sha256`` map of paths
  relative to ``<output>/isolated-source``, sha256-hex64, with an 8 MiB + 4096 stdout ceiling and
  ``O_NOFOLLOW`` regular-file reads;
* `runtime/bridge.mjs:108` and `:225` carry two different clock units in one result document:
  ``clock.last_ns`` in nanoseconds and ``observed_application_ms`` in milliseconds.

This module is the ZARC-side half of that contract, and it is a registry rather than a second
schema so that the stable contract surface stays untouched: changing
`provider-protocol.json` is an owner decision, recording what the two repositories actually do is
not. The companion matrix `docs/governance/oaif6-studio-operation-matrix-2026-12-28.json` carries
the Studio-side half, and `tests/test_studio_operation_matrix.py` re-derives both.

Four axes stay four axes
------------------------
The mandate requires that operations, terminal result, provider health and frontend display state
never collapse into one status field. Studio already models them separately
(`services/runtime-session-manager.mjs:28` display states vs `runtime/bridge.mjs:323` terminal
states vs the ``health`` field on a provider vs the action itself), so the four enumerations below
are declared disjoint and `project_display` is the only place allowed to derive a display state --
from the terminal result, never from provider health.

Nothing here turns backend unavailability into success. A provider whose tools are missing yields
``unavailable`` health, an empty capability list and a refusal per operation that quotes the
missing tool; an unusable protocol advertisement withdraws every capability with a distinct
reason; an operation this provider does not expose yields ``unsupported``. Those causes are never
merged into one another and never into ``COMPLETED``.

What a pass here does not claim
------------------------------
No operation in this module executes anything, contacts Studio, or observes a device. The
protocol advertisement stays ``acceptance: NOT RUN``; `authority.json` stays ``normative_admission
NOT_APPROVED`` / ``consumer_cutover NOT_AUTHORIZED`` / ``release_authorization NOT_GRANTED`` /
``rights_clearance NOT_RECORDED`` / ``independent_review NOT_RUN``. Real actuation and physical
deployment are outside the mandate and are recorded ``NOT_IN_SCOPE`` here, not implemented.
"""
from __future__ import annotations

import hashlib
import json
import re

from . import studio_protocol

REGISTRY_SCHEMA = "zarc.studio-provider-operation-registry/1"
RECORD_SCHEMA = "zarc.studio-provider-operation-record/1"
MEASURED = "2026-12-28"

#: The Studio revision every ``studio_*`` field below was read at, and it is NOT the ZARC pin.
#: Originally (2026-12-28) this said the pin could not be the comparison basis because it was silent:
#: ``f1ff007bb31354c398714768579092df163f0e46`` had zero ``edition6/`` references and a 25,801-byte
#: ``oaif5-zonal-lab.mjs``. That reason expired on 2026-12-29 when `.github/zarc-studio-pin.json` was
#: refreshed to ``7df5df3ff32f1af3686f7fb5072967a674da0cf2``, which carries 55 ``edition6/`` references
#: in a 226,637-byte workbench; the pin is now 26 commits AHEAD of this revision, not behind it. The
#: separation holds for a different and stronger reason: every ``studio_*`` field below was read out of
#: THIS tree, so this constant is an evidence citation, while the pin is the release consumption
#: pointer that `.github/scripts/verify-studio-pin.sh` keeps near Studio main. Advancing this constant
#: means re-measuring each field against the newer workbench, not editing a number, so it stays pinned
#: to the revision that was actually read until that re-read is done.
#: Provenance: DELEGATED_AGENT_REL6_2026-12-29; review status NOT_RECORDED.
STUDIO_REVISION = "b60e3241dac3231c570d2de249052ef7a1b79b6f"

# --- the four axes, declared disjoint -------------------------------------------------------
#: Whether the provider accepted the request. Not an execution outcome.
AXIS_OPERATION = ("accepted", "refused_protocol", "refused_capability", "refused_unavailable",
                  "refused_unknown_operation")
#: How an execution that was accepted ended. ``NOT_STARTED`` keeps "never ran" distinct from "ran
#: and failed"; the rest is the bridge's own vocabulary (`runtime/bridge.mjs:323-324`).
AXIS_TERMINAL = ("NOT_STARTED", "COMPLETED", "FAILED", "CANCELLED", "TIMED_OUT")
#: Whether the provider could be reached at all. Independent of both axes above.
AXIS_HEALTH = ("available", "degraded", "unavailable", "unknown")
#: Studio's session-manager display states, verbatim from
#: `services/runtime-session-manager.mjs:28`. The backend never sets these; `project_display` only
#: computes what Studio would show.
AXIS_DISPLAY = ("DISCOVERED", "CONFIGURED", "DEPLOYED", "RUNNING", "STOPPED", "FAILED")

#: Matrix status vocabulary. ``IMPLEMENTED`` means this revision has a callable ZARC-side entry
#: point that the matrix test can re-derive from source. It never means "verified against Studio".
STATUS_VOCABULARY = ("IMPLEMENTED", "UNSUPPORTED_EXPLICIT", "BLOCKED_EXTERNAL", "NOT_IN_SCOPE")

#: The distinct causes a refusal can have. Two refusals that share a status must still differ
#: here, which is how "unsupported protocol version" stays separable from "failed operation".
REFUSAL_CAUSES = ("protocol", "missing_tools", "not_exposed", "blocked_external",
                  "outside_mandate", "unknown_operation")

#: Studio's own literal, `runtime/bridge.mjs:17`. Quoted rather than paraphrased so a ZARC-side
#: rewording cannot quietly become the contract.
INTERACTIVE_REFUSAL = "This provider does not expose interactive control through the bridge."

#: The bridge's stdout ceiling, `runtime/bridge.mjs:15`.
BRIDGE_OUTPUT_LIMIT_BYTES = 8 * 1024 * 1024 + 4096

SHA1_HEX = re.compile(r"\A[0-9a-f]{40}\Z")
SHA256_HEX = re.compile(r"\A[0-9a-f]{64}\Z")
MAX_REASON = 600
MAX_OPS = 64

# The capability names Studio's descriptor builder emits (`runtime/bridge.mjs:351,401-412`). Kept
# as data so a rename on either side is a finding rather than a silent gap.
CAPABILITIES = ("run-batch", "import-recorded", "observe", "cancel", "batch-stimulus",
                "host-batch-resource-observation", "step", "stimulus", "reset", "pause",
                "live-control", "physical-health")
PROTOCOL_WITHDRAWN = ("run-batch", "import-recorded", "observe", "cancel", "step", "stimulus",
                      "reset", "pause", "live-control", "physical-health")
INTERACTIVE = ("step", "stimulus", "reset", "pause", "live-control", "physical-health")


def _require(ok, message):
    if not ok:
        raise ValueError("studio operation registry: " + message)


def _bounded_text(value, field, maximum=MAX_REASON):
    _require(type(value) is str and 1 <= len(value) <= maximum and value == value.strip(),
             field + " must be bounded non-empty text without padding")
    return value


# --- the catalog ----------------------------------------------------------------------------
# One entry per Studio-observable action. `backend` is the ZARC-side anchor the matrix test
# re-derives: (module path, attribute) with the def line recorded in the matrix, never a string
# the test has to trust. `status` is the terminal disposition; `cause` distinguishes refusals that
# share a status. `units` and `provenance` are the clock/unit convention the row implies, because
# the schema states none of it.
CATALOG = [
    {
        "operation": "provider.discover",
        "studio_action": "discover",
        "status": "IMPLEMENTED",
        "capability": None,
        "cause": None,
        "reason": ("Enumerates provider descriptors from the pinned checkout. Studio accepts the "
                   "payload only when exit code is 0 and result.source_revision equals the commit "
                   "it asked for (runtime/bridge.mjs:322)."),
        "backend": ("engineering.local_exchange.studio_operations", "discover_operations"),
        "units": "n/a",
        "provenance": ("source_revision is the full 40-hex commit Studio passed as --commit; the "
                       "protocol advertisement is read from the checkout, never inferred from a pin "
                       "(runtime/bridge.py:229-294)."),
    },
    {
        "operation": "protocol.negotiate",
        "studio_action": "discover",
        "status": "IMPLEMENTED",
        "capability": None,
        "cause": None,
        "reason": ("Compatibility decision on the published advertisement. absent, invalid, "
                   "incompatible and compatible are four separate states on both sides and none "
                   "defaults to compatible."),
        "backend": ("engineering.local_exchange.studio_protocol", "negotiate"),
        "units": "n/a",
        "provenance": ("The published document is the only source; Studio restates the range as a "
                       "literal at runtime/bridge.mjs:349, which is a dual source of truth this "
                       "row records rather than repairs."),
    },
    {
        "operation": "project.inspect",
        "studio_action": "discover",
        "status": "IMPLEMENTED",
        "capability": None,
        "cause": None,
        "reason": ("Read-only inspection of the local engineering project and its contract records, "
                   "so Studio can show what a run would act on before any run is launched."),
        "backend": ("engineering.local_exchange.input_inspection", "inspect_workspace"),
        "units": "n/a",
        "provenance": "Derived from the workspace manifest and pinned schemas; no execution.",
    },
    {
        "operation": "provider.availability",
        "studio_action": "discover",
        "status": "IMPLEMENTED",
        "capability": None,
        "cause": None,
        "reason": ("Health and missing-tool reporting for each provider profile. An unavailable "
                   "provider yields health=unavailable with an empty capability list, never a "
                   "success-shaped record."),
        "backend": ("engineering.local_exchange.studio_operations", "availability"),
        "units": "n/a",
        "provenance": ("Studio maps profile -> required tools at runtime/bridge.py:21-36; the "
                       "blocked map at :56-58 is a separate cause from a missing tool."),
    },
    {
        "operation": "run.launch",
        "studio_action": "run",
        "status": "IMPLEMENTED",
        "capability": "run-batch",
        "cause": None,
        "reason": ("Launches one fixed-profile batch run. The profile set is Studio's own list of "
                   "fifteen; an unknown profile is refused before the child is spawned."),
        "backend": ("engineering.local_exchange.studio_operations", "launch_request"),
        "units": ("timeout in whole seconds; discover ceiling 1800, run ceiling 1800 except "
                  "p01-sustained 14400; watchdog adds 5 s (runtime/bridge.mjs:21-22,315)"),
        "provenance": "source_commit pinned; result carries origin and acceptance NOT RUN.",
    },
    {
        "operation": "run.terminate",
        "studio_action": "run",
        "status": "IMPLEMENTED",
        "capability": "cancel",
        "cause": None,
        "reason": ("Cooperative termination of an accepted run. Studio escalates SIGTERM to SIGKILL "
                   "after 5 s because a stuck child may never exit otherwise "
                   "(runtime/bridge.mjs:315); the terminal state is CANCELLED, not FAILED."),
        "backend": ("engineering.local_exchange.studio_operations", "terminal_projection"),
        "units": "grace period in milliseconds (5000), distinct from the seconds-axis timeout",
        "provenance": ("Exit-code coupling is measured, not assumed: 0/COMPLETED, 130/CANCELLED, "
                       "1/FAILED or TIMED_OUT (runtime/bridge.mjs:323-324)."),
    },
    {
        "operation": "run.progress",
        "studio_action": "run",
        "status": "UNSUPPORTED_EXPLICIT",
        "capability": None,
        "cause": "not_exposed",
        "reason": ("The bridge has no progress protocol. RuntimeSession.start publishes CONFIGURED "
                   "and then one terminal snapshot; stdout is buffered to a single JSON document "
                   "and capped, not streamed (runtime/bridge.mjs:432-443,317-320)."),
        "backend": ("engineering.local_exchange.studio_operations", "unsupported"),
        "units": "n/a",
        "provenance": "n/a",
    },
    {
        "operation": "artifact.list",
        "studio_action": "run",
        "status": "IMPLEMENTED",
        "capability": None,
        "cause": None,
        "reason": ("Enumerates the retained artifact inventory of a completed run and validates the "
                   "identity convention Studio enforces: relative paths under an isolated source "
                   "root, sha256-hex64, no symlinks, bounded size."),
        "backend": ("engineering.local_exchange.studio_operations", "artifact_descriptors"),
        "units": "bytes; stdout ceiling " + str(BRIDGE_OUTPUT_LIMIT_BYTES),
        "provenance": ("artifacts_sha256 is the inventory; retained reads use O_NOFOLLOW and "
                       "reject non-regular files (runtime/bridge.mjs:62-76)."),
    },
    {
        "operation": "observation.subscribe",
        "studio_action": "run",
        "status": "NOT_IN_SCOPE",
        "capability": "observe",
        "cause": "not_exposed",
        "reason": ("subscribe()/observe() exist on Studio's RuntimeSession object "
                   "(runtime/bridge.mjs:432-434) but are a client-local listener over an in-memory "
                   "snapshot, not a provider operation with a wire representation. Advertising it "
                   "as a backend operation would invent a protocol the client does not speak."),
        "backend": ("engineering.local_exchange.studio_operations", "observation_axes"),
        "units": ("clock.last_ns is nanoseconds; observed_application_ms is milliseconds; the two "
                  "coexist in one document and must not be averaged or relabelled"),
        "provenance": ("Observation keys are fixed: clock, combined, native_app, qemu_time_domain, "
                       "scope (runtime/bridge.mjs:105)."),
    },
    {
        "operation": "replay.import",
        "studio_action": "run",
        "status": "IMPLEMENTED",
        "capability": "import-recorded",
        "cause": None,
        "reason": ("Admits a recorded capture as the source of a session. Studio gives a replay-mode "
                   "provider import-recorded instead of run-batch, so the two are mutually "
                   "exclusive capability claims (runtime/bridge.mjs:403,411)."),
        "backend": ("engineering.local_exchange.observation_replay", "replay"),
        "units": "max_age bound on the admitted record; capture rows bounded by MAX_ROWS/MAX_BYTES",
        "provenance": "Record digest plus authorization binding; authorization state is separate.",
    },
    {
        "operation": "replay.export",
        "studio_action": "run",
        "status": "IMPLEMENTED",
        "capability": None,
        "cause": None,
        "reason": "Writes a portable replay document from an admitted capture.",
        "backend": ("engineering.local_exchange.studio_sessions", "write_replay"),
        "units": "n/a",
        "provenance": "Scene identity carries the source revision and digest it was built from.",
    },
    {
        "operation": "result.compare",
        "studio_action": "run",
        "status": "IMPLEMENTED",
        "capability": None,
        "cause": None,
        "reason": ("Compares two retained recordings and reports differences; comparison is an "
                   "engineering result, never a provider health statement."),
        "backend": ("engineering.local_exchange.studio_recording", "compare"),
        "units": "per-signal domain as recorded; no unit conversion is performed here",
        "provenance": "Both operands must be retained records with their own identities.",
    },
    {
        "operation": "result.navigate",
        "studio_action": "discover",
        "status": "IMPLEMENTED",
        "capability": None,
        "cause": None,
        "reason": ("Produces the engineering-result views Studio renders: project plan, twin, "
                   "diagnostic and capture projections."),
        "backend": ("engineering.local_exchange.studio_desktop", "functional_workspace"),
        "units": "motion view carries m/s, rad and grade as named fields, not bare numbers",
        "provenance": "Views are keyed to a revision and a policy principal.",
    },
    {
        "operation": "grant.request",
        "studio_action": "run",
        "status": "BLOCKED_EXTERNAL",
        "capability": None,
        "cause": "blocked_external",
        "reason": ("Studio's blocked map states the external condition verbatim: "
                   "'Arbitrary interactive grants require a separately admitted live session "
                   "contract.' (runtime/bridge.py:56-58). Authorization stays "
                   "{state:'not-requested',grantId:null} until that contract exists "
                   "(runtime/bridge.mjs:411,420)."),
        "backend": ("engineering.local_exchange.studio_operations", "grant_state"),
        "units": "n/a",
        "provenance": "n/a",
    },
]

# `CATALOG` is a list only while the generated control rows below are appended; it is republished as
# a tuple and `_OPERATIONS` is bound once, so no caller can observe a half-built catalog.


def catalog():
    """Return the operation catalog as inert data; mutating the copy cannot affect the registry."""
    return tuple({key: (tuple(value) if key == "backend" else value)
                  for key, value in entry.items()} for entry in CATALOG)


def operation_ids():
    return tuple(entry["operation"] for entry in CATALOG)


#: Which operation-axis value a refusal cause belongs to. Kept as a table rather than a chain of
#: conditionals so "unsupported protocol" and "failed operation" cannot be merged by accident.
CAUSE_AXIS = {"protocol": "refused_protocol", "missing_tools": "refused_unavailable",
              "not_exposed": "refused_capability", "blocked_external": "refused_capability",
              "outside_mandate": "refused_capability", "unknown_operation":
              "refused_unknown_operation"}


def operation(name):
    """Look one operation up. An unknown name is a refusal, never a defaulted success."""
    if type(name) is not str or name not in _OPERATIONS:
        shown = repr(name)[:80] if type(name) is not str else name
        return {"schema": RECORD_SCHEMA, "operation": name if type(name) is str else None,
                "studio_action": None, "status": "UNSUPPORTED_EXPLICIT",
                "capability": None, "axis_operation": "refused_unknown_operation",
                "axis_terminal": "NOT_STARTED", "axis_health": "unknown", "axis_display": None,
                "cause": "unknown_operation",
                "reason": "the provider registry states no operation named " + shown,
                "units": "n/a", "provenance": "n/a"}
    return _OPERATIONS[name]


def status_of(name):
    return operation(name)["status"]


def unsupported(name=None):
    """The explicit unsupported record for an operation. Absence is never reported as success.

    This is the entry point the matrix records for every non-implemented row, which is what makes
    "explicit unsupported state" a callable thing rather than a column in a document.
    """
    entry = operation(name)
    if entry["operation"] is not None and entry["status"] == "IMPLEMENTED":
        # Asking whether an implemented operation is unsupported is a modelling question, not a
        # refusal: answer "this revision implements it" without inventing a reason.
        return {"schema": RECORD_SCHEMA, "operation": entry["operation"], "status": "IMPLEMENTED",
                "axis_operation": "accepted", "axis_terminal": "NOT_STARTED",
                "axis_health": "unknown", "axis_display": None, "cause": None,
                "reason": entry["reason"]}
    cause = entry["cause"]
    return {"schema": RECORD_SCHEMA, "operation": entry["operation"], "status": entry["status"],
            "capability": entry.get("capability"),
            "axis_operation": CAUSE_AXIS.get(cause, "refused_capability"),
            "axis_terminal": "NOT_STARTED", "axis_health": "unknown", "axis_display": None,
            "cause": cause, "reason": entry["reason"]}


# Scope, not capability: the mandate itself excludes real actuation, so physical-health is NOT_IN_SCOPE.
INTERACTIVE_SET = INTERACTIVE  # spelling the matrix test cites
for _name in INTERACTIVE:
    CATALOG.append({
        "operation": "run.control." + _name,
        "studio_action": "run",
        "status": ("NOT_IN_SCOPE" if _name == "physical-health" else "UNSUPPORTED_EXPLICIT"),
        "capability": _name,
        "cause": "not_exposed",
        "reason": INTERACTIVE_REFUSAL + (" Studio lists it as refused for every provider"
                                         " regardless of profile (runtime/bridge.mjs:404-406)."),
        "backend": ("engineering.local_exchange.studio_operations", "unsupported"),
        "units": "n/a",
        "provenance": "n/a",
    })
del _name

# Validated after generation so the six generated control rows are held to the same rules as the
# hand-authored ones, and a rename in the interactive set cannot smuggle in an unvalidated row.
for _entry in CATALOG:
    for _field in ("operation", "studio_action", "status", "reason", "units", "provenance"):
        _bounded_text(_entry[_field], _field)
    _require(_entry["status"] in STATUS_VOCABULARY, "unknown status " + str(_entry["status"]))
    _require(_entry["cause"] is None or _entry["cause"] in REFUSAL_CAUSES,
             "unknown refusal cause " + str(_entry["cause"]))
    _require(_entry["capability"] is None or _entry["capability"] in CAPABILITIES,
             "unknown capability " + str(_entry["capability"]))
    _require(_entry["studio_action"] in ("discover", "run"),
             "the bridge admits exactly the discover and run actions")
    _require(_entry["status"] == "IMPLEMENTED" or _entry["cause"] is not None,
             _entry["operation"] + ": a non-implemented row must state its refusal cause")
    _require(_entry["status"] != "IMPLEMENTED" or _entry["cause"] is None,
             _entry["operation"] + ": an implemented row must not carry a refusal cause")
    _require(type(_entry["backend"]) is tuple and len(_entry["backend"]) == 2
             and all(type(item) is str and item for item in _entry["backend"]),
             _entry["operation"] + ": backend must be a non-empty (module, attribute) pair")
del _entry, _field
CATALOG = tuple(CATALOG)  # published frozen; the list only received the generated rows above
_OPERATIONS = {entry["operation"]: entry for entry in CATALOG}
_require(len(_OPERATIONS) == len(CATALOG), "duplicate operation identifier in the catalog")
_require(len(CATALOG) <= MAX_OPS, "catalog exceeds the operation ceiling")
require = _require  # the spelling the sibling modules and the matrix test import


# --- the four axis projections ---------------------------------------------------------------
def _axes(operation_axis=AXIS_OPERATION[0], terminal=AXIS_TERMINAL[0], health=AXIS_HEALTH[3]):
    """Build the four-field record. Every axis is validated against its own vocabulary."""
    _require(operation_axis in AXIS_OPERATION, "unknown operation axis value "
                                           + repr(operation_axis)[:60])
    _require(terminal in AXIS_TERMINAL, "unknown terminal axis value " + repr(terminal)[:60])
    _require(health in AXIS_HEALTH, "unknown health axis value " + repr(health)[:60])
    return {"axis_operation": operation_axis, "axis_terminal": terminal, "axis_health": health,
            "axis_display": None}


def project_display(terminal):
    """What Studio's session manager shows, derived only from the terminal result.

    `services/runtime-session-manager.mjs:293` transitions a FAILED terminal to display FAILED and
    every other terminal (COMPLETED, CANCELLED, TIMED_OUT) to display STOPPED. A COMPLETED run and
    a cancelled run therefore share one display state while their terminal results differ; that is
    Studio's design and this function reproduces it rather than improving on it. It takes no health
    argument on purpose: provider health must never be able to move the display axis. A run that was
    never started stays CONFIGURED, because the display must not show a stop for something that
    never ran.
    """
    _require(terminal in AXIS_TERMINAL, "project_display needs a terminal result, not a status "
                                        + repr(terminal)[:60])
    if terminal == "NOT_STARTED":
        return "CONFIGURED"
    return "FAILED" if terminal == "FAILED" else "STOPPED"


def terminal_projection(exit_code, state):
    """The terminal-result reading Studio applies to a supervisor's answer.

    Measured at runtime/bridge.mjs:323-324: exit 0 with state COMPLETED is accepted, exit 130 with
    state CANCELLED is accepted, exit 1 with state FAILED or TIMED_OUT is accepted. Any other
    pairing is a client-side refusal, and the refusal keeps the reported state visible instead of
    overwriting it with FAILED. An absent exit code is NOT_STARTED, never COMPLETED.
    """
    if exit_code is None and state is None:
        return _axes("accepted", "NOT_STARTED"), "no supervisor answer received"
    pairing = {(0, "COMPLETED"), (130, "CANCELLED"), (1, "FAILED"), (1, "TIMED_OUT")}
    if exit_code in (0, 1, 130) and state in AXIS_TERMINAL and state != "NOT_STARTED" \
            and (exit_code, state) in pairing:
        return _axes("accepted", state), "exit/state pairing accepted by the client"
    return _axes("refused_capability", state if state in AXIS_TERMINAL else "FAILED"), (
        "exit " + repr(exit_code) + " with state " + repr(state)
        + " is not a pairing the bridge client admits")


def availability(profile, tools_present, protocol_state, health=None):
    """Project provider availability exactly as the bridge does, without collapsing its causes.

    Three independent things can stop a provider, and the record keeps them separate:
    ``protocol_state`` not being ``compatible`` withdraws every advertised capability; a missing
    local tool withdraws the mode-specific capability and ``observe``; and an operation this
    provider simply does not expose is refused with Studio's own literal. A provider that was never
    reachable is reported with ``health='unavailable'`` and an empty capability list.
    """
    _require(type(profile) is str and profile in PROFILES,
             "unknown provider profile " + repr(profile)[:60])
    _require(protocol_state in ("compatible", "incompatible", "absent", "invalid"),
             "protocol state must be one of the four negotiation outcomes")
    _require(type(tools_present) is dict, "tools_present must map each required tool to a boolean")
    required = PROFILES[profile]
    missing = [name for name in required if not tools_present.get(name)]
    _require(health is None or health in AXIS_HEALTH, "unknown explicit health")
    # Health is reachability, never a reading of the protocol axis. Studio takes it from the
    # discovery payload (`health: p.health` at runtime/bridge.mjs:411) and leaves it untouched by the
    # negotiation outcome, so deriving it from `protocol_state` here would collapse two axes into
    # one. Missing local tools is the only thing that makes a provider unavailable, and an explicit
    # caller-stated health always wins.
    effective = health if health is not None else ("unavailable" if missing else "available")
    record = _axes("accepted" if not missing and protocol_state == "compatible"
                   else "refused_unavailable", "NOT_STARTED", effective)
    if missing or effective == "unavailable":
        record["axis_operation"] = "refused_unavailable"
    elif protocol_state != "compatible":
        record["axis_operation"] = "refused_protocol"
    granted = [] if protocol_state != "compatible" or missing else list(required_caps(profile))
    withheld = []
    if protocol_state != "compatible":
        withheld = [{"capability": capability,
                     "reason": "Provider bridge protocol is " + protocol_state}
                    for capability in PROTOCOL_WITHDRAWN]
    elif missing:
        withheld = [{"capability": "run-batch" if profile_mode(profile) == "fresh"
                     else "import-recorded",
                     "reason": "Missing local tools or source: " + ", ".join(missing)},
                    {"capability": "observe", "reason": "No admitted execution or import"}]
    interactive = [{"capability": capability, "reason": INTERACTIVE_REFUSAL}
                   for capability in INTERACTIVE]
    return {**record, "profile": profile, "required_tools": list(required),
            "missing_tools": missing, "protocol_state": protocol_state,
            "capabilities": granted, "unsupported": withheld + interactive,
            "acceptance": "NOT RUN",
            "claim": ("availability only; nothing was executed and an unavailable provider is not "
                      "reported as success")}


#: Studio's profile -> required tool sets, transcribed from runtime/bridge.py:21-36 at
#: `STUDIO_REVISION`. `tests/test_studio_operation_matrix.py` re-reads the literals from Studio
#: when a basis tree is supplied, so a rename on the Studio side is a finding.
PROFILES = {
    "native-service": ("cc",),
    "native-core-scenario": ("cc",),
    "native-core": ("cmake", "ctest", "cc", "c++"),
    "host-guests": ("cmake", "ctest", "cc", "c++"),
    "host-guest-pair": ("cc", "c++"),
    "host-vehicle": ("cc",),
    "host-socket": ("cc",),
    "qemu-vectors": ("cc", "clang", "ld.lld", "qemu-system-arm", "qemu-system-riscv32"),
    "renode-capture": (),
    "runtime-qemu-grant": ("bwrap", "west", "cmake", "cc", "c++"),
    "runtime-lockstep": ("bwrap", "west", "cmake", "cc", "c++", "renode-test", "ip"),
    "p01-native": ("bwrap", "bash", "git", "ip", "sudo", "sha256sum", "renode-test",
                   "qemu-system-aarch64", "python3"),
    "p01-sustained": ("bwrap", "bash", "git", "ip", "sudo", "sha256sum", "renode-test",
                      "qemu-system-aarch64", "python3"),
    "renode-native": ("bwrap", "west", "renode", "renode-test"),
    "qemu-zephyr-native": ("bwrap", "west"),
}
#: The origin label each profile produces, from the same table. ``recorded-replay`` is what makes
#: `renode-capture` a replay provider rather than a fresh-run one.
PROFILE_ORIGIN = {
    "native-service": "fresh-native-core-scenario",
    "native-core-scenario": "fresh-native-core-scenario",
    "native-core": "fresh-native-core-test",
    "host-guests": "fresh-native-host-guest-test",
    "host-guest-pair": "fresh-native-host-guest-scenario",
    "host-vehicle": "fresh-compiled-reference-fixture",
    "host-socket": "fresh-compiled-reference-fixture",
    "qemu-vectors": "fresh-native-target-vector-test",
    "renode-capture": "recorded-replay",
    "runtime-qemu-grant": "fresh-native-qemu-grant-campaign",
    "runtime-lockstep": "fresh-native-synchronized-campaign",
    "p01-native": "fresh-native-p01-campaign",
    "p01-sustained": "fresh-native-p01-sustained-recording",
    "renode-native": "fresh-native-firmware-fixture",
    "qemu-zephyr-native": "fresh-native-firmware-fixture",
}


def required_caps(profile):
    """The capabilities a reachable, protocol-compatible provider of this profile advertises."""
    _require(profile in PROFILES, "unknown provider profile")
    base = ("import-recorded" if PROFILE_ORIGIN[profile] == "recorded-replay" else "run-batch",
            "observe", "cancel")
    if profile in ("native-service", "native-core-scenario"):
        return base + ("host-batch-resource-observation",)
    if profile == "native-core-scenario":
        return base + ("batch-stimulus",)
    return base


def profile_mode(profile):
    return "replay" if PROFILE_ORIGIN[profile] == "recorded-replay" else "fresh"


def launch_request(profile, source, commit, timeout=120, value=None):
    """Build the launch descriptor and refuse anything Studio's client would refuse first.

    This is a validator, not an executor: it never spawns a process. It exists so the ZARC side can
    state, in code, the same preconditions the client enforces at runtime/bridge.mjs:20-59 -- an
    absolute source path, a full 40-hex commit, a known profile, a bounded timeout, and a batch
    ``value`` only for ``native-core-scenario`` in 0..100.
    """
    _require(profile in PROFILES, "launch refused: unknown provider profile "
             + repr(profile)[:60])
    # Studio uses Node's isAbsolute(), which admits both POSIX and Windows roots. Reproduced here
    # without importing pathlib semantics that differ per host, because a relative --source would
    # make the child inspect whatever the cwd happens to be instead of the pinned checkout.
    _require(type(source) is str and bool(source)
             and (source.startswith("/") or re.match(r"\A[A-Za-z]:[\\/]", source) is not None),
             "launch refused: absolute source path required")
    _require(isinstance(commit, str) and bool(SHA1_HEX.match(commit)),
             "launch refused: full 40-hex commit required")
    _require(isinstance(timeout, int) and 1 <= timeout <= (14400 if profile == "p01-sustained"
             else 1800), "launch refused: timeout outside the profile's bound")
    if value is not None:
        _require(profile == "native-core-scenario" and isinstance(value, int)
                 and not isinstance(value, bool) and 0 <= value <= 100,
                 "launch refused: batch value is only admitted for native-core-scenario in 0..100")
    return {"schema": RECORD_SCHEMA, "operation": "run.launch", "action": "run",
            "profile": profile, "source": source, "commit": commit, "timeout": timeout,
            "value": value, "origin": PROFILE_ORIGIN[profile],
            "axis_operation": "accepted", "axis_terminal": "NOT_STARTED",
            "axis_health": "unknown", "axis_display": "CONFIGURED",
            "interactive_control": "refused", "interactive_reason": INTERACTIVE_REFUSAL,
            "acceptance": "NOT RUN"}


def artifact_descriptors(inventory, *, root=None):
    """Normalise an ``artifacts_sha256`` map into portable descriptors with source metadata.

    Studio requires exactly this shape at runtime/bridge.mjs:112-128: a plain object, every value a
    64-hex sha256, and the path set matching a required list exactly (no extras, no ambiguity). The
    descriptors add a deterministic identity so a ZARC-side artifact can be cited without a
    filesystem path, and refuse a digest that is not a digest rather than passing it through.
    """
    if not isinstance(inventory, dict):
        raise ValueError("artifact inventory must be a mapping of path to sha256")
    out = []
    for path in sorted(inventory):
        digest = inventory[path]
        _require(isinstance(path, str) and path and not path.startswith("/")
                 and ".." not in path.split("/"),
                 "artifact path must be a relative path without traversal: " + repr(path)[:80])
        _require(isinstance(digest, str) and bool(SHA256_HEX.match(digest)),
                 "artifact " + path[:80] + " has no sha256-hex64 digest")
        identity = hashlib.sha256((str(root or "") + "\0" + path + "\0" + digest)
                                  .encode("utf-8")).hexdigest()
        out.append({"schema": "zarc.studio-artifact-descriptor/1", "path": path,
                    "sha256": digest, "descriptor_id": identity, "source_root": root,
                    "source_kind": "retained-run-evidence",
                    "units": "bytes", "provenance": "sha256 over the retained bytes",
                    "deployed": False, "production_update": False})
    return {"schema": "zarc.studio-artifact-descriptor-set/1", "count": len(out),
            "artifacts": out, "measured": MEASURED, "acceptance": "NOT RUN"}


def observation_axes(observations):
    """Read the fixed observation keys with their units named, refusing an unknown key.

    `runtime/bridge.mjs:105` deep-compares the observation object against a five-key projection of
    the retained record, so a ZARC-side addition would break Studio's assertion. Naming the units
    here is the honest version of the convention the schema never states.
    """
    if not isinstance(observations, dict):
        raise ValueError("observations must be a mapping of the five admitted keys")
    admitted = {"clock", "combined", "native_app", "qemu_time_domain", "scope"}
    unknown = sorted(set(observations) - admitted)
    _require(not unknown, "unadvertised observation keys: " + ", ".join(unknown)[:200])
    units = {"clock": "nanoseconds (clock.last_ns)", "combined": "as recorded",
             "native_app": "board -> application identity", "qemu_time_domain": "as recorded",
             "scope": "text"}
    return {"schema": "zarc.studio-observation-axes/1",
            "keys": {key: units[key] for key in sorted(observations)},
            "mixed_unit_warning": ("clock is nanoseconds while the soak record's "
                                   "observed_application_ms is milliseconds; never combine them"),
            "acceptance": "NOT RUN"}


def grant_state():
    """The authorization axis, which the bridge pins to a literal until an external contract lands."""
    return {"schema": RECORD_SCHEMA, "operation": "grant.request",
            "status": "BLOCKED_EXTERNAL", "state": "not-requested", "grant_id": None,
            "cause": "blocked_external",
            "reason": ("Arbitrary interactive grants require a separately admitted live session "
                       "contract."),
            "external_owner": "ZARC-Studio owner plus the live-session contract author",
            "unblocks_when": "a separately admitted live session contract exists upstream",
            "axis_operation": "refused_capability", "axis_terminal": "NOT_STARTED",
            "axis_health": "unknown", "axis_display": None, "acceptance": "NOT RUN"}


def discover_operations(consumer_protocol_version=None):
    """The ZARC-side answer to a Studio ``discover``: what this checkout will and will not do.

    Studio's client accepts a discovery payload only when the supervisor exited 0 and
    ``source_revision`` equals the commit it asked for (`runtime/bridge.mjs:322`), and it then turns
    each provider entry into a descriptor whose capability list depends on the negotiation outcome
    (`runtime/bridge.mjs:395-412`). This function is the producer half of that exchange: it publishes
    the operation catalog keyed by status, the protocol advertisement from the single published
    source, and the standing refusal of every interactive control, so no revision can advertise a
    capability its own registry says it does not implement.

    It reports shape only. Nothing is executed, no tool is probed, and ``acceptance`` stays
    ``NOT RUN`` — a discover answer is a statement of intent, not a result.
    """
    advertisement = studio_protocol.advertise()
    negotiation = studio_protocol.negotiate(consumer_protocol_version)
    compatible = negotiation["state"] == "compatible"
    implemented, withheld = [], []
    for entry in CATALOG:
        if entry["status"] == "IMPLEMENTED":
            implemented.append(entry["operation"])
        else:
            withheld.append({"operation": entry["operation"], "status": entry["status"],
                             "cause": entry["cause"], "reason": entry["reason"]})
    interactive = [{"operation": "run.control." + name, "capability": name,
                    "reason": INTERACTIVE_REFUSAL} for name in INTERACTIVE]
    return {"schema": "zarc.studio-discover-operations/1",
            "source": "interfaces/schemas/studio-bridge/provider-protocol.json",
            "protocol_version": advertisement["protocol_version"],
            "protocol_supported": advertisement["protocol_supported"],
            "protocol_compatibility": negotiation,
            # An unusable advertisement withdraws the whole surface, exactly as the client does at
            # runtime/bridge.mjs:399-401. It is reported as withdrawn, never as an empty success.
            "operations": list(implemented) if compatible else [],
            "operations_withdrawn_by_protocol": [] if compatible else list(implemented),
            "unsupported": withheld + interactive,
            "actions": ["discover", "run"],
            "profiles": sorted(PROFILES),
            "progress_stream": "UNSUPPORTED_EXPLICIT",
            "interactive_control": "UNSUPPORTED_EXPLICIT",
            "acceptance": "NOT RUN", "native_execution": "NOT RUN",
            "toolchain_compatibility": "NOT VERIFIED"}


def registry_document():
    """The machine-readable registry, sealed, for the matrix test to compare against."""
    payload = {"schema": REGISTRY_SCHEMA, "measured": MEASURED,
               "studio_revision": STUDIO_REVISION,
               "protocol": studio_protocol.advertise(),
               "axes": {"operation": list(AXIS_OPERATION), "terminal": list(AXIS_TERMINAL),
                        "health": list(AXIS_HEALTH), "display": list(AXIS_DISPLAY)},
               "status_vocabulary": list(STATUS_VOCABULARY),
               "refusal_causes": list(REFUSAL_CAUSES),
               "capabilities": list(CAPABILITIES),
               "interactive_refusal": INTERACTIVE_REFUSAL,
               "operations": [dict(entry) for entry in CATALOG]}
    sealed = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=list)
    return {**payload, "record_sha256": hashlib.sha256(sealed.encode("utf-8")).hexdigest()}


def axis_disjointness():
    """Proof that the four axes are not the same vocabulary wearing four names.

    Studio's display states and terminal states overlap on the token ``FAILED``, which is real and
    intended, so the assertion is about the *sets* being non-identical and no value being shared
    between the operation axis and the terminal axis, not about total disjointness.
    """
    groups = {"operation": set(AXIS_OPERATION), "terminal": set(AXIS_TERMINAL),
              "health": set(AXIS_HEALTH), "display": set(AXIS_DISPLAY)}
    pairs = {}
    names = sorted(groups)
    for index, left in enumerate(names):
        for right in names[index + 1:]:
            pairs[left + "|" + right] = sorted(groups[left] & groups[right])
    return {"schema": "zarc.studio-axis-disjointness/1", "sizes": {k: len(v) for k, v in groups.items()},
            "shared_tokens": pairs,
            "assertion": ("the operation axis shares no token with the terminal axis, and the "
                          "health axis shares none with either; the only deliberate overlap is the "
                          "word FAILED between terminal and display")}
