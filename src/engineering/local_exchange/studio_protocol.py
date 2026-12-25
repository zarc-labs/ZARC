"""Published provider-bridge protocol advertisement and its negotiation rule.

Studio's runtime supervisor inspects this checkout to build provider
descriptors. It previously stamped a protocol version the checkout never
stated, so a mismatch could not be observed (audit CROSS-REV-000001). This
module is the single ZARC-side definition of the advertised version, the
supported range and the compatibility rule. The published advertisement is
``interfaces/schemas/studio-bridge/provider-protocol.json``; the Studio
supervisor reads that same document, so a revision cannot advertise one number
to the discovery payload and another to its own refusal path.

The advertised range states only what this revision has actually exercised. It
is deliberately not widened on the assumption that future revisions will work.
"""
# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import re

from engineering.output_policy import checkout_root

ROOT = checkout_root(__file__)
ADVERTISEMENT_PATH = (ROOT / "interfaces" / "schemas" / "studio-bridge"
                      / "provider-protocol.json")
MAX_BYTES = 4096
SCHEMA = "zarc.studio-provider-bridge-protocol/1"
RULE = "exact_major_within_supported_range"
SEMVER = re.compile(r"\A(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\Z")
FIELDS = ("schema", "protocol_version", "protocol_supported", "compatibility",
          "scope", "acceptance")
RANGE_FIELDS = ("minimum", "maximum")
STATES = ("compatible", "incompatible", "absent", "invalid")


def _refuse(message):
    raise ValueError("provider-bridge protocol advertisement " + message)


def _pairwise(repeated):
    """Collect duplicate keys instead of letting the last value silently win.

    The reporter is a list, because an exception raised inside a JSON object hook
    is rewritten by the decoder and the offending field name would be lost.
    """
    def report(pairs):
        seen = set()
        for key in (name for name, _ in pairs):
            if key in seen and key not in repeated:
                repeated.append(key)
            seen.add(key)
        return dict(pairs)
    return report


def _version(text, field):
    if type(text) is not str or not SEMVER.match(text):
        _refuse("states " + field + " that is not a major.minor.patch version")
    return tuple(int(part) for part in text.split("."))


def advertisement(path=ADVERTISEMENT_PATH):
    """Return the validated published advertisement; a damaged one is never repaired."""
    path = Path(path)
    try:
        raw = path.read_bytes()
    except OSError:
        _refuse("cannot be read from " + str(path))
    if len(raw) > MAX_BYTES:
        _refuse("document exceeds " + str(MAX_BYTES) + " bytes")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        _refuse("document is not valid UTF-8")
    repeated = []
    try:
        document = json.loads(text, object_pairs_hook=_pairwise(repeated))
    except ValueError:
        _refuse("document is not valid JSON")
    if repeated:
        _refuse("repeats the field " + repeated[0])
    if type(document) is not dict:
        _refuse("document is not a JSON object")
    if set(document) != set(FIELDS):
        missing = sorted(set(FIELDS) - set(document))
        unknown = sorted(set(document) - set(FIELDS))
        _refuse("declared fields differ (missing " + ", ".join(missing)
                + ", unknown " + ", ".join(unknown) + ")")
    if document["schema"] != SCHEMA:
        _refuse("declares an unexpected schema identifier")
    if document["compatibility"] != RULE:
        _refuse("declares a rule other than " + RULE)
    if document["acceptance"] != "NOT RUN":
        _refuse("claims an acceptance other than NOT RUN")
    if type(document["scope"]) is not str or not 1 <= len(document["scope"]) <= 400:
        _refuse("scope must be a bounded description")
    bounds = document["protocol_supported"]
    if type(bounds) is not dict or set(bounds) != set(RANGE_FIELDS):
        _refuse("protocol_supported must state exactly minimum and maximum")
    minimum = _version(bounds["minimum"], "an unsupported minimum")
    maximum = _version(bounds["maximum"], "an unsupported maximum")
    if minimum > maximum:
        _refuse("supported minimum exceeds its maximum")
    if minimum[0] != maximum[0]:
        _refuse("supported range spans two major versions but requires an exact major match")
    version = _version(document["protocol_version"], "an invalid protocol_version")
    if not minimum <= version <= maximum:
        _refuse("protocol_version is outside its own supported range")
    return document


def advertise(path=ADVERTISEMENT_PATH):
    """The payload fields a Studio discover consumer is expected to receive."""
    document = advertisement(path)
    return {"protocol_version": document["protocol_version"],
            "protocol_supported": dict(document["protocol_supported"])}


def negotiate(version, supported=None):
    """Compare a counterpart version with the supported range.

    Every outcome is explicit. A counterpart that states no version is reported
    as ``absent`` and a counterpart that states something unusable as
    ``invalid``; neither is folded into an assumed compatible default, and
    neither is reported as the other.
    """
    if supported is None:
        bounds = advertisement()["protocol_supported"]
        supported = (bounds["minimum"], bounds["maximum"])
    if (type(supported) not in (tuple, list) or len(supported) != 2
            or any(type(item) is not str or not SEMVER.match(item) for item in supported)):
        _refuse("negotiation range must be two major.minor.patch versions")
    minimum = _version(supported[0], "range bound")
    maximum = _version(supported[1], "range bound")
    if minimum > maximum:
        _refuse("negotiation range minimum exceeds its maximum")
    if minimum[0] != maximum[0]:
        _refuse("negotiation range spans two major versions but requires an exact major match")
    if version is None:
        return {"state": "absent", "version": None,
                "reason": "counterpart advertised no protocol version"}
    if type(version) is not str or not SEMVER.match(version):
        return {"state": "invalid", "version": None,
                "reason": "advertised protocol version is not major.minor.patch"}
    actual = _version(version, "advertised")
    if actual[0] != minimum[0]:
        return {"state": "incompatible", "version": version,
                "reason": "major version " + str(actual[0]) + " is not the supported major "
                          + str(minimum[0])}
    if not minimum <= actual <= maximum:
        return {"state": "incompatible", "version": version,
                "reason": "version " + version + " is outside the supported range "
                          + supported[0] + " to " + supported[1]}
    return {"state": "compatible", "version": version,
            "reason": "exact major match inside the supported range"}
