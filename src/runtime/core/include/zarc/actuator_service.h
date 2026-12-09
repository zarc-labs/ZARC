/* SPDX-License-Identifier: MIT */
#ifndef ZARC_ACTUATOR_SERVICE_H
#define ZARC_ACTUATOR_SERVICE_H

#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate bounded semantic actuator service (ZARC-ADOPT-003).
 *
 * A command is admitted only inside the service bounds. Physical feedback is
 * taken from an independent reporter, never derived from the command path, and
 * a command is confirmed only when independent feedback agrees within the
 * declared tolerance. Withdrawing a command applies the fallback allocated to
 * that service: hold the last applied value, drive the declared zero, or
 * disable the output. No I/O. */

#define ZARC_ACTUATORS 4u

enum zarc_actuator_fallback {
    ZARC_FALLBACK_HOLD = 0,
    ZARC_FALLBACK_ZERO,
    ZARC_FALLBACK_DISABLED
};

struct zarc_actuator {
    uint16_t id;
    int32_t min;
    int32_t max;
    int32_t tolerance;
    enum zarc_actuator_fallback fallback;
    int32_t command;
    int32_t feedback;
    int32_t applied;
    uint32_t confirmations;
    uint32_t mismatches;
    bool registered;
    bool command_valid;
    bool feedback_valid;
    bool active;
};

struct zarc_actuators {
    struct zarc_actuator items[ZARC_ACTUATORS];
    uint8_t count;
    uint32_t refusals;
};

/* The bounds, tolerance and fallback are allocated per service. A zero
 * fallback must be inside the service bounds to be applicable. */
enum zarc_result zarc_actuator_register(struct zarc_actuators *actuators,
    uint16_t id, int32_t min, int32_t max, int32_t tolerance,
    enum zarc_actuator_fallback fallback);
/* A command outside the service bounds is refused and does not disturb the
 * applied value. */
enum zarc_result zarc_actuator_command(struct zarc_actuators *actuators,
    uint16_t id, int32_t value);
/* Feedback must come from an independent reporter; a report that reuses the
 * command path is refused as denied authority over the feedback itself. */
enum zarc_result zarc_actuator_feedback(struct zarc_actuators *actuators,
    uint16_t id, int32_t value, bool independent);
/* Confirmed only when the command is valid, independent feedback exists and
 * the two agree within the tolerance. Divergence is counted. */
enum zarc_result zarc_actuator_confirm(struct zarc_actuators *actuators,
    uint16_t id, bool *confirmed);
/* Drops the command and applies the allocated fallback, reporting the value
 * the output is left at. */
enum zarc_result zarc_actuator_withdraw(struct zarc_actuators *actuators,
    uint16_t id, int32_t *value, bool *active);
#ifdef __cplusplus
}
#endif
#endif
