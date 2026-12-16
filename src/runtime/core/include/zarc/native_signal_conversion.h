/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_NATIVE_SIGNAL_CONVERSION_H
#define ZARC_NATIVE_SIGNAL_CONVERSION_H
#include "zarc/native_observation.h"

/* Selected scalar profile. Trusted mapping compiler supplies the bounded
 * reduced affine transform: target_raw=(source_raw*gain+offset)/denominator.
 * Unit IDs are local configured identities, not a standardized unit catalog.
 * This API neither authenticates the mapping nor authorizes physical output. */
struct zarc_signal_representation {
    uint32_t unit;
    int32_t scale_numerator, scale_denominator;
};
enum zarc_signal_conversion_status {
    ZARC_SIGNAL_EXACT, ZARC_SIGNAL_ROUNDED, ZARC_SIGNAL_SATURATED,
    ZARC_SIGNAL_OUT_OF_RANGE, ZARC_SIGNAL_UNAVAILABLE, ZARC_SIGNAL_INVALID
};
struct zarc_signal_mapping {
    struct zarc_signal_representation source,target;
    int32_t gain,offset,denominator,minimum,maximum;
    bool saturate;
};
struct zarc_signal_conversion {
    struct zarc_native_observation observation;
    struct zarc_signal_representation representation;
    enum zarc_signal_conversion_status status;
};
static inline bool zarc_signal_representation_valid(const struct zarc_signal_representation *r)
{
    return r && r->unit && r->scale_numerator>0 && r->scale_denominator>0;
}
static inline enum zarc_result zarc_native_signal_convert(
    const struct zarc_native_observation *input,
    const struct zarc_signal_representation *source,
    const struct zarc_signal_mapping *mapping,
    struct zarc_signal_conversion *out)
{
    if (!input || !out || !mapping || !zarc_signal_representation_valid(source) ||
        !zarc_signal_representation_valid(&mapping->source) ||
        !zarc_signal_representation_valid(&mapping->target) ||
        !mapping->gain || mapping->denominator<=0 || mapping->minimum>mapping->maximum)
        return ZARC_INVALID;
    if (source->unit!=mapping->source.unit ||
        source->scale_numerator!=mapping->source.scale_numerator ||
        source->scale_denominator!=mapping->source.scale_denominator)
        return ZARC_INCOMPATIBLE;
    const enum zarc_result valid=zarc_native_observation_validate(input);
    if (valid!=ZARC_OK) return valid;
    struct zarc_signal_conversion result;
    result.observation=*input;
    result.representation=mapping->target;
    if (input->quality!=ZARC_OBSERVATION_GOOD) {
        result.observation.value=0;
        result.status=input->quality==ZARC_OBSERVATION_UNAVAILABLE
            ?ZARC_SIGNAL_UNAVAILABLE:ZARC_SIGNAL_INVALID;
    } else {
        /* All operands are int32_t; products plus offset fit int64_t.
         * Range checks use exact numerator before any rounding. */
        const int64_t n=(int64_t)input->value*mapping->gain+mapping->offset;
        const int64_t d=mapping->denominator;
        if (n<(int64_t)mapping->minimum*d || n>(int64_t)mapping->maximum*d) {
            if (mapping->saturate) {
                result.observation.value=n<(int64_t)mapping->minimum*d?
                    mapping->minimum:mapping->maximum;
                result.status=ZARC_SIGNAL_SATURATED;
            } else {
                result.observation.value=0;
                result.observation.quality=ZARC_OBSERVATION_INVALID;
                result.status=ZARC_SIGNAL_OUT_OF_RANGE;
            }
        } else {
            int64_t q=n/d;
            const int64_t rem=n%d;
            if (rem && 2*(rem<0?-rem:rem)>=d) q+=n<0?-1:1;
            result.observation.value=(int32_t)q;
            result.status=rem?ZARC_SIGNAL_ROUNDED:ZARC_SIGNAL_EXACT;
        }
    }
    *out=result;
    return ZARC_OK;
}
#endif
