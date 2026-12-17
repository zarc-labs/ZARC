/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/isotp.h"
#include <string.h>

#define ZARC_ISOTP_PCI_MASK 0xF0u
#define ZARC_ISOTP_PCI_KIND 0x0Fu
#define ZARC_ISOTP_PCI_SF 0x00u
#define ZARC_ISOTP_PCI_FF 0x10u
#define ZARC_ISOTP_PCI_CF 0x20u
#define ZARC_ISOTP_PCI_FC 0x30u
#define ZARC_ISOTP_FC_CTS 0u
#define ZARC_ISOTP_FC_WAIT 1u
#define ZARC_ISOTP_FC_OVERFLOW 2u
#define ZARC_ISOTP_FF_CLASSIC_MAX 0xFFFu
#define ZARC_ISOTP_SF_ESCAPE_MAX 62u

/* Tick comparison that survives a single 32-bit wrap. */
static bool reached(uint32_t now, uint32_t deadline)
{
    return (int32_t)(now - deadline) >= 0;
}

static void zero_frame(uint8_t *frame, size_t length)
{
    memset(frame, 0, length);
}

/* Legal normal-addressing CAN/CAN FD data lengths at or above 8. */
static size_t padded_size(size_t required)
{
    static const uint8_t sizes[] = {8u, 12u, 16u, 20u, 24u, 32u, 48u, 64u};
    for (size_t i = 0; i < sizeof sizes / sizeof sizes[0]; ++i) {
        if (required <= sizes[i]) return sizes[i];
    }
    return 0u;
}

enum zarc_result zarc_isotp_config_validate(const struct zarc_isotp_config *config)
{
    if (!config) return ZARC_INVALID;
    if (config->frame_size < ZARC_ISOTP_FRAME_MIN ||
        config->frame_size > ZARC_ISOTP_FRAME_MAX ||
        padded_size(config->frame_size) != config->frame_size)
        return ZARC_INVALID;
    if (!config->n_bs_ms || !config->n_cr_ms) return ZARC_INVALID;
    /* The announced separation time is expressed in whole milliseconds. */
    if (config->stmin_ms > 127u) return ZARC_INVALID;
    return ZARC_OK;
}

static enum zarc_result sender_fail(struct zarc_isotp_sender *sender,
    enum zarc_isotp_failure failure, enum zarc_result result)
{
    sender->failure = failure;
    sender->started = false;
    sender->waiting_flow_control = false;
    return result;
}

static enum zarc_result receiver_fail(struct zarc_isotp_receiver *receiver,
    enum zarc_isotp_failure failure, enum zarc_result result)
{
    receiver->failure = failure;
    receiver->active = false;
    receiver->complete = false;
    return result;
}

static enum zarc_result emit_flow_control(const struct zarc_isotp_receiver *receiver,
    uint8_t status, uint8_t *out, size_t capacity, size_t *length)
{
    if (!out || !length) return ZARC_INVALID;
    *length = 0;
    const size_t frame_size = receiver->config.frame_size;
    if (capacity < frame_size) return ZARC_INVALID;
    zero_frame(out, frame_size);
    out[0] = (uint8_t)(ZARC_ISOTP_PCI_FC | (status & ZARC_ISOTP_PCI_KIND));
    if (status == ZARC_ISOTP_FC_CTS) {
        out[1] = receiver->config.block_size;
        out[2] = receiver->config.stmin_ms;
    }
    *length = frame_size;
    return ZARC_OK;
}

