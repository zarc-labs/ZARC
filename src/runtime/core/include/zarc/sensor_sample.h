/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_SENSOR_SAMPLE_H
#define ZARC_SENSOR_SAMPLE_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate typed sensor sample (ZARC-ADOPT-002). A sample carries its unit
 * identifier, calibration identity, boot epoch, capture tick, kind, quality
 * and scaled value. The canonical record is 26 bytes with a CRC-16 over the
 * value fields, so a corrupted or truncated record cannot be interpreted as a
 * usable measurement. A sample with quality other than GOOD is never usable,
 * which keeps disconnected or invalid sensors distinguishable from a zero
 * reading. */
#define ZARC_SENSOR_RECORD 26u
#define ZARC_SENSOR_RECORD_VERSION 1u

enum zarc_sensor_kind {
    ZARC_SENSOR_ANALOG = 0,
    ZARC_SENSOR_DIGITAL,
    ZARC_SENSOR_ENCODER,
    ZARC_SENSOR_ENVIRONMENTAL
};

enum zarc_sensor_quality {
    ZARC_SENSOR_QUALITY_UNAVAILABLE = 0,
    ZARC_SENSOR_QUALITY_GOOD = 1,
    ZARC_SENSOR_QUALITY_INVALID = 2
};

struct zarc_sensor_sample {
    uint32_t unit;
    uint32_t calibration;
    uint32_t epoch;
    uint32_t tick_ms;
    int32_t value;
    uint8_t kind;
    uint8_t quality;
};

enum zarc_result zarc_sensor_validate(const struct zarc_sensor_sample *sample);
enum zarc_result zarc_sensor_encode(const struct zarc_sensor_sample *sample,
    uint8_t *record, size_t capacity, size_t *length);
/* Decodes into a temporary and only publishes a valid record. */
enum zarc_result zarc_sensor_decode(const uint8_t *record, size_t length,
    struct zarc_sensor_sample *sample);
bool zarc_sensor_usable(const struct zarc_sensor_sample *sample);
#ifdef __cplusplus
}
#endif
#endif
