/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ISOTP_H
#define ZARC_ISOTP_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate ISO-TP (ISO 15765-2) transport for the admitted CAN diagnostic
 * profile (ZARC-CON-019). Segmentation, flow control and timeout supervision
 * are transport agnostic: the caller owns the CAN driver, addressing and
 * hardware timing. A sender and a receiver are independent objects so one
 * link may transfer in both directions at once.
 *
 * Only the classic 12-bit length form is emitted; a payload above 4095 bytes
 * is refused instead of silently truncated. The single-frame escape form
 * (PCI 0x00) is accepted on receive from CAN FD peers. Single frames are
 * emitted only for payloads of 1..7 bytes, which is valid on every frame
 * size. A first frame that already carries the whole payload completes the
 * transmission and no flow control is awaited. Every failure is latched in
 * the object and reported by the accessors: no transfer silently stops or
 * reports success after an error.
 *
 * Timeouts use the caller's monotonic 32-bit millisecond tick. Flow-control
 * block size and separation time are honoured as bounds, not hints. */
#define ZARC_ISOTP_PAYLOAD_MAX 4095u
#define ZARC_ISOTP_FRAME_MIN 8u
#define ZARC_ISOTP_FRAME_MAX 64u
#define ZARC_ISOTP_SINGLE_MAX 7u

enum zarc_isotp_failure {
    ZARC_ISOTP_NO_FAILURE = 0,
    ZARC_ISOTP_FAIL_PARAMETER,
    ZARC_ISOTP_FAIL_LENGTH,
    ZARC_ISOTP_FAIL_SEQUENCE,
    ZARC_ISOTP_FAIL_OVERFLOW,
    ZARC_ISOTP_FAIL_FLOW_CONTROL,
    ZARC_ISOTP_FAIL_BUSY,
    ZARC_ISOTP_FAIL_TIMEOUT,
    ZARC_ISOTP_FAIL_UNEXPECTED
};

struct zarc_isotp_config {
    uint8_t frame_size;   /* whole CAN frame bytes: 8 classic, up to 64 FD */
    uint8_t block_size;   /* announced BS as receiver, 0 = unlimited */
    uint8_t stmin_ms;     /* announced STmin as receiver, in milliseconds */
    uint8_t max_wait;     /* FC.WAIT frames accepted before ZARC_ISOTP_FAIL_BUSY */
    uint32_t n_bs_ms;     /* sender wait for flow control */
    uint32_t n_cr_ms;     /* receiver wait for the next consecutive frame */
};

struct zarc_isotp_sender {
    struct zarc_isotp_config config;
    const uint8_t *data;
    size_t length, offset;
    uint32_t deadline_ms, next_ms;
    uint32_t waits;
    uint8_t sequence;
    uint8_t block_remaining;
    uint8_t stmin_ms;
    enum zarc_isotp_failure failure;
    bool block_limited, started, waiting_flow_control, complete;
};

struct zarc_isotp_receiver {
    struct zarc_isotp_config config;
    uint8_t *data;
    size_t capacity, length, expected, offset;
    uint32_t deadline_ms;
    uint32_t block_count;
    uint32_t restarts;
    uint8_t sequence;
    enum zarc_isotp_failure failure;
    bool active, complete;
};

/* Both directions share one configuration rule set. */
enum zarc_result zarc_isotp_config_validate(const struct zarc_isotp_config *config);

/* Starts one transmission and writes the single or first frame. The payload
 * must stay valid until the transfer completes or fails. */
enum zarc_result zarc_isotp_send_begin(struct zarc_isotp_sender *sender,
    const struct zarc_isotp_config *config, const uint8_t *payload, size_t length,
    uint32_t now_ms, uint8_t *frame, size_t frame_capacity, size_t *frame_length);
/* Consumes a received flow-control frame. ZARC_OK means the receiver granted
 * transmission; the separation time still bounds the next call. */
enum zarc_result zarc_isotp_send_flow_control(struct zarc_isotp_sender *sender,
    const uint8_t *frame, size_t frame_length, uint32_t now_ms);
/* Writes the next consecutive frame once the receiver's separation time has
 * elapsed. ZARC_CONFLICT means the frame is early or a flow control frame is
 * outstanding; nothing is emitted in either case. */
enum zarc_result zarc_isotp_send_next(struct zarc_isotp_sender *sender,
    uint32_t now_ms, uint8_t *frame, size_t frame_capacity, size_t *frame_length);
/* Supervises receiver responsiveness; ZARC_EXPIRED latches the timeout. */
enum zarc_result zarc_isotp_sender_poll(struct zarc_isotp_sender *sender,
    uint32_t now_ms);
bool zarc_isotp_sender_complete(const struct zarc_isotp_sender *sender);
enum zarc_isotp_failure zarc_isotp_sender_failure(
    const struct zarc_isotp_sender *sender);

/* Prepares one reception into a caller buffer. A completed or failed object
 * must be opened again before the next message. */
enum zarc_result zarc_isotp_receiver_open(struct zarc_isotp_receiver *receiver,
    const struct zarc_isotp_config *config, uint8_t *buffer, size_t capacity);
/* Consumes one received frame. When the peer requires a flow-control frame,
 * it is written to flow_control and flow_control_length is set; otherwise the
 * length is zero. ZARC_OK covers both "accepted, more expected" and "message
 * complete"; zarc_isotp_receiver_complete distinguishes them. */
enum zarc_result zarc_isotp_receive(struct zarc_isotp_receiver *receiver,
    const uint8_t *frame, size_t frame_length, uint32_t now_ms,
    uint8_t *flow_control, size_t flow_control_capacity,
    size_t *flow_control_length);
/* Supervises the peer between consecutive frames. */
enum zarc_result zarc_isotp_receiver_poll(struct zarc_isotp_receiver *receiver,
    uint32_t now_ms);
bool zarc_isotp_receiver_complete(const struct zarc_isotp_receiver *receiver);
size_t zarc_isotp_receiver_length(const struct zarc_isotp_receiver *receiver);
enum zarc_isotp_failure zarc_isotp_receiver_failure(
    const struct zarc_isotp_receiver *receiver);
#ifdef __cplusplus
}
#endif
#endif
