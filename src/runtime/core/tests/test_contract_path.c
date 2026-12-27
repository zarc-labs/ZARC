/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/cyclic_exchange.h"
#include "zarc/isotp.h"
#include "zarc/observation_freshness.h"
#include "zarc/packed_signals.h"
#include <stdio.h>
#include <string.h>

#define CHECK(x) do { if (!(x)) { \
    printf("ZARC-CONTRACT FAIL line %d\n", __LINE__); return 1; } } while (0)

static int cyclic_test(void)
{
    struct zarc_cyclic_exchange exchange = {0};
    struct zarc_cyclic_exchange unavailable = {0};
    bool late = true;
    bool accepted = false;
    uint32_t age = 0;
    CHECK(zarc_cyclic_init(&exchange, 0, 5, ZARC_CYCLIC_HOLD) == ZARC_INVALID);
    CHECK(zarc_cyclic_init(&exchange, 100, 101, ZARC_CYCLIC_HOLD) == ZARC_INVALID);
    CHECK(zarc_cyclic_init(&exchange, 100, 10, (enum zarc_cyclic_miss_policy)7) ==
        ZARC_INVALID);
    CHECK(zarc_cyclic_init(&exchange, 100, 10, ZARC_CYCLIC_HOLD) == ZARC_OK);
    CHECK(zarc_cyclic_init(&exchange, 100, 10, ZARC_CYCLIC_HOLD) == ZARC_CONFLICT);
    CHECK(zarc_cyclic_availability(&exchange, 0, NULL) == ZARC_CYCLIC_STATE_ABSENT);
    CHECK(zarc_cyclic_transmit(&exchange, 1000, &late) == ZARC_OK && !late);
    CHECK(zarc_cyclic_transmit(&exchange, 1050, &late) == ZARC_CONFLICT);
    CHECK(zarc_cyclic_transmit(&exchange, 1100, &late) == ZARC_OK && !late);
    CHECK(zarc_cyclic_transmit(&exchange, 1211, &late) == ZARC_OK && late);
    CHECK(zarc_cyclic_receive(&exchange, 2000, &accepted) == ZARC_OK && accepted);
    CHECK(zarc_cyclic_availability(&exchange, 2005, &age) == ZARC_CYCLIC_STATE_VALID &&
        age == 5);
    CHECK(zarc_cyclic_receive(&exchange, 2010, &accepted) == ZARC_OK && accepted);
    CHECK(zarc_cyclic_receive(&exchange, 2111, &accepted) == ZARC_EXPIRED && !accepted &&
        exchange.missed == 1);
    CHECK(zarc_cyclic_availability(&exchange, 2161, &age) == ZARC_CYCLIC_STATE_STALE &&
        age == 151);
    /* Repeated polls after one outage must not inflate the count. */
    CHECK(zarc_cyclic_poll(&exchange, 2311) == ZARC_OK && exchange.missed == 3);
    CHECK(zarc_cyclic_poll(&exchange, 2311) == ZARC_OK && exchange.missed == 3);
    CHECK(zarc_cyclic_poll(&exchange, 2322) == ZARC_OK && exchange.missed == 4);
    CHECK(zarc_cyclic_poll(&exchange, 2311u + 0x80000000u) == ZARC_UNAVAILABLE);
    CHECK(zarc_cyclic_init(&unavailable, 100, 10, ZARC_CYCLIC_UNAVAILABLE) == ZARC_OK);
    CHECK(zarc_cyclic_receive(&unavailable, 0, &accepted) == ZARC_OK && accepted);
    CHECK(zarc_cyclic_availability(&unavailable, 10, &age) == ZARC_CYCLIC_STATE_VALID);
    CHECK(zarc_cyclic_availability(&unavailable, 11, &age) ==
        ZARC_CYCLIC_STATE_ABSENT);
    return 0;
}