enum zarc_result zarc_isotp_send_begin(struct zarc_isotp_sender *sender,
    const struct zarc_isotp_config *config, const uint8_t *payload, size_t length,
    uint32_t now_ms, uint8_t *frame, size_t frame_capacity, size_t *frame_length)
{
    if (!sender || !payload || !frame || !frame_length) return ZARC_INVALID;
    *frame_length = 0;
    const enum zarc_result valid = zarc_isotp_config_validate(config);
    if (valid != ZARC_OK) return valid;
    if (!length || length > ZARC_ISOTP_PAYLOAD_MAX) return ZARC_INVALID;
    if (frame_capacity < config->frame_size) return ZARC_INVALID;
    if (sender->started) return ZARC_CONFLICT;
    struct zarc_isotp_sender next = {0};
    next.config = *config;
    next.data = payload;
    next.length = length;
    /* A message that fits one frame must not be sent as a First Frame.
     * Short messages use the classic length nibble and an eight-byte
     * frame. Wider single frames use the CAN FD escape length and the
     * smallest legal padded data length that carries the payload. */
    if (length <= ZARC_ISOTP_SINGLE_MAX ||
        (config->frame_size > ZARC_ISOTP_FRAME_MIN &&
         length <= (size_t)config->frame_size - 2u)) {
        const size_t start = length <= ZARC_ISOTP_SINGLE_MAX ? 1u : 2u;
        const size_t used = padded_size(length + start);
        zero_frame(frame, used);
        if (start == 1u) frame[0] = (uint8_t)length;
        else frame[1] = (uint8_t)length;
        memcpy(frame + start, payload, length);
        next.offset = length;
        next.started = false;
        next.complete = true;
        next.failure = ZARC_ISOTP_NO_FAILURE;
        *frame_length = used;
        *sender = next;
        return ZARC_OK;
    }
    zero_frame(frame, config->frame_size);
    frame[0] = (uint8_t)(ZARC_ISOTP_PCI_FF | ((length >> 8) & ZARC_ISOTP_PCI_KIND));
    frame[1] = (uint8_t)(length & 0xFFu);
    size_t chunk = config->frame_size - 2u;
    if (chunk > length) chunk = length;
    memcpy(frame + 2, payload, chunk);
    next.offset = chunk;
    next.sequence = 1u;
    next.started = true;
    next.failure = ZARC_ISOTP_NO_FAILURE;
    next.waiting_flow_control = true;
    next.deadline_ms = now_ms + config->n_bs_ms;
    *frame_length = config->frame_size;
    *sender = next;
    return ZARC_OK;
}

enum zarc_result zarc_isotp_send_flow_control(struct zarc_isotp_sender *sender,
    const uint8_t *frame, size_t frame_length, uint32_t now_ms)
{
    if (!sender || !frame) return ZARC_INVALID;
    if (!sender->started) return ZARC_CONFLICT;
    if (!sender->waiting_flow_control) return ZARC_CONFLICT;
    if (frame_length < 3u || frame_length > sender->config.frame_size)
        return sender_fail(sender, ZARC_ISOTP_FAIL_LENGTH, ZARC_INVALID);
    if ((frame[0] & ZARC_ISOTP_PCI_MASK) != ZARC_ISOTP_PCI_FC)
        return sender_fail(sender, ZARC_ISOTP_FAIL_UNEXPECTED, ZARC_DENIED);
    const uint8_t status = frame[0] & ZARC_ISOTP_PCI_KIND;
    switch (status) {
    case ZARC_ISOTP_FC_CTS: {
        /* Separation byte, per ISO 15765-2 (ISO 15765:2016 sec. 7.3.3.1, STmin
         * field): 0x00..0x7F is 0..127 ms, 0x80..0xF0 is reserved and 0xF1..0xF9
         * is 100 us..900 us. This module has a whole-millisecond time base
         * (config.stmin_ms is validated to <= 127 and every deadline here is
         * computed in ms), so the sub-millisecond band cannot be honoured
         * exactly. It is quantized UP to 1 tick rather than down to 0: rounding
         * down would let the sender outrun a receiver that explicitly asked for
         * spacing, which is the failure mode the field exists to prevent, while
         * rounding up costs at most one tick per consecutive frame. A reserved or
         * out-of-range byte is a malformed flow control and aborts the transfer;
         * it is never interpreted as 0 ms or as 127 ms (MD-D1-09, behaviour
         * pinned by isotp_separation_time_test). */
        uint8_t separation = 0;
        if (frame[2] <= 0x7Fu) separation = frame[2];
        else if (frame[2] >= 0xF1u && frame[2] <= 0xF9u) separation = 1u;
        else return sender_fail(sender, ZARC_ISOTP_FAIL_FLOW_CONTROL, ZARC_DENIED);
        sender->waits = 0;
        sender->stmin_ms = separation;
        sender->next_ms = now_ms + separation;
        sender->waiting_flow_control = false;
        sender->deadline_ms = 0;
        if (frame[1]) {
            sender->block_limited = true;
            sender->block_remaining = frame[1];
        } else {
            sender->block_limited = false;
            sender->block_remaining = 0;
        }
        return ZARC_OK;
    }
    case ZARC_ISOTP_FC_WAIT:
        if (sender->waits >= sender->config.max_wait)
            return sender_fail(sender, ZARC_ISOTP_FAIL_BUSY, ZARC_UNAVAILABLE);
        ++sender->waits;
        sender->deadline_ms = now_ms + sender->config.n_bs_ms;
        return ZARC_OK;
    case ZARC_ISOTP_FC_OVERFLOW:
        return sender_fail(sender, ZARC_ISOTP_FAIL_OVERFLOW, ZARC_DENIED);
    default:
        return sender_fail(sender, ZARC_ISOTP_FAIL_FLOW_CONTROL, ZARC_DENIED);
    }
}

