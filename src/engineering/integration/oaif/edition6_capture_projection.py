# SPDX-License-Identifier: Apache-2.0
"""Project retained Genesis warning reports into the OAIF 6 candidate contract.

Integration-layer only: this module imports nothing from `engineering.simulation`. The capture
codec is a required argument rather than an import, so the caller composes the two layers and
`872b962a`'s stated isolation is actually complete. Injection does not relax the integrity claim
-- `inspect_capture` runs the released format and digest law over exactly the bytes handed in, and
it must be handed in, so a caller cannot project rows it never inspected.

`studio_observation` is the same discipline in the shape a Studio panel can consume without reading
this repository: the unit and meaning come from the admitted contract, the value and quality from the
retained bytes, and the two are held in sibling `configuration` / `observation` objects so a declared
promise can never be printed as an observed result.
"""
import re


def project_warning(raw, capture_sha256, bundle, contract_sha256, inspect_capture):
    """Project complete central warning reports into the admitted Genesis event.

    The caller must obtain the bundle through CandidateEnvironment.admit_genesis and the capture
    inspector from the layer that owns the capture format. Capture integrity does not authenticate
    the producer or establish a common clock. No event is emitted for incomplete rounds.
    """
    if not (isinstance(contract_sha256, str)
            and re.fullmatch(r"sha256:[0-9a-f]{64}", contract_sha256)
            and bundle.contract_digest == contract_sha256):
        raise ValueError("Genesis contract pin mismatch")
    member = bundle.member("warning")
    if not (member.get("kind") == "event" and member.get("type") == "bool"
            and member.get("unit") == "1"
            and member.get("meaning") == "simulated-obstacle-warning"):
        raise ValueError("Genesis warning contract mismatch")
    capture = inspect_capture(raw, capture_sha256)
    events, refused = [], []
    for row in capture["rounds"]:
        if not row["all_zones_observed"]:
            refused.append({"sequence": row["sequence"], "reason": "INCOMPLETE_ROUND"})
            continue
        value = row["warning"]
        bundle.validate_member_value("warning", value, purpose="payload", quality="valid")
        events.append({"member": "warning", "sequence": row["sequence"],
                       "value": value, "quality": "valid"})
    return {"schema": "zarc.genesis-warning-projection/1",
            "contract_sha256": contract_sha256, "capture_sha256": capture_sha256,
            "events": events, "refused": refused,
            "producer_authenticity": "NOT_ESTABLISHED",
            "clock": "CAPTURE_SEQUENCE_ONLY", "acceptance": "NOT RUN"}


#: The four states Z-WP08 §7 requires to stay distinct. They are a **provenance** axis and not the
#: contract's `quality` axis: a recorded capture can hold an unavailable value, and a synthetic frame
#: cannot be made true by a good quality code. `simulation/typed_observation.py:14` carries a
#: different, older vocabulary (`runtime`/`simulated`/`fixture`/`demo`) for a different profile; the
#: two are deliberately not merged here, and no token of one is accepted where the other is named.
PROVENANCE_STATES = ("live", "recorded", "synthetic", "unavailable")

#: The Studio-facing shape. Distinct from `project_warning`'s event list so a consumer that pins the
#: older schema is not quietly handed a different document.
STUDIO_SCHEMA = "zarc.oaif6-studio-observation/1"

_NINE = ("unit", "meaning", "quality", "source_id", "run_id", "sequence", "clock", "epoch",
         "provenance")

_NATIVE_SCALARS = {
    "bool": (bool,), "uint8": (int,), "uint16": (int,), "uint32": (int,), "uint64": (int,),
    "int8": (int,), "int16": (int,), "int32": (int,), "int64": (int,),
    "float32": (float, int), "float64": (float, int),
}