static int packed_test(void)
{
    uint8_t frame[8];
    int64_t value = 0;
    int64_t minimum = 0;
    int64_t maximum = 0;
    const struct zarc_packed_signal intel_byte = {0, 8, 8, ZARC_SIGNAL_INTEL, false};
    const struct zarc_packed_signal motorola_byte = {7, 8, 8, ZARC_SIGNAL_MOTOROLA, false};
    const struct zarc_packed_signal nibble = {0, 4, 8, ZARC_SIGNAL_INTEL, true};
    const struct zarc_packed_signal wide = {8, 8, 8, ZARC_SIGNAL_INTEL, false};
    const struct zarc_packed_signal motorola_cross = {3, 12, 8, ZARC_SIGNAL_MOTOROLA, false};
    const struct zarc_packed_signal motorola_word = {7, 16, 8, ZARC_SIGNAL_MOTOROLA, false};
    const struct zarc_packed_signal signed_wide = {0, 64, 8, ZARC_SIGNAL_INTEL, true};
    const struct zarc_packed_signal unsigned_wide = {0, 64, 8, ZARC_SIGNAL_INTEL, false};
    const struct zarc_packed_signal empty = {0, 0, 8, ZARC_SIGNAL_INTEL, false};
    const struct zarc_packed_signal past_end = {60, 8, 8, ZARC_SIGNAL_INTEL, false};
    const struct zarc_packed_signal motorola_past_end = {7, 9, 1, ZARC_SIGNAL_MOTOROLA, false};

    memset(frame, 0, sizeof frame);
    CHECK(zarc_packed_encode(&intel_byte, 0xA5, frame, sizeof frame) == ZARC_OK);
    CHECK(frame[0] == 0xA5u);
    CHECK(zarc_packed_decode(&intel_byte, frame, sizeof frame, &value) == ZARC_OK);
    CHECK(value == 0xA5);

    memset(frame, 0, sizeof frame);
    CHECK(zarc_packed_encode(&motorola_byte, 0xA5, frame, sizeof frame) == ZARC_OK);
    CHECK(frame[0] == 0xA5u);
    CHECK(zarc_packed_decode(&motorola_byte, frame, sizeof frame, &value) == ZARC_OK);
    CHECK(value == 0xA5);

    CHECK(zarc_packed_bounds(&nibble, &minimum, &maximum) == ZARC_OK);
    CHECK(minimum == -8 && maximum == 7);
    memset(frame, 0, sizeof frame);
    frame[3] = 0xFFu;
    CHECK(zarc_packed_encode(&nibble, -3, frame, sizeof frame) == ZARC_OK);
    CHECK((frame[0] & 0x0Fu) == 0x0Du && frame[3] == 0xFFu);
    CHECK(zarc_packed_decode(&nibble, frame, sizeof frame, &value) == ZARC_OK);
    CHECK(value == -3);
    value = 77;
    CHECK(zarc_packed_encode(&nibble, 8, frame, sizeof frame) == ZARC_INVALID);
    CHECK((frame[0] & 0x0Fu) == 0x0Du && value == 77);

    memset(frame, 0, sizeof frame);
    frame[0] = 0x5Au;
    CHECK(zarc_packed_encode(&wide, 0x11, frame, sizeof frame) == ZARC_OK);
    CHECK(frame[0] == 0x5Au && frame[1] == 0x11u);

    memset(frame, 0, sizeof frame);
    CHECK(zarc_packed_encode(&motorola_cross, 0xABC, frame, sizeof frame) == ZARC_OK);
    CHECK(zarc_packed_decode(&motorola_cross, frame, sizeof frame, &value) == ZARC_OK);
    CHECK(value == 0xABC);

    /* Non-palindromic Motorola golden vectors (MD-D1-01): the whole-byte
     * mask is 1 << (position % 8u), so the low value bit lands at bit 0 of
     * byte 0 and the high value bit at bit 7; the 16-bit field stores its
     * high byte first across the byte boundary. */
    memset(frame, 0, sizeof frame);
    CHECK(zarc_packed_encode(&motorola_byte, 0x01, frame, sizeof frame) == ZARC_OK);
    CHECK(frame[0] == 0x01u);
    CHECK(zarc_packed_decode(&motorola_byte, frame, sizeof frame, &value) == ZARC_OK);
    CHECK(value == 1);

    memset(frame, 0, sizeof frame);
    CHECK(zarc_packed_encode(&motorola_byte, 0x80, frame, sizeof frame) == ZARC_OK);
    CHECK(frame[0] == 0x80u);
    CHECK(zarc_packed_decode(&motorola_byte, frame, sizeof frame, &value) == ZARC_OK);
    CHECK(value == 128);

    memset(frame, 0, sizeof frame);
    CHECK(zarc_packed_encode(&motorola_word, 0x1234, frame, sizeof frame) == ZARC_OK);
    CHECK(frame[0] == 0x12u && frame[1] == 0x34u);
    CHECK(zarc_packed_decode(&motorola_word, frame, sizeof frame, &value) == ZARC_OK);
    CHECK(value == 0x1234);

    CHECK(zarc_packed_bounds(&signed_wide, &minimum, &maximum) == ZARC_OK);
    CHECK(minimum == INT64_MIN && maximum == INT64_MAX);
    memset(frame, 0, sizeof frame);
    CHECK(zarc_packed_encode(&signed_wide, -1, frame, sizeof frame) == ZARC_OK);
    CHECK(zarc_packed_decode(&signed_wide, frame, sizeof frame, &value) == ZARC_OK);
    CHECK(value == -1);

    CHECK(zarc_packed_encode(&unsigned_wide, 1, frame, sizeof frame) ==
        ZARC_INCOMPATIBLE);
    CHECK(zarc_packed_encode(&empty, 1, frame, sizeof frame) == ZARC_INVALID);
    CHECK(zarc_packed_encode(&past_end, 1, frame, sizeof frame) == ZARC_INVALID);
    CHECK(zarc_packed_encode(&motorola_past_end, 1, frame, sizeof frame) ==
        ZARC_INVALID);
    CHECK(zarc_packed_encode(&intel_byte, 0x1FF, frame, sizeof frame) ==
        ZARC_INVALID);
    value = 99;
    CHECK(zarc_packed_decode(&intel_byte, frame, 0, &value) == ZARC_INVALID &&
        value == 99);
    return 0;
}

