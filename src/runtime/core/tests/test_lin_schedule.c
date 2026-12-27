/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/lin_schedule.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static struct zarc_lin_frame frame(uint8_t id, uint8_t length, uint16_t slot,
    bool diagnostic)
{
    struct zarc_lin_frame value;
    memset(&value, 0, sizeof(value));
    value.id = id;
    value.length = length;
    value.slot_ms = slot;
    value.diagnostic = diagnostic;
    value.checksum_enhanced = !diagnostic;
    return value;
}

static struct zarc_lin_frame schedule[2];

static void build_schedule(void)
{
    schedule[0] = frame(0x10u, 4u, 10u, false);
    schedule[1] = frame(ZARC_LIN_DIAGNOSTIC_ID, 8u, 20u, true);
}

static void test_bind(void)
{
    struct zarc_lin_binding binding;
    memset(&binding, 0, sizeof(binding));

    CHECK(zarc_lin_bind(NULL, ZARC_LIN_COMMANDER, 19200u, 1u, 5000u) == ZARC_INVALID);
    CHECK(zarc_lin_bind(&binding, (enum zarc_lin_role)7, 19200u, 1u, 5000u) == ZARC_INVALID);
    /* Unsupported baud rates are rejected, not approximated. */
    CHECK(zarc_lin_bind(&binding, ZARC_LIN_COMMANDER, 500u, 1u, 5000u) == ZARC_INCOMPATIBLE);
    CHECK(zarc_lin_bind(&binding, ZARC_LIN_COMMANDER, 25000u, 1u, 5000u) == ZARC_INCOMPATIBLE);
    CHECK(zarc_lin_bind(&binding, ZARC_LIN_COMMANDER, 19200u, 0u, 5000u) == ZARC_INVALID);
    CHECK(zarc_lin_bind(&binding, ZARC_LIN_COMMANDER, 19200u, 1u, 0u) == ZARC_INVALID);
    CHECK(zarc_lin_bind(&binding, ZARC_LIN_COMMANDER, 19200u, 1u, 5000u) == ZARC_OK);
    CHECK(binding.bound == true);
    CHECK(binding.state == ZARC_LIN_SLEEP);
    CHECK(binding.baud == 19200u);
    /* Controller frame changes require a schedule, so a bare wake is refused. */
    CHECK(zarc_lin_wake(&binding) == ZARC_DENIED);
}

static void test_frame_table(void)
{
    struct zarc_lin_binding commander;
    struct zarc_lin_binding responder;
    struct zarc_lin_frame value;
    int i;
    memset(&commander, 0, sizeof(commander));
    CHECK(zarc_lin_bind(&commander, ZARC_LIN_COMMANDER, 19200u, 1u, 5000u) == ZARC_OK);
    memset(&responder, 0, sizeof(responder));
    CHECK(zarc_lin_bind(&responder, ZARC_LIN_RESPONDER, 19200u, 1u, 5000u) == ZARC_OK);

    value = frame(0x10u, 4u, 10u, false);
    /* A responder never owns the schedule table. */
    CHECK(zarc_lin_frame_add(&responder, &value) == ZARC_DENIED);
    CHECK(responder.frame_count == 0u);

    value = frame((uint8_t)(ZARC_LIN_ID_MAX + 1u), 4u, 10u, false);
    CHECK(zarc_lin_frame_add(&commander, &value) == ZARC_INVALID);
    value = frame(0x10u, 0u, 10u, false);
    CHECK(zarc_lin_frame_add(&commander, &value) == ZARC_INVALID);
    value = frame(0x10u, 9u, 10u, false);
    CHECK(zarc_lin_frame_add(&commander, &value) == ZARC_INVALID);
    value = frame(0x10u, 4u, 0u, false);
    CHECK(zarc_lin_frame_add(&commander, &value) == ZARC_INVALID);
    /* Diagnostic identifiers and normal identifiers are not interchangeable. */
    value = frame(ZARC_LIN_DIAGNOSTIC_ID, 8u, 10u, false);
    CHECK(zarc_lin_frame_add(&commander, &value) == ZARC_INVALID);
    value = frame(0x10u, 4u, 10u, true);
    CHECK(zarc_lin_frame_add(&commander, &value) == ZARC_INVALID);
    value = frame(ZARC_LIN_DIAGNOSTIC_ID, 8u, 10u, true);
    value.checksum_enhanced = true;
    CHECK(zarc_lin_frame_add(&commander, &value) == ZARC_INVALID);

    value = frame(0x10u, 4u, 10u, false);
    CHECK(zarc_lin_frame_add(&commander, &value) == ZARC_OK);
    CHECK(zarc_lin_frame_add(&commander, &value) == ZARC_CONFLICT);
    for (i = 1; i < (int)ZARC_LIN_FRAMES; i++) {
        value = frame((uint8_t)(0x20u + i), 2u, 10u, false);
        CHECK(zarc_lin_frame_add(&commander, &value) == ZARC_OK);
    }
    value = frame(0x30u, 2u, 10u, false);
    CHECK(zarc_lin_frame_add(&commander, &value) == ZARC_FULL);
    CHECK(commander.frame_count == ZARC_LIN_FRAMES);
    /* Seven malformed frames plus the over-full table are refused. */
    CHECK(commander.refusals == 8u);
}