#: A run/source identity is a bounded token, not free text: Studio joins on it, so a permissive
#: grammar here would let two spellings of one source look like two sources.
IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}")
#: A bounded, positive integer generation counter -- the `epoch` of an observation identity, not a
#: wall-clock instant. Held well inside the Edition 6 safe-integer ceiling so an envelope can never
#: carry an epoch a downstream projection would have to refuse.
EPOCH_MAX = 2**53 - 1


def _native(value, declared: str, where: str):
    """Refuse a value whose Python type cannot state the contract's declared type.

    A `bool` is not an integer here even though Python says otherwise: admitting one into a
    `uint16` field is how a true/false flag becomes 1 and is later read as a distance. A float into
    an integer field is refused for the same reason in the other direction -- it is the silent
    narrowing Z-WP08 §7 names. `float32`/`float64` accept an exact `int` because that is a lossless
    widening, and the candidate module re-checks the representable value.
    """
    if declared not in _NATIVE_SCALARS:
        raise ValueError(f"{where}: declared member type {declared!r} is outside the scalar types"
                         " this projection states; refusing rather than assuming a representation")
    allowed = _NATIVE_SCALARS[declared]
    if type(value) is bool and bool not in allowed:
        raise ValueError(f"{where}: a bool cannot stand in for the declared {declared} field")
    if type(value) not in allowed:
        raise ValueError(f"{where}: value is {type(value).__name__} against the declared {declared}")
    if type(value) is float and float not in allowed:
        raise ValueError(f"{where}: a float would narrow the declared {declared} field")
    return value


