/* SPDX-License-Identifier: Apache-2.0 */
#include <stdio.h>
#include "zarc/sensor_sample.h"

#define CHECK(x) do { if (!(x)) { printf("ZARC-SENSOR-SAMPLE FAIL line %d\n",__LINE__); return 1; } } while (0)

int main(void)
{
    struct zarc_sensor_sample sample = {0};
    sample.unit = 7;
    sample.calibration = 0xA1B2C3D4u;
    sample.epoch = 9;
    sample.tick_ms = 123456;
    sample.value = -2500;
    sample.kind = ZARC_SENSOR_ANALOG;
    sample.quality = ZARC_SENSOR_QUALITY_GOOD;
    CHECK(zarc_sensor_validate(&sample) == ZARC_OK);

    uint8_t record[ZARC_SENSOR_RECORD];
    size_t length = 0;
    CHECK(zarc_sensor_encode(&sample, record, sizeof record, &length) == ZARC_OK);
    CHECK(length == ZARC_SENSOR_RECORD);
    CHECK(record[0] == ZARC_SENSOR_RECORD_VERSION);

    struct zarc_sensor_sample decoded = {0};
    CHECK(zarc_sensor_decode(record, length, &decoded) == ZARC_OK);
    CHECK(decoded.unit == 7);
    CHECK(decoded.calibration == 0xA1B2C3D4u);
    CHECK(decoded.epoch == 9);
    CHECK(decoded.tick_ms == 123456);
    CHECK(decoded.value == -2500);
    CHECK(decoded.kind == ZARC_SENSOR_ANALOG);
    CHECK(decoded.quality == ZARC_SENSOR_QUALITY_GOOD);
    CHECK(zarc_sensor_usable(&decoded));

    decoded.quality = ZARC_SENSOR_QUALITY_UNAVAILABLE;
    CHECK(!zarc_sensor_usable(&decoded));
    decoded.quality = ZARC_SENSOR_QUALITY_INVALID;
    CHECK(!zarc_sensor_usable(&decoded));

    record[5] ^= 0x01u;
    struct zarc_sensor_sample rejected = {0};
    CHECK(zarc_sensor_decode(record, sizeof record, &rejected) == ZARC_INVALID);
    CHECK(rejected.unit == 0);
    record[5] ^= 0x01u;
    CHECK(zarc_sensor_decode(record, sizeof record - 1u, &decoded) ==
        ZARC_INVALID);
    CHECK(zarc_sensor_decode(record, sizeof record, &decoded) == ZARC_OK);

    struct zarc_sensor_sample invalid = sample;
    invalid.unit = 0;
    CHECK(zarc_sensor_validate(&invalid) == ZARC_INVALID);
    invalid = sample;
    invalid.kind = 9;
    CHECK(zarc_sensor_validate(&invalid) == ZARC_INVALID);
    invalid = sample;
    invalid.quality = 7;
    CHECK(zarc_sensor_validate(&invalid) == ZARC_INVALID);

    uint8_t small[10];
    length = 123;
    CHECK(zarc_sensor_encode(&sample, small, sizeof small, &length) ==
        ZARC_INVALID);
    CHECK(length == 0);
    printf("ZARC-SENSOR-SAMPLE PASS\n");
    return 0;
}
