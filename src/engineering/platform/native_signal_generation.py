# SPDX-License-Identifier: MIT
"""Generate a bounded receive-only native decoder from admitted DBC inputs."""
from decimal import Decimal
from fractions import Fraction
import hashlib
import re

from engineering.local_exchange.serialization import sha256_object
from .signal_migration import migrate_dbc

LIMIT = (1 << 63) - 1
PREAMBLE = """/* SPDX-License-Identifier: MIT */
/* Generated receive-only integer decoder. No transmit or effect authority. */
#ifndef ZARC_MIGRATED_SIGNALS_H
#define ZARC_MIGRATED_SIGNALS_H
#include <stddef.h>
#include <stdint.h>
#include <string.h>

enum zarc_migrated_quality { ZARC_MIGRATED_AVAILABLE, ZARC_MIGRATED_INVALID,
    ZARC_MIGRATED_OUT_OF_RANGE, ZARC_MIGRATED_NO_MATCH };
struct zarc_migrated_signal {
    const char *name;
    uint16_t frame_id;
    uint8_t bytes,start,width,is_signed,decimal_places;
    int64_t factor,offset,minimum,maximum,initial_raw,invalid_raw;
};
struct zarc_migrated_value {
    enum zarc_migrated_quality quality;
    int64_t raw,scaled;
    uint8_t decimal_places;
};
"""
DECODER = """
static inline struct zarc_migrated_value zarc_migrated_decode(
    const char *name,uint16_t frame_id,const uint8_t *payload,size_t length)
{
    struct zarc_migrated_value out={ZARC_MIGRATED_NO_MATCH,0,0,0};
    if (!name || !payload) return out;
    for (size_t i=0;i<sizeof zarc_migrated_signals/sizeof zarc_migrated_signals[0];++i) {
        const struct zarc_migrated_signal *s=&zarc_migrated_signals[i];
        if (strcmp(s->name,name) || s->frame_id!=frame_id || length!=s->bytes) continue;
        uint64_t bits=0;
        for (size_t byte=0;byte<length;++byte) bits|=(uint64_t)payload[byte]<<(8u*byte);
        const uint64_t mask=(UINT64_C(1)<<s->width)-1u;
        uint64_t field=(bits>>s->start)&mask;
        int64_t raw=(int64_t)field;
        if (s->is_signed && (field&(UINT64_C(1)<<(s->width-1u))))
            raw-=(int64_t)(UINT64_C(1)<<s->width);
        out.raw=raw;
        out.decimal_places=s->decimal_places;
        if (raw==s->invalid_raw) {
            out.quality=ZARC_MIGRATED_INVALID;
            return out;
        }
        /* The generator proves that both product and sum fit int64_t for
         * every representable raw value. Configuration is immutable. */
        const int64_t scaled=raw*s->factor+s->offset;
        if (scaled<s->minimum || scaled>s->maximum) {
            out.quality=ZARC_MIGRATED_OUT_OF_RANGE;
            return out;
        }
        out.scaled=scaled;
        out.quality=ZARC_MIGRATED_AVAILABLE;
        return out;
    }
    return out;
}
#endif
"""


def _literal(value):
    if not -LIMIT <= value <= LIMIT:
        raise ValueError("outside signed native numeric range")
    return ("-INT64_C(%d)" % -value) if value < 0 else ("INT64_C(%d)" % value)


def _row(signal):
    decimals = [Decimal(signal[field]) for field in
                ("factor_decimal", "offset_decimal", "minimum_decimal", "maximum_decimal")]
    places = max(0, *(-v.as_tuple().exponent for v in decimals))
    if places > 12:
        raise ValueError("outside native decimal scale bound")
    multiplier = 10**places
    integers = [Fraction(v)*multiplier for v in decimals]
    if any(v.denominator != 1 for v in integers):
        raise ValueError("inexact native scale")
    factor, offset, minimum, maximum = map(int, integers)
    width = signal["width_bits"]
    lo, hi = (-(1<<(width-1)), (1<<(width-1))-1) if signal["signed"] else (0, (1<<width)-1)
    for endpoint in (lo, hi):
        _literal(endpoint*factor)
        _literal(endpoint*factor+offset)
    constants = [factor, offset, minimum, maximum, signal["initial_raw"], signal["invalid_raw"]]
    return ('    {"%s",%du,%du,%du,%du,%du,%du,%s},' %
            (signal["native_id"], signal["frame_id"], signal["frame_length_bytes"],
             signal["start_bit"], width, int(signal["signed"]), places,
             ",".join(_literal(v) for v in constants)))


def generate_native_dbc(raw, *, expected_source_sha256, allocation, expected_allocation_sha256):
    """Repeat migration from pinned source; never admit a caller-edited result.

    Return generated immutable C data and decoder only if every signal is
    representable using the selected int64 fixed-point contract. Values
    with invalid quality never become usable scaled observations.
    """
    migration = migrate_dbc(raw, expected_source_sha256=expected_source_sha256,
                            allocation=allocation, expected_allocation_sha256=expected_allocation_sha256)
    losses = list(migration["losses"])
    rows = []
    if migration["translation_result"] == "CANDIDATE":
        for signal in migration["candidate_configuration"]["signals"]:
            try:
                rows.append(_row(signal))
            except ValueError as exc:
                losses.append({"signal": signal["native_id"], "reason": str(exc)})
    header = None
    if not losses and rows:
        header = (PREAMBLE + "static const struct zarc_migrated_signal zarc_migrated_signals[]={\n"
                  + "\n".join(rows) + "\n};\n" + DECODER).encode("ascii")
    report = {"schema": "zarc.native-dbc-generation/1",
              "migration_report_sha256": migration["report_sha256"],
              "source_sha256": expected_source_sha256,
              "allocation_sha256": expected_allocation_sha256,
              "header_sha256": hashlib.sha256(header).hexdigest() if header else None,
              "signal_count": len(rows) if header else 0, "losses": losses,
              "generation_result": "CANDIDATE" if header else "HOLD",
              "native_build": "NOT RUN", "control_authority": False, "acceptance": "NOT RUN"}
    return {"record": report, "record_sha256": sha256_object(report), "header": header}
