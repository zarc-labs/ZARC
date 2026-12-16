/* SPDX-License-Identifier: Apache-2.0 */
#include "environmental.h"
#include <stdio.h>
#define CHECK(x) do { if (!(x)) { fprintf(stderr, "environmental failure line %d\n", __LINE__); return 1; } } while (0)

static bool bad(const struct env_pair *p)
{
    return !zarc_sensor_usable(&p->temperature) && !zarc_sensor_usable(&p->humidity) &&
        !p->temperature_admission.valid && !p->humidity_admission.valid &&
        p->temperature.value == 0 && p->humidity.value == 0;
}
int main(void)
{
    const struct env_config cfg = {1, 7, 100, 4, 101, 102, 201, 202, 250, -500};
    struct env_context ctx = {0};
    struct env_pair p;
    CHECK(env_init(&ctx, &cfg) == ZARC_OK);
    CHECK(env_init(&ctx, &cfg) == ZARC_INVALID);
    struct env_frame f = {ENV_READY, 1, 10, 4, -1234500, 50200500};
    CHECK(env_project(&ctx, &f, 20, &p) == ZARC_OK && p.reason == ENV_ACCEPTED);
    CHECK(zarc_sensor_usable(&p.temperature) && zarc_sensor_usable(&p.humidity));
    CHECK(p.temperature.value == -985 && p.humidity.value == 49701);
    CHECK(p.temperature.unit == 101 && p.humidity.unit == 102 &&
          p.temperature.calibration == 201 && p.humidity.calibration == 202 &&
          p.temperature.epoch == 1 && p.temperature.tick_ms == 10);
    uint8_t bytes[ZARC_SENSOR_RECORD];
    size_t length;
    struct zarc_sensor_sample decoded;
    CHECK(zarc_sensor_encode(&p.temperature, bytes, sizeof bytes, &length) == ZARC_OK);
    CHECK(zarc_sensor_decode(bytes, length, &decoded) == ZARC_OK && decoded.value == -985);
    bytes[10] ^= 1;
    CHECK(zarc_sensor_decode(bytes, length, &decoded) == ZARC_INVALID);

    CHECK(env_project(&ctx, &f, 20, &p) == ZARC_OK && bad(&p) && p.reason == ENV_SEQUENCE);
    CHECK(env_project(&ctx, NULL, 21, &p) == ZARC_OK && bad(&p) && p.reason == ENV_MISSING);
    const enum env_status failures[] = {ENV_WARMUP, ENV_BUS_ERROR, ENV_CRC_ERROR,
        ENV_DISCONNECTED, ENV_COMPENSATION_ERROR, (enum env_status)99};
    for (size_t i = 0; i < sizeof failures / sizeof failures[0]; ++i) {
        f.status = failures[i]; ++f.tick_ms;
        CHECK(env_project(&ctx, &f, 30, &p) == ZARC_OK && bad(&p) && p.reason == ENV_PROVIDER);
    }
    f.status = ENV_READY; ++f.tick_ms;
    CHECK(env_project(&ctx, &f, 200, &p) == ZARC_OK && bad(&p) && p.reason == ENV_STALE);
    f.tick_ms = 201; f.calibration_revision = 3;
    CHECK(env_project(&ctx, &f, 210, &p) == ZARC_OK && bad(&p) && p.reason == ENV_CALIBRATION);
    ++f.tick_ms; f.calibration_revision = 4; f.humidity_micro = -1;
    CHECK(env_project(&ctx, &f, 210, &p) == ZARC_OK && bad(&p) && p.reason == ENV_RANGE);
    ++f.tick_ms; f.humidity_micro = 0;
    CHECK(env_project(&ctx, &f, 210, &p) == ZARC_OK && bad(&p) && p.reason == ENV_RANGE);
    ++f.tick_ms; f.humidity_micro = INT64_C(100000000); f.temperature_micro = INT64_MAX;
    CHECK(env_project(&ctx, &f, 210, &p) == ZARC_OK && bad(&p) && p.reason == ENV_RANGE);
    f.temperature_micro = INT64_C(125000000); ++f.tick_ms;
    CHECK(env_project(&ctx, &f, 210, &p) == ZARC_OK && bad(&p) && p.reason == ENV_RANGE);
    f.temperature_micro = INT64_C(-40000000); ++f.tick_ms; f.epoch = 2;
    CHECK(env_project(&ctx, &f, 210, &p) == ZARC_OK && bad(&p) && p.reason == ENV_EPOCH);
    f.epoch = 1; f.tick_ms = 211;
    CHECK(env_project(&ctx, &f, 210, &p) == ZARC_OK && bad(&p) && p.reason == ENV_CLOCK);
    CHECK(env_project(&ctx, &f, 211, &p) == ZARC_OK && zarc_sensor_usable(&p.temperature));
    CHECK(p.temperature.value == -39750 && p.humidity.value == 99500);
    CHECK(ctx.admission.admitted == 4);
    CHECK(env_project(&ctx, &f, 210, &p) == ZARC_OK && bad(&p) && ctx.clock_fault);
    ++f.tick_ms;
    CHECK(env_project(&ctx, &f, 212, &p) == ZARC_OK && bad(&p) && ctx.clock_fault);
    struct env_config next = cfg; next.epoch = 2;
    struct env_context restarted = {0};
    CHECK(env_init(&restarted, &next) == ZARC_OK);
    CHECK(env_project(&restarted, &f, 1, &p) == ZARC_OK && bad(&p) && p.reason == ENV_EPOCH);
    f.epoch = 2; f.tick_ms = 1;
    CHECK(env_project(&restarted, &f, 101, &p) == ZARC_OK && zarc_sensor_usable(&p.temperature));
    ++f.tick_ms;
    CHECK(env_project(&restarted, &f, 103, &p) == ZARC_OK && bad(&p) && p.reason == ENV_STALE);
    next.temperature_unit = next.humidity_unit;
    struct env_context invalid = {0};
    CHECK(env_init(&invalid, &next) == ZARC_INVALID && !invalid.configured);
    /* Independently derived rounding cases around zero, with the exact age
     * boundary accepted and the next older sample rejected. Synthetic only. */
    struct env_config boundary_cfg = cfg;
    boundary_cfg.temperature_offset_milli = 0;
    boundary_cfg.humidity_offset_milli = 0;
    struct env_context boundary = {0};
    CHECK(env_init(&boundary, &boundary_cfg) == ZARC_OK);
    const int64_t micro_values[] = {-501, -500, -499, 0, 499, 500, 501};
    const int32_t milli_values[] = {-1, -1, 0, 0, 0, 1, 1};
    for (size_t i = 0; i < sizeof micro_values / sizeof micro_values[0]; ++i) {
        const uint32_t tick = (uint32_t)i + 1u;
        const int64_t micro = micro_values[i];
        struct env_frame frame = {ENV_READY, boundary_cfg.epoch, tick,
            boundary_cfg.calibration_revision, micro, micro < 0 ? -micro : micro};
        CHECK(env_project(&boundary, &frame, tick + boundary_cfg.max_age_ms, &p) == ZARC_OK);
        CHECK(p.reason == ENV_ACCEPTED && p.temperature_admission.valid && p.humidity_admission.valid);
        CHECK(p.temperature.value == milli_values[i]);
        CHECK(p.humidity.value == (milli_values[i] < 0 ? -milli_values[i] : milli_values[i]));
        CHECK(p.temperature_admission.age_ms == boundary_cfg.max_age_ms);
        CHECK(p.humidity_admission.age_ms == boundary_cfg.max_age_ms);
    }
    const struct env_frame stale = {ENV_READY, boundary_cfg.epoch, 8, boundary_cfg.calibration_revision, 0, 0};
    CHECK(env_project(&boundary, &stale, 8u + boundary_cfg.max_age_ms + 1u, &p) == ZARC_OK);
    CHECK(p.reason == ENV_STALE && bad(&p));
    puts("ZARC-ENVIRONMENTAL-CANDIDATE PASS (synthetic only)");
    return 0;
}