static struct zarc_isotp_config isotp_config(uint8_t block_size, uint8_t stmin_ms)
{
    struct zarc_isotp_config config = {0};
    config.frame_size = 8;
    config.block_size = block_size;
    config.stmin_ms = stmin_ms;
    config.max_wait = 1;
    config.n_bs_ms = 1000;
    config.n_cr_ms = 1000;
    return config;
}

static void fill_payload(uint8_t *payload, size_t length)
{
    for (size_t index = 0; index < length; ++index)
        payload[index] = (uint8_t)(index * 7u + 3u);
}

static int isotp_single_test(void)
{
    const struct zarc_isotp_config config = isotp_config(0, 0);
    const uint8_t payload[5] = {1, 2, 3, 4, 5};
    struct zarc_isotp_sender sender = {0};
    struct zarc_isotp_receiver receiver = {0};
    uint8_t frame[8];
    uint8_t received[8];
    uint8_t flow_control[8];
    size_t frame_length = 0;
    size_t flow_length = 0;
    CHECK(zarc_isotp_config_validate(&config) == ZARC_OK);
    CHECK(zarc_isotp_send_begin(&sender, &config, payload, 0, 10, frame,
        sizeof frame, &frame_length) == ZARC_INVALID);
    CHECK(zarc_isotp_send_begin(&sender, &config, payload, sizeof payload, 10,
        frame, sizeof frame, &frame_length) == ZARC_OK);
    CHECK(frame_length == 8 && frame[0] == 0x05u && frame[1] == 1u);
    CHECK(zarc_isotp_sender_complete(&sender));
    CHECK(zarc_isotp_receiver_open(&receiver, &config, received,
        sizeof received) == ZARC_OK);
    CHECK(zarc_isotp_receive(&receiver, frame, frame_length, 11, flow_control,
        sizeof flow_control, &flow_length) == ZARC_OK);
    CHECK(flow_length == 0 && zarc_isotp_receiver_complete(&receiver));
    CHECK(zarc_isotp_receiver_length(&receiver) == sizeof payload);
    CHECK(memcmp(received, payload, sizeof payload) == 0);
    CHECK(zarc_isotp_receiver_failure(&receiver) == ZARC_ISOTP_NO_FAILURE);
    return 0;
}