static void test_commander_operation(void)
{
    struct zarc_lin_binding commander;
    struct zarc_lin_frame value;
    bool allowed = true;
    memset(&commander, 0, sizeof(commander));
    CHECK(zarc_lin_bind(&commander, ZARC_LIN_COMMANDER, 9600u, 2u, 5000u) == ZARC_OK);
    build_schedule();
    CHECK(zarc_lin_frame_add(&commander, &schedule[0]) == ZARC_OK);
    CHECK(zarc_lin_frame_add(&commander, &schedule[1]) == ZARC_OK);
    CHECK(zarc_lin_wake(&commander) == ZARC_OK);
    CHECK(commander.state == ZARC_LIN_OPERATIONAL);

    CHECK(zarc_lin_frame_allowed(&commander, 0x10u, 4u, &allowed) == ZARC_OK);
    CHECK(allowed == true);
    CHECK(zarc_lin_frame_allowed(&commander, 0x10u, 5u, &allowed) == ZARC_INCOMPATIBLE);
    CHECK(allowed == false);
    CHECK(zarc_lin_frame_allowed(&commander, 0x44u, 4u, &allowed) == ZARC_UNAVAILABLE);
    CHECK(allowed == false);

    /* A frame inside its slot is on time; a later one is a bounded miss. */
    CHECK(zarc_lin_supervise(&commander, 0x10u, 1000u, 1009u) == ZARC_OK);
    CHECK(commander.last_frame_ms == 1009u);
    CHECK(zarc_lin_supervise(&commander, 0x10u, 1000u, 1011u) == ZARC_EXPIRED);
    CHECK(commander.timeouts == 1u);
    CHECK(zarc_lin_supervise(&commander, 0x44u, 1000u, 1005u) == ZARC_UNAVAILABLE);

    /* Sleep stops the bus: no frame is allowed until it is woken. */
    CHECK(zarc_lin_sleep(&commander) == ZARC_OK);
    CHECK(zarc_lin_sleep(&commander) == ZARC_CONFLICT);
    CHECK(zarc_lin_frame_allowed(&commander, 0x10u, 4u, &allowed) == ZARC_DENIED);
    CHECK(allowed == false);
    CHECK(zarc_lin_supervise(&commander, 0x10u, 1000u, 1005u) == ZARC_DENIED);
    CHECK(zarc_lin_wake(&commander) == ZARC_OK);
    CHECK(zarc_lin_frame_allowed(&commander, 0x10u, 4u, &allowed) == ZARC_OK);
    CHECK(allowed == true);
    value = frame(0x10u, 4u, 10u, false);
    CHECK(zarc_lin_frame_add(&commander, &value) == ZARC_CONFLICT);
}