enum zarc_result zarc_isotp_send_next(struct zarc_isotp_sender *sender,
    uint32_t now_ms, uint8_t *frame, size_t frame_capacity, size_t *frame_length)
{
    if (!sender || !frame || !frame_length) return ZARC_INVALID;
    *frame_length = 0;
    if (!sender->started) return ZARC_CONFLICT;
    if (sender->complete) return ZARC_CONFLICT;
    if (sender->waiting_flow_control) return ZARC_CONFLICT;
    if ((int32_t)(now_ms - sender->next_ms) < 0) return ZARC_CONFLICT;
    const size_t frame_size = sender->config.frame_size;
    if (frame_capacity < frame_size) return ZARC_INVALID;
    size_t chunk = frame_size - 1u;
    const size_t remaining = sender->length - sender->offset;
    if (chunk > remaining) chunk = remaining;
    zero_frame(frame, frame_size);
    frame[0] = (uint8_t)(ZARC_ISOTP_PCI_CF |
        (sender->sequence & ZARC_ISOTP_PCI_KIND));
    memcpy(frame + 1, sender->data + sender->offset, chunk);
    sender->offset += chunk;
    sender->sequence = (uint8_t)((sender->sequence + 1u) & ZARC_ISOTP_PCI_KIND);
    *frame_length = frame_size;
    if (sender->offset >= sender->length) {
        sender->complete = true;
        sender->started = false;
        sender->deadline_ms = 0;
        return ZARC_OK;
    }
    if (sender->block_limited) {
        --sender->block_remaining;
        if (!sender->block_remaining) {
            sender->waiting_flow_control = true;
            sender->deadline_ms = now_ms + sender->config.n_bs_ms;
            return ZARC_OK;
        }
    }
    sender->next_ms = now_ms + sender->stmin_ms;
    return ZARC_OK;
}

enum zarc_result zarc_isotp_sender_poll(struct zarc_isotp_sender *sender,
    uint32_t now_ms)
{
    if (!sender) return ZARC_INVALID;
    if (!sender->started || sender->complete) return ZARC_OK;
    if (sender->waiting_flow_control && reached(now_ms, sender->deadline_ms))
        return sender_fail(sender, ZARC_ISOTP_FAIL_TIMEOUT, ZARC_EXPIRED);
    return ZARC_OK;
}

bool zarc_isotp_sender_complete(const struct zarc_isotp_sender *sender)
{
    return sender && sender->complete;
}

enum zarc_isotp_failure zarc_isotp_sender_failure(
    const struct zarc_isotp_sender *sender)
{
    return sender ? sender->failure : ZARC_ISOTP_FAIL_PARAMETER;
}

enum zarc_result zarc_isotp_receiver_open(struct zarc_isotp_receiver *receiver,
    const struct zarc_isotp_config *config, uint8_t *buffer, size_t capacity)
{
    if (!receiver || !buffer) return ZARC_INVALID;
    const enum zarc_result valid = zarc_isotp_config_validate(config);
    if (valid != ZARC_OK) return valid;
    if (!capacity || capacity > ZARC_ISOTP_PAYLOAD_MAX) return ZARC_INVALID;
    if (receiver->active) return ZARC_CONFLICT;
    struct zarc_isotp_receiver next = {0};
    next.config = *config;
    next.data = buffer;
    next.capacity = capacity;
    next.failure = ZARC_ISOTP_NO_FAILURE;
    next.restarts = receiver->restarts;
    *receiver = next;
    return ZARC_OK;
}

