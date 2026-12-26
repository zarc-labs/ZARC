/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_LIN_SCHEDULE_H
#define ZARC_LIN_SCHEDULE_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate LIN controller/responder binding contract (ZARC-ADOPT-012).
 *
 * A binding carries an admitted role, frame table and time base. The commander
 * owns the schedule; a responder only adopts a schedule that matches it frame
 * for frame. An unsupported role, baud rate, frame or schedule is refused
 * rather than approximated. Frame timing and sleep/wake are supplied by the
 * caller; this module never drives the bus. */

#define ZARC_LIN_FRAMES 8u
#define ZARC_LIN_ID_MAX 63u
#define ZARC_LIN_DIAGNOSTIC_ID 60u

enum zarc_lin_role {
    ZARC_LIN_COMMANDER = 0,
    ZARC_LIN_RESPONDER = 1
};

enum zarc_lin_state {
    ZARC_LIN_SLEEP = 0,
    ZARC_LIN_OPERATIONAL
};

/* The admitted band is 1 kbit/s to 20 kbit/s. */
#define ZARC_LIN_BAUD_MIN 1000u
#define ZARC_LIN_BAUD_MAX 20000u

/* Unique IDs per schedule. Diagnostic IDs 60 and 61 require an
 * eight-byte payload and classic checksum (checksum_enhanced false). */
struct zarc_lin_frame {
    uint8_t id;
    uint8_t length;
    uint16_t slot_ms;
    bool diagnostic;
    bool checksum_enhanced;
};

struct zarc_lin_binding {
    enum zarc_lin_role role;
    enum zarc_lin_state state;
    uint32_t baud;
    uint8_t table_version;
    uint16_t timebase_us;
    struct zarc_lin_frame frames[ZARC_LIN_FRAMES];
    uint8_t frame_count;
    uint32_t last_frame_ms;
    uint32_t timeouts;
    uint32_t refusals;
    bool bound;
    bool peer_adopted;
};

/* A binding is admitted only for a supported role and baud band. */
enum zarc_result zarc_lin_bind(struct zarc_lin_binding *binding,
    enum zarc_lin_role role, uint32_t baud, uint8_t table_version,
    uint16_t timebase_us);
/* Only the commander owns the schedule table. Diagnostic identifiers must be
 * declared as diagnostic frames; a conflicting or unsupported frame is
 * refused and the table is unchanged. */
enum zarc_result zarc_lin_frame_add(struct zarc_lin_binding *binding,
    const struct zarc_lin_frame *frame);
/* A responder adopts a peer schedule only when role, table version, time base
 * and every frame agree; a diverging schedule is refused as incompatible. */
enum zarc_result zarc_lin_adopt(struct zarc_lin_binding *binding,
    const struct zarc_lin_frame *peer_frames, size_t peer_count,
    uint8_t peer_version, uint16_t peer_timebase_us);
/* Reports whether a received frame matches an admitted schedule entry. */
enum zarc_result zarc_lin_frame_allowed(const struct zarc_lin_binding *binding,
    uint8_t id, uint8_t length, bool *allowed);
/* Bounds a frame timeout against the admitted slot and records the miss. */
enum zarc_result zarc_lin_supervise(struct zarc_lin_binding *binding, uint8_t id,
    uint32_t last_frame_ms, uint32_t now_ms);
/* Sleep/wake apply to an adopted, operational binding only. */
enum zarc_result zarc_lin_sleep(struct zarc_lin_binding *binding);
enum zarc_result zarc_lin_wake(struct zarc_lin_binding *binding);
#ifdef __cplusplus
}
#endif
#endif
