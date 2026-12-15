/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_FIXTURE_OBSERVATION_H
#define ZARC_FIXTURE_OBSERVATION_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

#include "generated/observation_contract.h"

typedef struct {
    uint32_t version, epoch, generation, tick, quality;
    int32_t value;
    /* Generated ZARC_OBS_ORIGIN_* identity. Zero is inadmissible, so a
     * zero-initialized record can never claim an origin implicitly. */
    uint8_t origin;
    uint8_t producer_length;
    uint8_t producer[ZARC_OBS_PRODUCER_MAX];
} zarc_observation;

typedef enum { ZARC_OBS_PROTOBUF = 1, ZARC_OBS_CBOR = 2, ZARC_OBS_JSON = 3 } zarc_obs_binding;
typedef enum { ZARC_OBS_OK = 0, ZARC_OBS_INVALID = 1, ZARC_OBS_LIMIT = 2 } zarc_obs_result;

/* Caller owns all buffers. No raw struct wire ABI, heap, or persistent state.
 * On failure destination bytes and output length are unchanged. Buffers and
 * length pointer must not overlap. The struct is a native API type only. */
zarc_obs_result zarc_obs_encode(zarc_obs_binding binding, const zarc_observation *record,
                                uint8_t *output, size_t capacity, size_t *written);
zarc_obs_result zarc_obs_decode(zarc_obs_binding binding, const uint8_t *input,
                                size_t length, zarc_observation *record);
#ifdef __cplusplus
}
#endif
#endif