static int isotp_segmented_test(void)
{
    const struct zarc_isotp_config config = isotp_config(2, 5);
    uint8_t payload[30];
    uint8_t received[32];
    struct zarc_isotp_sender sender = {0};
    struct zarc_isotp_receiver receiver = {0};
    uint8_t frame[8];
    uint8_t flow_control[8];
    size_t frame_length = 0;
    size_t flow_length = 0;
    fill_payload(payload, sizeof payload);
    CHECK(zarc_isotp_send_begin(&sender, &config, payload, sizeof payload, 1000,
        frame, sizeof frame, &frame_length) == ZARC_OK);
    CHECK(frame_length == 8 && frame[0] == 0x10u && frame[1] == 30u);
    CHECK(!zarc_isotp_sender_complete(&sender));
    CHECK(zarc_isotp_receiver_open(&receiver, &config, received,
        sizeof received) == ZARC_OK);
    CHECK(zarc_isotp_receive(&receiver, frame, frame_length, 1001, flow_control,
        sizeof flow_control, &flow_length) == ZARC_OK);
    CHECK(flow_length == 8 && flow_control[0] == 0x30u &&
        flow_control[1] == 2u && flow_control[2] == 5u);
    CHECK(zarc_isotp_send_flow_control(&sender, flow_control, flow_length,
        1002) == ZARC_OK);
    /* The receiver's separation time bounds the next frame. */
    CHECK(zarc_isotp_send_next(&sender, 1006, frame, sizeof frame,
        &frame_length) == ZARC_CONFLICT);
    CHECK(zarc_isotp_send_next(&sender, 1007, frame, sizeof frame,
        &frame_length) == ZARC_OK);
    CHECK(frame[0] == 0x21u);
    CHECK(zarc_isotp_receive(&receiver, frame, frame_length, 1008, flow_control,
        sizeof flow_control, &flow_length) == ZARC_OK);
    CHECK(flow_length == 0 && !zarc_isotp_receiver_complete(&receiver));
    CHECK(zarc_isotp_send_next(&sender, 1012, frame, sizeof frame,
        &frame_length) == ZARC_OK);
    CHECK(frame[0] == 0x22u);
    CHECK(zarc_isotp_receive(&receiver, frame, frame_length, 1013, flow_control,
        sizeof flow_control, &flow_length) == ZARC_OK);
    /* The announced block size is exhausted, so a new flow control is due. */
    CHECK(flow_length == 8 && flow_control[0] == 0x30u);
    CHECK(zarc_isotp_send_next(&sender, 1018, frame, sizeof frame,
        &frame_length) == ZARC_CONFLICT);
    CHECK(zarc_isotp_send_flow_control(&sender, flow_control, flow_length,
        1019) == ZARC_OK);
    CHECK(zarc_isotp_send_next(&sender, 1024, frame, sizeof frame,
        &frame_length) == ZARC_OK);
    CHECK(frame[0] == 0x23u);
    CHECK(zarc_isotp_receive(&receiver, frame, frame_length, 1025, flow_control,
        sizeof flow_control, &flow_length) == ZARC_OK);
    CHECK(!zarc_isotp_receiver_complete(&receiver));
    CHECK(zarc_isotp_send_next(&sender, 1029, frame, sizeof frame,
        &frame_length) == ZARC_OK);
    CHECK(frame[0] == 0x24u);
    CHECK(zarc_isotp_receiver_complete(&receiver) == false);
    CHECK(zarc_isotp_receive(&receiver, frame, frame_length, 1030, flow_control,
        sizeof flow_control, &flow_length) == ZARC_OK);
    CHECK(zarc_isotp_receiver_complete(&receiver));
    CHECK(zarc_isotp_receiver_length(&receiver) == sizeof payload);
    CHECK(memcmp(received, payload, sizeof payload) == 0);
    CHECK(zarc_isotp_sender_complete(&sender));
    CHECK(zarc_isotp_sender_failure(&sender) == ZARC_ISOTP_NO_FAILURE);
    return 0;
}

/* MD-D1-09: the STmin disposition is pinned here, not changed. ISO 15765-2
 * defines the flow-control separation byte as 0x00..0x7F for 0..127 ms, reserves
 * 0x80..0xF0, and carries sub-millisecond separation in 0xF1..0xF9 (100 us..900
 * us). This module's time base is a whole millisecond (zarc_isotp_config
 * .stmin_ms, validated to 127), so the sub-millisecond band is quantized UP to
 * 1 ms: the sender is never faster than the receiver asked for, at the cost of at
 * most one tick per consecutive frame. Reserved and out-of-range bytes are
 * refused as a malformed flow control and abort the transfer; they are never
 * quietly read as 0 ms or as 127 ms. Both halves are asserted so a future change
 * of either choice is deliberate. */
