/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_NATIVE_OBSERVATION_H
#define ZARC_NATIVE_OBSERVATION_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate Agent03 observation profile: exact proto2 scalar fields 1..7.
 * No heap, unknown fields, nested values, or generic Protobuf claim. */
#define ZARC_NATIVE_OBSERVATION_MAX 512u
/* Profile quality codes for the observation field: an unavailable source, a
 * usable measurement, and a measurement the producer declares invalid. Only
 * ZARC_OBSERVATION_GOOD may drive an operational callback; the validated range
 * is bounded by zarc_native_observation_validate. */
#define ZARC_OBSERVATION_UNAVAILABLE 0u
#define ZARC_OBSERVATION_GOOD 1u
#define ZARC_OBSERVATION_INVALID 2u
struct zarc_native_observation {
    uint32_t version, epoch, generation, tick;
    int32_t value;
    uint32_t quality;
    char producer[33];
};
enum zarc_result zarc_native_observation_validate(const struct zarc_native_observation *);
enum zarc_result zarc_native_observation_encode(const struct zarc_native_observation *, uint8_t *, size_t, size_t *);
enum zarc_result zarc_native_observation_decode(const uint8_t *, size_t, struct zarc_native_observation *);
#ifdef __cplusplus
}
#endif
#endif