static enum zarc_result receive_single(struct zarc_isotp_receiver *receiver,
    const uint8_t *frame, size_t frame_length)
{
    size_t length = frame[0] & ZARC_ISOTP_PCI_KIND;
    size_t start = 1u;
    if (!length) {
        /* The escape form is only legal on wider-than-classic frames. */
        if (frame_length <= ZARC_ISOTP_FRAME_MIN)
            return receiver_fail(receiver, ZARC_ISOTP_FAIL_LENGTH, ZARC_DENIED);
        length = frame[1];
        start = 2u;
        if (length < 8u || length > ZARC_ISOTP_SF_ESCAPE_MAX)
            return receiver_fail(receiver, ZARC_ISOTP_FAIL_LENGTH, ZARC_DENIED);
    } else if (length > ZARC_ISOTP_SINGLE_MAX || frame_length > ZARC_ISOTP_FRAME_MIN) {
        return receiver_fail(receiver, ZARC_ISOTP_FAIL_LENGTH, ZARC_DENIED);
    }
    if (length > receiver->capacity)
        return receiver_fail(receiver, ZARC_ISOTP_FAIL_OVERFLOW, ZARC_DENIED);
    if (frame_length < start + length)
        return receiver_fail(receiver, ZARC_ISOTP_FAIL_LENGTH, ZARC_DENIED);
    memcpy(receiver->data, frame + start, length);
    receiver->length = length;
    receiver->offset = length;
    receiver->expected = length;
    receiver->complete = true;
    receiver->active = false;
    return ZARC_OK;
}

static enum zarc_result receive_first(struct zarc_isotp_receiver *receiver,
    const uint8_t *frame, size_t frame_length, uint32_t now_ms,
    uint8_t *flow_control, size_t flow_control_capacity,
    size_t *flow_control_length)
{
    if (frame_length < 2u)
        return receiver_fail(receiver, ZARC_ISOTP_FAIL_LENGTH, ZARC_DENIED);
    size_t total = ((size_t)(frame[0] & ZARC_ISOTP_PCI_KIND) << 8) | frame[1];
    size_t start = 2u;
    if (!total) {
        /* 32-bit length form: only legal on wider-than-classic frames. */
        if (receiver->config.frame_size <= ZARC_ISOTP_FRAME_MIN || frame_length < 6u)
            return receiver_fail(receiver, ZARC_ISOTP_FAIL_LENGTH, ZARC_DENIED);
        total = ((size_t)frame[2] << 24) | ((size_t)frame[3] << 16) |
            ((size_t)frame[4] << 8) | frame[5];
        start = 6u;
        if (total <= ZARC_ISOTP_FF_CLASSIC_MAX)
            return receiver_fail(receiver, ZARC_ISOTP_FAIL_LENGTH, ZARC_DENIED);
    }
    if (receiver->active) {
        /* A new first frame aborts the partial reception, as ISO-TP peers do. */
        ++receiver->restarts;
        receiver->active = false;
        receiver->offset = 0;
    }
    if (total > receiver->capacity || total > ZARC_ISOTP_PAYLOAD_MAX) {
        const enum zarc_result reported = emit_flow_control(receiver,
            ZARC_ISOTP_FC_OVERFLOW, flow_control, flow_control_capacity,
            flow_control_length);
        (void)reported;
        return receiver_fail(receiver, ZARC_ISOTP_FAIL_OVERFLOW, ZARC_DENIED);
    }
    if (frame_length <= start || total <= frame_length - start ||
        (frame_length <= ZARC_ISOTP_FRAME_MIN && total <= ZARC_ISOTP_SINGLE_MAX))
        return receiver_fail(receiver, ZARC_ISOTP_FAIL_LENGTH, ZARC_DENIED);
    const size_t chunk = frame_length - start;
    memcpy(receiver->data, frame + start, chunk);
    receiver->offset = chunk;
    receiver->expected = total;
    receiver->length = 0;
    receiver->sequence = 1u;
    receiver->block_count = 0;
    receiver->complete = false;
    receiver->active = true;
    receiver->deadline_ms = now_ms + receiver->config.n_cr_ms;
    return emit_flow_control(receiver, ZARC_ISOTP_FC_CTS, flow_control,
        flow_control_capacity, flow_control_length);
}

