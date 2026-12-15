/* SPDX-License-Identifier: Apache-2.0 */
#include "observation.h"
#include "../../src/runtime/core/tests/test_check.h"
#include <stdio.h>
#include <string.h>
#if defined(_WIN32)
#include <fcntl.h>
#include <io.h>
#endif

static zarc_observation fixture(void) {
    zarc_observation o = {0};
    o.version = 1; o.epoch = 1; o.value = -1; o.quality = 2;
    /* Emitted by this test peer, so the honest origin is fixture. */
    o.origin = ZARC_OBS_ORIGIN_FIXTURE;
    o.producer_length = 5;
    memcpy(o.producer, "ECU_A", 5);
    return o;
}
static int selftest(zarc_obs_binding binding) {
    uint8_t bytes[ZARC_OBS_WIRE_MAX], before[ZARC_OBS_WIRE_MAX];
    zarc_observation o = fixture(), dest;
    uint8_t dest_before[sizeof dest];
    size_t written = 999;
    memset(bytes, 0x55, sizeof bytes); memcpy(before, bytes, sizeof bytes);
    ZARC_TEST_CHECK(zarc_obs_encode(binding, &o, bytes, 1, &written) == ZARC_OBS_LIMIT);
    ZARC_TEST_CHECK(written == 999 && memcmp(bytes, before, sizeof bytes) == 0);
    o.quality = 3;
    ZARC_TEST_CHECK(zarc_obs_encode(binding, &o, bytes, sizeof bytes, &written) == ZARC_OBS_INVALID);
    ZARC_TEST_CHECK(written == 999 && memcmp(bytes, before, sizeof bytes) == 0);
    o = fixture();
    ZARC_TEST_CHECK(zarc_obs_encode(binding, &o, bytes, sizeof bytes, &written) == ZARC_OBS_OK);
    memset(&dest, 0xa5, sizeof dest); memcpy(dest_before, &dest, sizeof dest);
    ZARC_TEST_CHECK(zarc_obs_decode(binding, bytes, written - 1, &dest) == ZARC_OBS_INVALID);
    ZARC_TEST_CHECK(memcmp(&dest, dest_before, sizeof dest) == 0);
    ZARC_TEST_CHECK(zarc_obs_decode(binding, bytes, ZARC_OBS_WIRE_MAX + 1u, &dest) == ZARC_OBS_LIMIT);
    ZARC_TEST_CHECK(memcmp(&dest, dest_before, sizeof dest) == 0);
    ZARC_TEST_CHECK(zarc_obs_decode(binding, bytes, written, &dest) == ZARC_OBS_OK);
    ZARC_TEST_CHECK(dest.version == 1 && dest.epoch == 1 && dest.generation == 0 && dest.tick == 0);
    ZARC_TEST_CHECK(dest.value == -1 && dest.quality == 2 && dest.producer_length == 5);
    ZARC_TEST_CHECK(memcmp(dest.producer, "ECU_A", 5) == 0);
    ZARC_TEST_CHECK(dest.origin == ZARC_OBS_ORIGIN_FIXTURE);
    /* An unlabelled record is refused; the zero default is never an implicit
       claim of some origin, and it never reaches the wire. */
    zarc_observation unlabelled = fixture();
    unlabelled.origin = 0;
    ZARC_TEST_CHECK(zarc_obs_encode(binding, &unlabelled, bytes, sizeof bytes, &written) == ZARC_OBS_INVALID);
    /* Every generated token round-trips exactly, so the handwritten table
       cannot silently drop one that the generated contract declares. */
    for (uint8_t id = 1u; id <= ZARC_OBS_ORIGIN_COUNT; ++id) {
        zarc_observation tagged = fixture();
        tagged.origin = id;
        ZARC_TEST_CHECK(zarc_obs_encode(binding, &tagged, bytes, sizeof bytes, &written) == ZARC_OBS_OK);
        ZARC_TEST_CHECK(zarc_obs_decode(binding, bytes, written, &dest) == ZARC_OBS_OK && dest.origin == id);
    }
    return 0;
}
/* Host-only stream fixture; the receiver owns lifecycle and admission. */
static int emit_frame(zarc_obs_binding binding, uint8_t kind, const zarc_observation *record) {
    uint8_t output[ZARC_OBS_WIRE_MAX];
    size_t written;
    if (zarc_obs_encode(binding, record, output, sizeof output, &written) != ZARC_OBS_OK) return 1;
    uint8_t header[3] = {kind, (uint8_t)(written >> 8), (uint8_t)written};
    return fwrite(header, 1, sizeof header, stdout) != sizeof header ||
           fwrite(output, 1, written, stdout) != written || fflush(stdout) != 0;
}
static int framed_sequence(zarc_obs_binding binding) {
    zarc_observation record = fixture();
    record.quality = 1;
    if (emit_frame(binding, 1, &record)) return 1;
    record.generation = 1; record.tick = 1; record.value = 10;
    if (emit_frame(binding, 2, &record)) return 1;
    record.generation = 3; record.tick = 3; record.value = 30;
    if (emit_frame(binding, 2, &record)) return 1;
    return emit_frame(binding, 1, &record);
}
int main(int argc, char **argv) {
#if defined(_WIN32)
    /* A Windows CRT stream is text mode by default, which would rewrite every
       0x0A in a wire payload on output and collapse CRLF on input. The peer must
       move bytes, not characters, so both streams are forced binary. */
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
#endif
    if (argc != 3) return 2;
    zarc_obs_binding binding;
    if (strcmp(argv[1], "protobuf") == 0) binding = ZARC_OBS_PROTOBUF;
    else if (strcmp(argv[1], "cbor") == 0) binding = ZARC_OBS_CBOR;
    else if (strcmp(argv[1], "json") == 0) binding = ZARC_OBS_JSON;
    else return 2;
    if (strcmp(argv[2], "selftest") == 0) return selftest(binding);
    if (strcmp(argv[2], "framed-sequence") == 0) return framed_sequence(binding);
    if (strcmp(argv[2], "framed-restart") == 0) {
        zarc_observation restarted = fixture();
        restarted.epoch = 2; restarted.quality = 1; restarted.value = 7;
        return emit_frame(binding, 1, &restarted);
    }
    zarc_observation record;
    uint8_t output[ZARC_OBS_WIRE_MAX];
    size_t written;
    int framed = strcmp(argv[2], "framed-fixture") == 0;
    if (framed || strcmp(argv[2], "fixture") == 0) {
        record = fixture();
        if (framed) record.quality = 1;
    }
    else if (strcmp(argv[2], "roundtrip") == 0) {
        uint8_t input[ZARC_OBS_WIRE_MAX + 1u];
        size_t length = fread(input, 1, sizeof input, stdin);
        if (ferror(stdin) || zarc_obs_decode(binding, input, length, &record) != ZARC_OBS_OK) return 1;
    } else return 2;
    if (zarc_obs_encode(binding, &record, output, sizeof output, &written) != ZARC_OBS_OK) return 1;
    if (framed) {
        uint8_t header[3] = {1, (uint8_t)(written >> 8), (uint8_t)written};
        if (fwrite(header, 1, sizeof header, stdout) != sizeof header) return 1;
    }
    return fwrite(output, 1, written, stdout) == written && fflush(stdout) == 0 ? 0 : 1;
}
