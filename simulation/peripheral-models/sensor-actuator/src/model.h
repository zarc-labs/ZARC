/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_SENSOR_ACTUATOR_MODEL_H
#define ZARC_SENSOR_ACTUATOR_MODEL_H
#include <stdbool.h>
#include <stdint.h>

enum zarc_quality { ZARC_VALID, ZARC_UNAVAILABLE, ZARC_STUCK };
enum zarc_fault { ZARC_NONE, ZARC_SENSOR_DROPOUT, ZARC_FEEDBACK_STUCK };
struct zarc_model {
    uint16_t position;
    uint16_t drive;
    uint16_t feedback;
    enum zarc_quality quality;
    bool latched;
};

static inline void zarc_model_reset(struct zarc_model *m)
{
    *m = (struct zarc_model){0, 0, 0, ZARC_VALID, false};
}

/* One logical tick, not wall-clock or calibrated mechanical time. */
static inline bool zarc_model_step(struct zarc_model *m, uint16_t request,
                                   enum zarc_fault fault, bool acknowledge)
{
    if (!m || request > 1000 ||
        (fault != ZARC_NONE && fault != ZARC_SENSOR_DROPOUT &&
         fault != ZARC_FEEDBACK_STUCK)) {
        return false;
    }
    if (fault != ZARC_NONE) {
        m->latched = true;
    } else if (acknowledge) {
        m->latched = false;
    }
    m->drive = m->latched ? 0 : request;
    if (m->position < m->drive) {
        uint16_t delta = m->drive - m->position;
        m->position += delta > 100 ? 100 : delta;
    } else {
        uint16_t delta = m->position - m->drive;
        m->position -= delta > 100 ? 100 : delta;
    }
    if (fault == ZARC_SENSOR_DROPOUT) {
        m->quality = ZARC_UNAVAILABLE;
        m->feedback = 0; /* Invalid sentinel; quality must be inspected. */
    } else if (fault == ZARC_FEEDBACK_STUCK) {
        m->quality = ZARC_STUCK; /* Retain previous feedback. */
    } else {
        m->quality = ZARC_VALID;
        m->feedback = m->position;
    }
    return true;
}
#endif
