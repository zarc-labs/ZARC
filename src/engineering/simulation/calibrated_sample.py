"""Typed sensor samples bound to a declared calibration identity (ZARC-ADOPT-002).

A converted observation only carries the units and scale allocated by its
conversion mapping. This module adds the calibration limb of the typed sensor
sample contract: every calibrated sample must declare the calibration record
identity it was produced under, and a sample without that identity is refused
instead of defaulting to a plausible-looking record.

The identity is a declared, structurally validated reference
(``zarc.calibration-identity/1``: record id, monotonic revision and provenance
digest). Resolving that reference against the admitted, versioned calibration
record store (``engineering.services.calibration_records``) and proving
acquisition-clock validity remain separate, cross-package obligations; this
module never infers them and grants no output authority. Physical analog,
digital, encoder and environmental fixture conformance is likewise not run
here.
"""
# SPDX-License-Identifier: Apache-2.0
import re
from copy import deepcopy

from .signal_conversion import convert_observation

CALIBRATION_SCHEMA = "zarc.calibration-identity/1"
SAMPLE_SCHEMA = "zarc.calibrated-sample/1"
MAX_REVISION = (1 << 32) - 1
_IDENTITY_FIELDS = ("record_id", "revision", "provenance_sha256")
_IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}")
_DIGEST = re.compile(r"[0-9a-f]{64}")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate_calibration(calibration):
    """Return a detached, exactly-shaped calibration identity or refuse it."""
    require(type(calibration) is dict, "calibration identity required")
    require(set(calibration) == set(_IDENTITY_FIELDS), "invalid calibration fields")
    require(type(calibration["record_id"]) is str
            and _IDENTITY.fullmatch(calibration["record_id"]) is not None,
            "invalid calibration record identity")
    revision = calibration["revision"]
    require(type(revision) is int and 1 <= revision <= MAX_REVISION,
            "calibration revision must be a positive monotonic integer")
    require(type(calibration["provenance_sha256"]) is str
            and _DIGEST.fullmatch(calibration["provenance_sha256"]) is not None,
            "calibration provenance digest required")
    return deepcopy(calibration)


def calibrated_sample(record, mapping, *, source_unit, calibration):
    """Convert a typed observation under a declared calibration identity.

    The calibration identity is validated before conversion, so a refused
    identity never produces a converted sample. The returned record keeps the
    observation metadata (producer, epoch, logical timestamp and quality) and
    the explicitly allocated units, and states that record-store resolution
    and physical qualification were not run.
    """
    identity = validate_calibration(calibration)
    converted = convert_observation(record, mapping, source_unit=source_unit)
    return {"schema": SAMPLE_SCHEMA, "unit": converted["unit"],
            "conversion": converted["conversion"], "calibration": identity,
            "observation": converted["observation"],
            "calibration_binding": "DECLARED_IDENTITY",
            "record_store_resolution": "NOT RUN",
            "acquisition_clock_validity": "NOT RUN",
            "physical_fixture_conformance": "NOT RUN",
            "acceptance": "NOT RUN"}
