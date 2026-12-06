/* SPDX-License-Identifier: MIT */
#include "observation.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static zarc_observation fixture(void) {
    zarc_observation o = {0};
    o.version = 1; o.epoch = 1; o.value = -1; o.quality = 2;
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
    assert(zarc_obs_encode(binding, &o, bytes, 1, &written) == ZARC_OBS_LIMIT);
    assert(written == 999 && memcmp(bytes, before, sizeof bytes) == 0);
    o.quality = 3;
    assert(zarc_obs_encode(binding, &o, bytes, sizeof bytes, &written) == ZARC_OBS_INVALID);
    assert(written == 999 && memcmp(bytes, before, sizeof bytes) == 0);
    o = fixture();
    assert(zarc_obs_encode(binding, &o, bytes, sizeof bytes, &written) == ZARC_OBS_OK);
    memset(&dest, 0xa5, sizeof dest); memcpy(dest_before, &dest, sizeof dest);
    assert(zarc_obs_decode(binding, bytes, written - 1, &dest) == ZARC_OBS_INVALID);
    assert(memcmp(&dest, dest_before, sizeof dest) == 0);
    assert(zarc_obs_decode(binding, bytes, ZARC_OBS_WIRE_MAX + 1u, &dest) == ZARC_OBS_LIMIT);
    assert(memcmp(&dest, dest_before, sizeof dest) == 0);
    assert(zarc_obs_decode(binding, bytes, written, &dest) == ZARC_OBS_OK);
    assert(dest.version == 1 && dest.epoch == 1 && dest.generation == 0 && dest.tick == 0);
    assert(dest.value == -1 && dest.quality == 2 && dest.producer_length == 5);
    assert(memcmp(dest.producer, "ECU_A", 5) == 0);
    return 0;
}
int main(int argc, char **argv) {
    if (argc != 3) return 2;
    zarc_obs_binding binding;
    if (strcmp(argv[1], "protobuf") == 0) binding = ZARC_OBS_PROTOBUF;
    else if (strcmp(argv[1], "cbor") == 0) binding = ZARC_OBS_CBOR;
    else if (strcmp(argv[1], "json") == 0) binding = ZARC_OBS_JSON;
    else return 2;
    if (strcmp(argv[2], "selftest") == 0) return selftest(binding);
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