static int isotp_separation_time_test(void)
{
    const struct zarc_isotp_config config = isotp_config(0, 0);
    uint8_t payload[40];
    uint8_t frame[8];
    uint8_t flow_control[8];
    size_t frame_length = 0;
    size_t index = 0;
    static const struct {
        uint8_t byte;
        uint8_t ms;
    } accepted[] = {
        {0x00u, 0u}, {0x01u, 1u}, {0x2Au, 42u}, {0x7Fu, 127u},
        {0xF1u, 1u}, {0xF5u, 1u}, {0xF9u, 1u}
    };
    static const uint8_t refused[] = {0x80u, 0xB3u, 0xF0u, 0xFAu, 0xFFu};
    fill_payload(payload, sizeof payload);

    for (index = 0; index < sizeof accepted / sizeof accepted[0]; ++index) {
        struct zarc_isotp_sender sender = {0};
        CHECK(zarc_isotp_send_begin(&sender, &config, payload, sizeof payload, 100,
            frame, sizeof frame, &frame_length) == ZARC_OK);
        CHECK(sender.waiting_flow_control && !sender.complete);
        flow_control[0] = 0x30u;
        flow_control[1] = 0u;
        flow_control[2] = accepted[index].byte;
        CHECK(zarc_isotp_send_flow_control(&sender, flow_control, 3u, 200) == ZARC_OK);
        CHECK(sender.stmin_ms == accepted[index].ms);
        CHECK(sender.next_ms == 200u + accepted[index].ms);
        CHECK(sender.failure == ZARC_ISOTP_NO_FAILURE);
        CHECK(!sender.waiting_flow_control);
        /* The granted separation time actually bounds the next frame: one tick
         * early is refused without emitting, at the deadline it is emitted. */
        CHECK(zarc_isotp_send_next(&sender, 199u, frame, sizeof frame,
            &frame_length) == ZARC_CONFLICT);
        if (accepted[index].ms > 1u)
            CHECK(zarc_isotp_send_next(&sender, 199u + accepted[index].ms, frame,
                sizeof frame, &frame_length) == ZARC_CONFLICT);
        CHECK(zarc_isotp_send_next(&sender, 200u + accepted[index].ms, frame,
            sizeof frame, &frame_length) == ZARC_OK);
        CHECK(frame[0] == 0x21u && frame_length == 8u);
    }

    /* A sub-millisecond request is quantized up, never down to zero: with the
     * 0xF1 byte the sender must not be permitted to emit at the arrival tick. */
    struct zarc_isotp_sender quantized = {0};
    CHECK(zarc_isotp_send_begin(&quantized, &config, payload, sizeof payload, 100,
        frame, sizeof frame, &frame_length) == ZARC_OK);
    flow_control[0] = 0x30u;
    flow_control[1] = 0u;
    flow_control[2] = 0xF1u;
    CHECK(zarc_isotp_send_flow_control(&quantized, flow_control, 3u, 300) == ZARC_OK);
    CHECK(quantized.stmin_ms == 1u && quantized.next_ms == 301u);
    CHECK(zarc_isotp_send_next(&quantized, 300u, frame, sizeof frame,
        &frame_length) == ZARC_CONFLICT);

    /* Reserved and out-of-range bytes abort the transfer instead of being
     * guessed, and the refusal is observable on the sender. */
    for (index = 0; index < sizeof refused / sizeof refused[0]; ++index) {
        struct zarc_isotp_sender sender = {0};
        CHECK(zarc_isotp_send_begin(&sender, &config, payload, sizeof payload, 100,
            frame, sizeof frame, &frame_length) == ZARC_OK);
        flow_control[0] = 0x30u;
        flow_control[1] = 0u;
        flow_control[2] = refused[index];
        CHECK(zarc_isotp_send_flow_control(&sender, flow_control, 3u, 200) == ZARC_DENIED);
        CHECK(sender.failure == ZARC_ISOTP_FAIL_FLOW_CONTROL);
        CHECK(!sender.started && !sender.waiting_flow_control && !sender.complete);
        CHECK(sender.stmin_ms == 0u && sender.next_ms == 0u);
        /* Nothing continues: the aborted transfer cannot emit a further frame. */
        CHECK(zarc_isotp_send_next(&sender, 201u, frame, sizeof frame,
            &frame_length) == ZARC_CONFLICT && frame_length == 0u);
    }
    return 0;
}