def studio_observation(raw, capture_sha256, bundle, contract_sha256, inspect_capture, *,
                      run_id, source_id, epoch, provenance, member="warning",
                      observed_scope=None):
    """Project retained Genesis capture bytes into one complete Studio-facing observation record.

    Everything a Studio panel needs in order to state what it is looking at, without reading ZARC
    source, and with the two axes the mandate keeps apart held in sibling objects:

    * ``configuration`` -- what the admitted contract *declares* (kind, type, unit, meaning, access,
      the member's own quality vocabulary) plus the digests that identify that declaration. Nothing
      here is an execution result.
    * ``observation`` -- what the retained bytes *carried*, one row per round, each row naming its
      sequence, value, quality, epoch and clock. A zone that reported nothing carries ``None``.

    The rules that make a false claim impossible, rather than merely unlikely:

    1. **Unit and meaning come from the contract, never from the capture.** `genesis_capture` decodes
       bytes; it has no business saying what a number means. They are read off
       ``bundle.member(member)`` and carried on every row, so the value that crossed the layer still
       names where it came from.
    2. **A retained capture cannot be live.** `provenance="live"` is refused by name on this route.
       ``recorded`` asserts retained bytes pinned by digest; ``synthetic`` is what the in-test byte
       streams actually are and must be said when they are used.
    3. **No implicit zero, and no invented clock.** An unavailable zone is ``value: None`` with
       ``quality: "unavailable"``, never ``False``/``0``. The capture codec reports
       ``clock_order: "SEQUENCE_ONLY"``, so the clock identity this record may assert is
       ``CAPTURE_SEQUENCE_ONLY`` and nothing more; it is copied, not chosen.
    4. **Integrity is not authenticity.** ``producer_authenticity`` stays ``NOT_ESTABLISHED``: a
       matching digest proves the bytes are the bytes, not that a real zone produced them.
    """
    if not (isinstance(contract_sha256, str)
            and re.fullmatch(r"sha256:[0-9a-f]{64}", contract_sha256)
            and bundle.contract_digest == contract_sha256):
        raise ValueError("Genesis contract pin mismatch")
    # The bundle pin is what makes "the unit here is the one upstream declared" checkable a month
    # from now. Reading it with a fallback would let a stub bundle produce a Studio record that looks
    # attributable and is not, so it is required in the same shape as the contract pin.
    bundle_sha256 = getattr(bundle, "bundle_digest", None)
    if not (isinstance(bundle_sha256, str) and re.fullmatch(r"sha256:[0-9a-f]{64}", bundle_sha256)):
        raise ValueError("the admitted bundle carries no sha256 digest pin; a Studio record that"
                         " cannot name which bundle declared this unit and meaning is refused")
    if not (isinstance(run_id, str) and IDENTITY.fullmatch(run_id)
            and isinstance(source_id, str) and IDENTITY.fullmatch(source_id)
            and run_id != source_id):
        raise ValueError("distinct run and source identities required")
    if type(epoch) is not int or isinstance(epoch, bool) or epoch < 1 or epoch > EPOCH_MAX:
        raise ValueError(f"epoch {epoch!r}: expected an integer count in 1..{EPOCH_MAX}")
    if provenance not in PROVENANCE_STATES:
        raise ValueError(f"provenance {provenance!r}: expected one of {PROVENANCE_STATES}")
    if provenance == "live":
        raise ValueError("a retained capture is not a live source: state live provenance on a path"
                         " that reads a running provider, not on bytes already closed")
    if provenance == "unavailable":
        raise ValueError("unavailability is a per-row quality; a whole record is not unavailable"
                         " merely because some rows are")

    declaration = bundle.member(member)
    if declaration.get("kind") != "event":
        raise ValueError(f"member {member!r} is a {declaration.get('kind')!r}:"
                         " the Genesis capture codec yields completed rounds, i.e. events")
    for field in ("type", "unit", "meaning"):
        value = declaration.get(field)
        if not (isinstance(value, str) and value):
            raise ValueError(f"member {member!r} declares no {field}:"
                             " a Studio record without an exact unit and meaning is refused, not"
                             " published with a blank")
    vocabulary = declaration.get("quality")
    if not (isinstance(vocabulary, list) and vocabulary
            and all(isinstance(state, str) and state for state in vocabulary)):
        raise ValueError(f"member {member!r} declares no quality vocabulary")
    if "unavailable" not in vocabulary:
        raise ValueError(f"member {member!r} quality vocabulary {vocabulary!r} cannot state an"
                         " unavailable observation; an absent value would have no lawful name")

    capture = inspect_capture(raw, capture_sha256)
    if capture.get("producer_authenticity") != "NOT_ESTABLISHED":
        raise ValueError("the capture codec stopped reporting its own authenticity limit")
    clock = capture.get("clock_order")
    if not (isinstance(clock, str) and clock):
        raise ValueError("the capture codec declared no clock order; a record cannot name one")

    events, refused, zone_rows = [], [], []
    for row in capture["rounds"]:
        sequence = row["sequence"]
        if type(sequence) is not int or isinstance(sequence, bool) or sequence < 1:
            raise ValueError(f"round sequence {sequence!r}: the capture codec emitted a sequence it"
                             " cannot have decoded")
        zones = []
        for zone in row["zones"]:
            button = zone["button"]
            quality = zone["quality"]
            if quality not in vocabulary:
                raise ValueError(f"zone {zone['id']!r} quality {quality!r} is outside the declared"
                                 " vocabulary")
            if (button is None) != (quality == "unavailable"):
                raise ValueError(
                    f"zone {zone['id']!r} at sequence {sequence}: quality {quality!r} against a"
                    f" value of {button!r}; an unavailable reading carries no value and a present"
                    " reading is never merely a quality claim")
            if button is not None:
                # The capture grammar decodes a zone button as the integer 0 or 1, so it is checked
                # as an integer. Naming it `bool` here would be the projection inventing a type the
                # codec does not produce.
                _native(button, "uint8", f"zone {zone['id']!r}")
                if button not in (0, 1):
                    raise ValueError(f"zone {zone['id']!r} button {button!r}: the capture grammar"
                                     " admits 0 or 1 and nothing else")
            zones.append({"id": zone["id"], "button": button, "quality": quality,
                          "led": zone.get("led"), "unit": "1", "meaning": "zone-button-state",
                           "declarative_basis": "CAPTURE_CODEC_ONLY_NOT_A_CONTRACT_MEMBER",
                           "sequence": sequence, "epoch": epoch, "clock": clock,
                           "source_id": source_id, "run_id": run_id,
                           "provenance": provenance})
        zone_rows.extend(zones)
        if not row["all_zones_observed"]:
            refused.append({"sequence": sequence, "reason": "INCOMPLETE_ROUND",
                            "member": member, "value": None, "quality": "unavailable",
                            "unit": declaration["unit"], "meaning": declaration["meaning"],
                            "epoch": epoch, "clock": clock, "source_id": source_id,
                            "run_id": run_id, "provenance": provenance})
            continue
        value = _native(row["warning"], declaration["type"], f"round {sequence}")
        bundle.validate_member_value(member, value, purpose="payload", quality="valid")
        events.append({"member": member, "sequence": sequence, "value": value,
                       "quality": "valid", "unit": declaration["unit"],
                       "meaning": declaration["meaning"], "epoch": epoch, "clock": clock,
                       "source_id": source_id, "run_id": run_id, "provenance": provenance})

    # Every row that leaves this function is Studio-facing, including the per-zone rows. Sweeping only
    # the event list would let a zone row reach a panel with no run or source on it, which is the
    # exact incompleteness this envelope exists to remove -- so the check covers all three lists.
    for row in events + refused + zone_rows:
        for field in _NINE:
            if row.get(field) is None:
                raise ValueError(f"projected row at sequence {row['sequence']} carries no {field}")

    return {
        "schema": STUDIO_SCHEMA,
        "member": member,
        "run_id": run_id,
        "source_id": source_id,
        "configuration": {
            "axis": "DECLARED_CONFIGURATION_NOT_OBSERVED_EXECUTION",
            "bundle_sha256": bundle_sha256,
            "contract_sha256": contract_sha256,
            "declaration": {"member": member, "kind": declaration["kind"],
                            "type": declaration["type"], "unit": declaration["unit"],
                            "meaning": declaration["meaning"],
                            "access": declaration.get("access"),
                            "quality_vocabulary": list(vocabulary)},
            "capture_sha256": capture_sha256,
            "provenance": provenance,
        },
        "observation": {
            "axis": "OBSERVED_EXECUTION_NOT_DECLARED_CONFIGURATION",
            "epoch": epoch, "clock": clock, "run_id": run_id, "source_id": source_id,
            "events": events, "refused": refused,
            "rounds_retained": len(capture["rounds"]),
            "rounds_projected": len(events), "rounds_refused": len(refused),
            "zones": zone_rows,
            "absent_is_not_zero": True,
            "trailing_round_incomplete": capture["trailing_round_incomplete"],
        },
        "provenance": {
            "state": provenance,
            "capture_integrity": "PINNED_SHA256_VERIFIED",
            "producer_authenticity": "NOT_ESTABLISHED",
            "identity_preserved_across_layers": True,
            "source_layer": "engineering.simulation.genesis_capture",
            "declaring_layer": "contract/edition6 (pinned OAIF candidate)",
            "projection_layer": "engineering.integration.oaif.edition6_capture_projection",
            "observed_scope": observed_scope or capture.get(
                "observed_scope", "CAPTURED_CENTRAL_UDP_REPORTS_NOT_INDEPENDENT_GPIO_READBACK"),
        },
        "limitations": [
            "Configuration and execution are sibling objects and are never merged into one field.",
            "The clock named here is the capture codec's own sequence order, not a synchronised"
            " time source; no cross-clock alignment is asserted.",
            # Phrased so the negative scan in tests/test_edition6_observation_identity.py can keep
            # its literal ban on hardware-observation wording while this disclaimer stays present:
            # the same module requires "authored in a test" to appear here (line 210) and forbids
            # "observed on hardware" anywhere in the record (line 837).
            "A value reported on the synthetic provenance state was authored in a test; no"
            " hardware observation backs it.",
        ],
        "producer_authenticity": "NOT_ESTABLISHED",
        "clock": clock,
        "acceptance": "NOT RUN",
    }
