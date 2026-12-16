/* SPDX-License-Identifier: Apache-2.0 */
#include "environmental.h"

enum { TEMP_CONSUMER = 1, RH_CONSUMER = 2 };
#define TEMP_MIN (-40000)
#define TEMP_MAX 125000
#define RH_MIN 0
#define RH_MAX 100000

static int32_t milli(int64_t micro)
{
    /* Bounded input; ties round away from zero. */
    return (int32_t)((micro < 0 ? micro - 500 : micro + 500) / 1000);
}
enum zarc_result env_init(struct env_context *ctx, const struct env_config *c)
{
    if (!ctx || !c || ctx->configured || !c->epoch || !c->clock ||
        !c->max_age_ms || !c->calibration_revision || !c->temperature_unit ||
        !c->humidity_unit || c->temperature_unit == c->humidity_unit ||
        !c->temperature_calibration || !c->humidity_calibration ||
        c->temperature_calibration == c->humidity_calibration ||
        c->temperature_offset_milli < -5000 || c->temperature_offset_milli > 5000 ||
        c->humidity_offset_milli < -10000 || c->humidity_offset_milli > 10000)
        return ZARC_INVALID;
    struct env_context next = {0};
    next.config = *c;
    if (zarc_admission_declare(&next.admission, TEMP_CONSUMER, c->clock,
            TEMP_MIN, TEMP_MAX, c->max_age_ms, 0, ZARC_ADMIT_UNAVAILABLE, false) != ZARC_OK ||
        zarc_admission_declare(&next.admission, RH_CONSUMER, c->clock,
            RH_MIN, RH_MAX, c->max_age_ms, 0, ZARC_ADMIT_UNAVAILABLE, false) != ZARC_OK)
        return ZARC_INVALID;
    next.configured = true;
    *ctx = next;
    return ZARC_OK;
}
enum zarc_result env_project(struct env_context *ctx, const struct env_frame *f,
                             uint32_t now_ms, struct env_pair *out)
{
    if (!ctx || !ctx->configured || !out) return ZARC_INVALID;
    const struct env_config *c = &ctx->config;
    struct env_pair p = {0};
    p.temperature = (struct zarc_sensor_sample){c->temperature_unit,
        c->temperature_calibration, c->epoch, 0, 0, ZARC_SENSOR_ENVIRONMENTAL,
        ZARC_SENSOR_QUALITY_UNAVAILABLE};
    p.humidity = (struct zarc_sensor_sample){c->humidity_unit,
        c->humidity_calibration, c->epoch, 0, 0, ZARC_SENSOR_ENVIRONMENTAL,
        ZARC_SENSOR_QUALITY_UNAVAILABLE};
    if (!now_ms || now_ms < ctx->last_now) ctx->clock_fault = true;
    if (ctx->clock_fault) p.reason = ENV_CLOCK;
    else {
        ctx->last_now = now_ms;
        if (!f) p.reason = ENV_MISSING;
        else if (f->epoch != c->epoch) p.reason = ENV_EPOCH;
        else if (!f->tick_ms || f->tick_ms > now_ms) p.reason = ENV_CLOCK;
        else if (f->tick_ms <= ctx->last_tick) p.reason = ENV_SEQUENCE;
        else {
            ctx->last_tick = f->tick_ms;
            p.temperature.tick_ms = p.humidity.tick_ms = f->tick_ms;
            if (now_ms - f->tick_ms > c->max_age_ms) p.reason = ENV_STALE;
            else if (f->status != ENV_READY) p.reason = ENV_PROVIDER;
            else if (f->calibration_revision != c->calibration_revision) p.reason = ENV_CALIBRATION;
            else if (f->temperature_micro < INT64_C(-40000000) ||
                     f->temperature_micro > INT64_C(125000000) ||
                     f->humidity_micro < 0 || f->humidity_micro > INT64_C(100000000))
                p.reason = ENV_RANGE;
            else {
                const int32_t t = milli(f->temperature_micro) + c->temperature_offset_milli;
                const int32_t h = milli(f->humidity_micro) + c->humidity_offset_milli;
                if (t < TEMP_MIN || t > TEMP_MAX || h < RH_MIN || h > RH_MAX)
                    p.reason = ENV_RANGE;
                else {
                    p.temperature.value = t; p.humidity.value = h;
                    p.temperature.quality = p.humidity.quality = ZARC_SENSOR_QUALITY_GOOD;
                    p.reason = ENV_ACCEPTED;
                }
            }
        }
    }
    if (p.reason == ENV_RANGE || p.reason == ENV_CALIBRATION ||
        (p.reason == ENV_PROVIDER && f && f->status != ENV_WARMUP &&
         f->status != ENV_DISCONNECTED && f->status != ENV_BUS_ERROR && f->status != ENV_CRC_ERROR))
        p.temperature.quality = p.humidity.quality = ZARC_SENSOR_QUALITY_INVALID;
    if (zarc_admission_admit(&ctx->admission, TEMP_CONSUMER, &p.temperature,
            now_ms, &p.temperature_admission) != ZARC_OK ||
        zarc_admission_admit(&ctx->admission, RH_CONSUMER, &p.humidity,
            now_ms, &p.humidity_admission) != ZARC_OK)
        return ZARC_INVALID;
    /* Defensive consistency check; both policies are immutable and all
     * constraints were applied to the pair before invoking admission. */
    if ((p.reason == ENV_ACCEPTED) != (p.temperature_admission.valid && p.humidity_admission.valid) ||
        p.temperature_admission.valid != p.humidity_admission.valid)
        return ZARC_INVALID;
    *out = p;
    return ZARC_OK;
}