static int isotp_failure_test(void)
{
    const struct zarc_isotp_config config = isotp_config(0, 0);
    uint8_t payload[20];
    uint8_t received[64];
    uint8_t frame[8];
    uint8_t flow_control[8];
    size_t frame_length = 0;
    size_t flow_length = 0;
    fill_payload(payload, sizeof payload);

    /* Sender flow-control timeout. */
    struct zarc_isotp_sender sender = {0};
    CHECK(zarc_isotp_send_begin(&sender, &config, payload, sizeof payload, 0,
        frame, sizeof frame, &frame_length) == ZARC_OK);
    CHECK(zarc_isotp_sender_poll(&sender, 999) == ZARC_OK);
    CHECK(zarc_isotp_sender_poll(&sender, 1000) == ZARC_EXPIRED);
    CHECK(zarc_isotp_sender_failure(&sender) == ZARC_ISOTP_FAIL_TIMEOUT);

    /* Receiver timeout between consecutive frames. */
    struct zarc_isotp_receiver receiver = {0};
    CHECK(zarc_isotp_receiver_open(&receiver, &config, received,
        sizeof received) == ZARC_OK);
    CHECK(zarc_isotp_receive(&receiver, frame, frame_length, 0, flow_control,
        sizeof flow_control, &flow_length) == ZARC_OK);
    CHECK(zarc_isotp_receiver_poll(&receiver, 999) == ZARC_OK);
    CHECK(zarc_isotp_receiver_poll(&receiver, 1000) == ZARC_EXPIRED);
    CHECK(zarc_isotp_receiver_failure(&receiver) == ZARC_ISOTP_FAIL_TIMEOUT);
    CHECK(zarc_isotp_receive(&receiver, frame, frame_length, 1001, flow_control,
        sizeof flow_control, &flow_length) == ZARC_DENIED);

    /* Wrong sequence number is refused, never skipped. */
    CHECK(zarc_isotp_receiver_open(&receiver, &config, received,
        sizeof received) == ZARC_OK);
    CHECK(zarc_isotp_receive(&receiver, frame, frame_length, 2000, flow_control,
        sizeof flow_control, &flow_length) == ZARC_OK);
    frame[0] = 0x22u;
    CHECK(zarc_isotp_receive(&receiver, frame, frame_length, 2001, flow_control,
        sizeof flow_control, &flow_length) == ZARC_DENIED);
    CHECK(zarc_isotp_receiver_failure(&receiver) == ZARC_ISOTP_FAIL_SEQUENCE);

    /* A payload above the receiver capacity is refused with overflow. */
    frame[0] = 0x10u;
    frame[1] = 20u;
    CHECK(zarc_isotp_receiver_open(&receiver, &config, received, 16) == ZARC_OK);
    CHECK(zarc_isotp_receive(&receiver, frame, frame_length, 3000, flow_control,
        sizeof flow_control, &flow_length) == ZARC_DENIED);
    CHECK(zarc_isotp_receiver_failure(&receiver) == ZARC_ISOTP_FAIL_OVERFLOW);
    CHECK(flow_length == 8 && flow_control[0] == 0x32u);

    /* Flow control: wait limit, overflow and reserved separation time. */
    CHECK(zarc_isotp_send_begin(&sender, &config, payload, sizeof payload, 4000,
        frame, sizeof frame, &frame_length) == ZARC_OK);
    flow_control[0] = 0x31u;
    CHECK(zarc_isotp_send_flow_control(&sender, flow_control, 3, 4001) == ZARC_OK);
    CHECK(zarc_isotp_send_flow_control(&sender, flow_control, 3, 4002) ==
        ZARC_UNAVAILABLE);
    CHECK(zarc_isotp_sender_failure(&sender) == ZARC_ISOTP_FAIL_BUSY);

    CHECK(zarc_isotp_send_begin(&sender, &config, payload, sizeof payload, 5000,
        frame, sizeof frame, &frame_length) == ZARC_OK);
    flow_control[0] = 0x32u;
    CHECK(zarc_isotp_send_flow_control(&sender, flow_control, 3, 5001) ==
        ZARC_DENIED);
    CHECK(zarc_isotp_sender_failure(&sender) == ZARC_ISOTP_FAIL_OVERFLOW);

    CHECK(zarc_isotp_send_begin(&sender, &config, payload, sizeof payload, 6000,
        frame, sizeof frame, &frame_length) == ZARC_OK);
    flow_control[0] = 0x30u;
    flow_control[1] = 0;
    flow_control[2] = 0x80u;
    CHECK(zarc_isotp_send_flow_control(&sender, flow_control, 3, 6001) ==
        ZARC_DENIED);
    CHECK(zarc_isotp_sender_failure(&sender) == ZARC_ISOTP_FAIL_FLOW_CONTROL);
    CHECK(zarc_isotp_send_next(&sender, 6100, frame, sizeof frame,
        &frame_length) == ZARC_CONFLICT);
    return 0;
}