static void test_responder_adoption(void)
{
    struct zarc_lin_binding responder;
    struct zarc_lin_frame divergent[2];
    struct zarc_lin_frame invalid[2];
    memset(&responder, 0, sizeof(responder));
    build_schedule();
    CHECK(zarc_lin_bind(&responder, ZARC_LIN_RESPONDER, 19200u, 3u, 5000u) == ZARC_OK);

    invalid[0] = schedule[0];
    invalid[1] = schedule[0];
    invalid[1].length = 6u;
    CHECK(zarc_lin_adopt(&responder, invalid, 2u, 3u, 5000u) == ZARC_CONFLICT);
    CHECK(!responder.peer_adopted && responder.frame_count == 0u);
    CHECK(responder.state == ZARC_LIN_SLEEP);

    CHECK(zarc_lin_adopt(&responder, schedule, 2u, 3u, 5000u) == ZARC_OK);
    CHECK(responder.peer_adopted == true);
    CHECK(responder.state == ZARC_LIN_OPERATIONAL);
    CHECK(responder.frame_count == 2u);

    /* A re-adoption of the same admitted schedule is accepted. */
    CHECK(zarc_lin_adopt(&responder, schedule, 2u, 3u, 5000u) == ZARC_OK);

    /* A mismatched version, time base or frame set is incompatible. */
    CHECK(zarc_lin_adopt(&responder, schedule, 2u, 2u, 5000u) == ZARC_INCOMPATIBLE);
    CHECK(zarc_lin_adopt(&responder, schedule, 2u, 3u, 5001u) == ZARC_INCOMPATIBLE);
    divergent[0] = schedule[0];
    divergent[1] = schedule[1];
    divergent[0].length = 6u;
    CHECK(zarc_lin_adopt(&responder, divergent, 2u, 3u, 5000u) == ZARC_INCOMPATIBLE);
    divergent[0] = schedule[0];
    divergent[1] = frame(ZARC_LIN_DIAGNOSTIC_ID, 8u, 20u, false);
    CHECK(zarc_lin_adopt(&responder, divergent, 2u, 3u, 5000u) == ZARC_INVALID);
    invalid[0] = schedule[0];
    invalid[1] = frame((uint8_t)(ZARC_LIN_ID_MAX + 1u), 2u, 20u, false);
    CHECK(zarc_lin_adopt(&responder, invalid, 2u, 3u, 5000u) == ZARC_INVALID);
    CHECK(zarc_lin_adopt(&responder, schedule, 0u, 3u, 5000u) == ZARC_INVALID);

    /* Adoption states are preserved across a refused re-adoption. */
    CHECK(responder.frame_count == 2u);
    CHECK(responder.frames[0].id == 0x10u);
}

static void test_responder_refuses_partial_table(void)
{
    struct zarc_lin_binding responder;
    struct zarc_lin_binding commander;
    memset(&responder, 0, sizeof(responder));
    memset(&commander, 0, sizeof(commander));
    build_schedule();
    CHECK(zarc_lin_bind(&responder, ZARC_LIN_RESPONDER, 19200u, 4u, 5000u) == ZARC_OK);
    /* A responder has no table, and a short peer table is still a mismatch
     * against the admitted count once one has been adopted. */
    CHECK(zarc_lin_adopt(&responder, schedule, 1u, 4u, 5000u) == ZARC_OK);
    CHECK(responder.frame_count == 1u);
    CHECK(zarc_lin_adopt(&responder, schedule, 2u, 4u, 5000u) == ZARC_INCOMPATIBLE);
    /* The controller role cannot adopt, so the peer table stays unchanged. */
    CHECK(zarc_lin_bind(&commander, ZARC_LIN_COMMANDER, 19200u, 4u, 5000u) == ZARC_OK);
    CHECK(zarc_lin_adopt(&commander, schedule, 2u, 4u, 5000u) == ZARC_DENIED);
}

static void test_diagnostic_encoding(void)
{
    for (uint8_t id = 60u; id <= 61u; ++id) {
        for (uint8_t length = 0u; length <= 9u; ++length) {
            for (int enhanced = 0; enhanced <= 1; ++enhanced) {
                struct zarc_lin_binding commander = {0};
                struct zarc_lin_frame value = frame(id, length, 10u, true);
                value.checksum_enhanced = enhanced != 0;
                CHECK(zarc_lin_bind(&commander, ZARC_LIN_COMMANDER, 19200u,
                    1u, 5000u) == ZARC_OK);
                CHECK(zarc_lin_frame_add(&commander, &value) ==
                    (length == 8u && !enhanced ? ZARC_OK : ZARC_INVALID));
            }
        }
    }
}

int main(void)
{
    test_bind();
    test_diagnostic_encoding();
    test_frame_table();
    test_commander_operation();
    test_responder_adoption();
    test_responder_refuses_partial_table();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-LIN-SCHEDULE PASS\n");
    return 0;
}