static enum zarc_result receive_consecutive(struct zarc_isotp_receiver *receiver,
    const uint8_t *frame, size_t frame_length, uint32_t now_ms,
    uint8_t *flow_control, size_t flow_control_capacity,
    size_t *flow_control_length)
{
    if (!receiver->active)
        return receiver_fail(receiver, ZARC_ISOTP_FAIL_UNEXPECTED, ZARC_DENIED);
    if ((frame[0] & ZARC_ISOTP_PCI_KIND) != receiver->sequence) {
        /* A gap is never accepted or skipped. */
        return receiver_fail(receiver, ZARC_ISOTP_FAIL_SEQUENCE, ZARC_DENIED);
    }
    receiver->sequence = (uint8_t)((receiver->sequence + 1u) & ZARC_ISOTP_PCI_KIND);
    size_t chunk = frame_length - 1u;
    if (!chunk)
        return receiver_fail(receiver, ZARC_ISOTP_FAIL_LENGTH, ZARC_DENIED);
    const size_t remaining = receiver->expected - receiver->offset;
    if (chunk > remaining) chunk = remaining;
    memcpy(receiver->data + receiver->offset, frame + 1, chunk);
    receiver->offset += chunk;
    ++receiver->block_count;
    if (receiver->offset >= receiver->expected) {
        receiver->length = receiver->expected;
        receiver->complete = true;
        receiver->active = false;
        receiver->deadline_ms = 0;
        return ZARC_OK;
    }
    receiver->deadline_ms = now_ms + receiver->config.n_cr_ms;
    if (receiver->config.block_size &&
        receiver->block_count >= receiver->config.block_size) {
        receiver->block_count = 0;
        return emit_flow_control(receiver, ZARC_ISOTP_FC_CTS, flow_control,
            flow_control_capacity, flow_control_length);
    }
    return ZARC_OK;
}

enum zarc_result zarc_isotp_receive(struct zarc_isotp_receiver *receiver,
    const uint8_t *frame, size_t frame_length, uint32_t now_ms,
    uint8_t *flow_control, size_t flow_control_capacity,
    size_t *flow_control_length)
{
    if (!receiver || !receiver->data || !frame || !flow_control ||
        !flow_control_length)
        return ZARC_INVALID;
    *flow_control_length = 0;
    if (receiver->complete) return ZARC_CONFLICT;
    if (receiver->failure != ZARC_ISOTP_NO_FAILURE) return ZARC_DENIED;
    if (!frame_length || frame_length > receiver->config.frame_size)
        return receiver_fail(receiver, ZARC_ISOTP_FAIL_LENGTH, ZARC_DENIED);
    switch (frame[0] & ZARC_ISOTP_PCI_MASK) {
    case ZARC_ISOTP_PCI_SF:
        if (receiver->active)
            return receiver_fail(receiver, ZARC_ISOTP_FAIL_UNEXPECTED, ZARC_DENIED);
        return receive_single(receiver, frame, frame_length);
    case ZARC_ISOTP_PCI_FF:
        return receive_first(receiver, frame, frame_length, now_ms, flow_control,
            flow_control_capacity, flow_control_length);
    case ZARC_ISOTP_PCI_CF:
        return receive_consecutive(receiver, frame, frame_length, now_ms,
            flow_control, flow_control_capacity, flow_control_length);
    default:
        return receiver_fail(receiver, ZARC_ISOTP_FAIL_UNEXPECTED, ZARC_DENIED);
    }
}

enum zarc_result zarc_isotp_receiver_poll(struct zarc_isotp_receiver *receiver,
    uint32_t now_ms)
{
    if (!receiver) return ZARC_INVALID;
    if (!receiver->active) return ZARC_OK;
    if (reached(now_ms, receiver->deadline_ms))
        return receiver_fail(receiver, ZARC_ISOTP_FAIL_TIMEOUT, ZARC_EXPIRED);
    return ZARC_OK;
}

bool zarc_isotp_receiver_complete(const struct zarc_isotp_receiver *receiver)
{
    return receiver && receiver->complete;
}

size_t zarc_isotp_receiver_length(const struct zarc_isotp_receiver *receiver)
{
    return receiver ? receiver->length : 0u;
}

enum zarc_isotp_failure zarc_isotp_receiver_failure(
    const struct zarc_isotp_receiver *receiver)
{
    return receiver ? receiver->failure : ZARC_ISOTP_FAIL_PARAMETER;
}