static int isotp_wide_frame_test(void)
{
    struct zarc_isotp_config config = isotp_config(0, 0);
    struct zarc_isotp_receiver receiver = {0};
    uint8_t frame[16];
    uint8_t received[64];
    uint8_t flow_control[16];
    size_t flow_length = 0;
    config.frame_size = 16;
    CHECK(zarc_isotp_config_validate(&config) == ZARC_OK);
    CHECK(zarc_isotp_receiver_open(&receiver, &config, received,
        sizeof received) == ZARC_OK);
    memset(frame, 0, sizeof frame);
    frame[0] = 0x00u;
    frame[1] = 10u;
    fill_payload(frame + 2, 10);
    CHECK(zarc_isotp_receive(&receiver, frame, sizeof frame, 100, flow_control,
        sizeof flow_control, &flow_length) == ZARC_OK);
    CHECK(zarc_isotp_receiver_complete(&receiver));
    CHECK(zarc_isotp_receiver_length(&receiver) == 10);
    CHECK(memcmp(received, frame + 2, 10) == 0);
    /* The classic single-frame length field cannot exceed 7 bytes. */
    config.frame_size = 8;
    CHECK(zarc_isotp_receiver_open(&receiver, &config, received,
        sizeof received) == ZARC_OK);
    frame[0] = 0x08u;
    CHECK(zarc_isotp_receive(&receiver, frame, 8, 200, flow_control,
        sizeof flow_control, &flow_length) == ZARC_DENIED);
    CHECK(zarc_isotp_receiver_failure(&receiver) == ZARC_ISOTP_FAIL_LENGTH);
    return 0;
}

