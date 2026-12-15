/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/sensor_sample.h"

static uint16_t crc16(const uint8_t *data, size_t length)
{
    uint16_t crc = 0xFFFFu;
    for (size_t index = 0; index < length; ++index) {
        crc ^= (uint16_t)((uint16_t)data[index] << 8);
        for (uint32_t bit = 0; bit < 8u; ++bit)
            crc = (crc & 0x8000u) ? (uint16_t)((crc << 1) ^ 0x1021u)
                                  : (uint16_t)(crc << 1);
    }
    return crc;
}

static void put32(uint8_t *data, uint32_t value)
{
    data[0] = (uint8_t)value;
    data[1] = (uint8_t)(value >> 8);
    data[2] = (uint8_t)(value >> 16);
    data[3] = (uint8_t)(value >> 24);
}

static uint32_t get32(const uint8_t *data)
{
    return (uint32_t)data[0] | ((uint32_t)data[1] << 8) |
        ((uint32_t)data[2] << 16) | ((uint32_t)data[3] << 24);
}

enum zarc_result zarc_sensor_validate(const struct zarc_sensor_sample *sample)
{
    if (!sample) return ZARC_INVALID;
    if (sample->kind > (uint8_t)ZARC_SENSOR_ENVIRONMENTAL) return ZARC_INVALID;
    if (sample->quality > (uint8_t)ZARC_SENSOR_QUALITY_INVALID) return ZARC_INVALID;
    if (!sample->unit || !sample->calibration) return ZARC_INVALID;
    return ZARC_OK;
}

enum zarc_result zarc_sensor_encode(const struct zarc_sensor_sample *sample,
    uint8_t *record, size_t capacity, size_t *length)
{
    if (!sample || !record || !length) return ZARC_INVALID;
    *length = 0;
    if (capacity < ZARC_SENSOR_RECORD) return ZARC_INVALID;
    if (zarc_sensor_validate(sample) != ZARC_OK) return ZARC_INVALID;
    record[0] = ZARC_SENSOR_RECORD_VERSION;
    record[1] = sample->kind;
    record[2] = sample->quality;
    record[3] = 0;
    put32(record + 4, sample->unit);
    put32(record + 8, sample->calibration);
    put32(record + 12, sample->epoch);
    put32(record + 16, sample->tick_ms);
    put32(record + 20, (uint32_t)sample->value);
    const uint16_t check = crc16(record, ZARC_SENSOR_RECORD - 2u);
    record[ZARC_SENSOR_RECORD - 2u] = (uint8_t)check;
    record[ZARC_SENSOR_RECORD - 1u] = (uint8_t)(check >> 8);
    *length = ZARC_SENSOR_RECORD;
    return ZARC_OK;
}

enum zarc_result zarc_sensor_decode(const uint8_t *record, size_t length,
    struct zarc_sensor_sample *sample)
{
    if (!record || !sample) return ZARC_INVALID;
    if (length != ZARC_SENSOR_RECORD) return ZARC_INVALID;
    if (record[0] != ZARC_SENSOR_RECORD_VERSION || record[3] != 0)
        return ZARC_INVALID;
    const uint16_t stored = (uint16_t)(record[ZARC_SENSOR_RECORD - 2u] |
        ((uint16_t)record[ZARC_SENSOR_RECORD - 1u] << 8));
    if (crc16(record, ZARC_SENSOR_RECORD - 2u) != stored) return ZARC_INVALID;
    struct zarc_sensor_sample decoded = {0};
    decoded.kind = record[1];
    decoded.quality = record[2];
    decoded.unit = get32(record + 4);
    decoded.calibration = get32(record + 8);
    decoded.epoch = get32(record + 12);
    decoded.tick_ms = get32(record + 16);
    decoded.value = (int32_t)get32(record + 20);
    if (zarc_sensor_validate(&decoded) != ZARC_OK) return ZARC_INVALID;
    *sample = decoded;
    return ZARC_OK;
}

bool zarc_sensor_usable(const struct zarc_sensor_sample *sample)
{
    if (zarc_sensor_validate(sample) != ZARC_OK) return false;
    return sample->quality == (uint8_t)ZARC_SENSOR_QUALITY_GOOD;
}