static int freshness_test(void)
{
    struct zarc_freshness_tracker tracker = {0};
    struct zarc_freshness_contract contract = {11, 22, 33, -5, 3, 40};
    struct zarc_freshness_sample sample = {11, 33, 7, 2, 1, 1005,
        ZARC_OBSERVATION_GOOD, ZARC_OBSERVATION_ORIGIN_SIMULATED};
    struct zarc_native_observation observation;
    uint32_t transit = 1;
    uint32_t age = 1;
    CHECK(zarc_freshness_configure(&tracker, &contract) == ZARC_OK);
    CHECK(zarc_freshness_configure(&tracker, &contract) == ZARC_CONFLICT);
    CHECK(zarc_freshness_poll(&tracker, 22, 1000, &age) == ZARC_FRESHNESS_UNKNOWN);
    CHECK(zarc_freshness_assess(&tracker, &sample, 22, 1003, &transit, &age) ==
        ZARC_FRESHNESS_VALID);
    CHECK(transit == 3 && age == 6);
    /* A repeated sequence is never current. */
    CHECK(zarc_freshness_assess(&tracker, &sample, 22, 1004, &transit, &age) ==
        ZARC_FRESHNESS_UNKNOWN);
    CHECK(transit == 0 && age == 0 && tracker.refusals == 1);
    sample.sequence = 2;
    sample.produced_ms = 1010;
    CHECK(zarc_freshness_assess(&tracker, &sample, 22, 1010, &transit, &age) ==
        ZARC_FRESHNESS_VALID);
    /* A sample the producer declares invalid is stale, not current. */
    sample.sequence = 3;
    sample.quality = ZARC_OBSERVATION_INVALID;
    CHECK(zarc_freshness_assess(&tracker, &sample, 22, 1012, &transit, &age) ==
        ZARC_FRESHNESS_STALE);
    CHECK(zarc_freshness_poll(&tracker, 22, 1013, &age) == ZARC_FRESHNESS_STALE);
    CHECK(zarc_freshness_poll(&tracker, 22, 1011, &age) == ZARC_FRESHNESS_UNKNOWN);
    CHECK(age == 0);
    /* Transit beyond the contract bound is stale even with good quality. */
    sample.sequence = 4;
    sample.quality = ZARC_OBSERVATION_GOOD;
    sample.produced_ms = 1010;
    CHECK(zarc_freshness_assess(&tracker, &sample, 22, 1060, &transit, &age) ==
        ZARC_FRESHNESS_STALE);
    CHECK(transit == 55 && age == 58);
    CHECK(zarc_freshness_poll(&tracker, 22, 1061, &age) == ZARC_FRESHNESS_STALE);
    /* A producer restart is visible through identity alone and resets the
     * sequence baseline without a new link session. */
    sample.boot_epoch = 8;
    sample.generation = 1;
    sample.sequence = 1;
    sample.produced_ms = 1062;
    CHECK(zarc_freshness_assess(&tracker, &sample, 22, 1070, &transit, &age) ==
        ZARC_FRESHNESS_VALID);
    CHECK(tracker.restarts == 1 && tracker.changes == 2);
    /* Unknown synchronization and unknown clock identities are refused. */
    sample.sequence = 2;
    sample.sync_epoch = 34;
    sample.produced_ms = 1070;
    CHECK(zarc_freshness_assess(&tracker, &sample, 22, 1075, &transit, &age) ==
        ZARC_FRESHNESS_UNKNOWN);
    sample.sync_epoch = 33;
    sample.clock = 12;
    CHECK(zarc_freshness_assess(&tracker, &sample, 22, 1075, &transit, &age) ==
        ZARC_FRESHNESS_UNKNOWN);
    sample.clock = 11;
    CHECK(zarc_freshness_assess(&tracker, &sample, 23, 1075, &transit, &age) ==
        ZARC_FRESHNESS_UNKNOWN);
    /* Current validity decays without a new sample. */
    CHECK(zarc_freshness_poll(&tracker, 22, 1090, &age) == ZARC_FRESHNESS_VALID);
    CHECK(age == 36);
    CHECK(zarc_freshness_poll(&tracker, 22, 1200, &age) == ZARC_FRESHNESS_STALE);
    CHECK(age == 146);
    /* A receiver clock regression latches a clock fault. */
    CHECK(zarc_freshness_assess(&tracker, &sample, 22, 1069, &transit, &age) ==
        ZARC_FRESHNESS_UNKNOWN);
    CHECK(tracker.clock_fault);
    sample.sequence = 3;
    sample.produced_ms = 1075;
    CHECK(zarc_freshness_assess(&tracker, &sample, 22, 1080, &transit, &age) ==
        ZARC_FRESHNESS_UNKNOWN);

    CHECK(zarc_freshness_stamp(&sample, 42, "ecu-a", &observation) == ZARC_OK);
    CHECK(observation.version == 1 && observation.epoch == 8 &&
        observation.generation == 1 && observation.tick == 1075 &&
        observation.value == 42 && observation.quality == ZARC_OBSERVATION_GOOD);
    CHECK(strcmp(observation.producer, "ecu-a") == 0);
    /* The declared origin travels into the stamped record (M-07). */
    CHECK(observation.origin == ZARC_OBSERVATION_ORIGIN_SIMULATED);
    sample.origin = ZARC_OBSERVATION_ORIGIN_MAX + 1u;
    CHECK(zarc_freshness_stamp(&sample, 42, "ecu-a", &observation) == ZARC_INVALID);
    sample.origin = ZARC_OBSERVATION_ORIGIN_UNKNOWN;
    CHECK(zarc_freshness_stamp(&sample, 42, "ecu-a", &observation) == ZARC_OK &&
        observation.origin == ZARC_OBSERVATION_ORIGIN_UNKNOWN);
    sample.origin = ZARC_OBSERVATION_ORIGIN_SIMULATED;
    CHECK(zarc_freshness_stamp(&sample, 42,
        "0123456789012345678901234567890123", &observation) == ZARC_INVALID);

    struct zarc_freshness_tracker invalid = {0};
    struct zarc_freshness_contract broken = {0, 22, 33, 0, 3, 40};
    CHECK(zarc_freshness_configure(&invalid, &broken) == ZARC_INVALID);
    broken.producer_clock = 11;
    broken.uncertainty_ms = 0;
    CHECK(zarc_freshness_configure(&invalid, &broken) == ZARC_INVALID);
    broken.uncertainty_ms = 60001;
    CHECK(zarc_freshness_configure(&invalid, &broken) == ZARC_INVALID);
    return 0;
}

int main(void)
{
    if (cyclic_test() || packed_test() || isotp_single_test() ||
        isotp_segmented_test() || isotp_separation_time_test() ||
        isotp_failure_test() ||
        isotp_wide_frame_test() || freshness_test())
        return 1;
    printf("ZARC-CONTRACT PASS\n");
    return 0;
}
