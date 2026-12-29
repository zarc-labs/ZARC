/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/core.h"
#include <string.h>

/* Bounded local demonstration binding. The caller serializes access. */
static struct zarc_runtime runtime;
static struct zarc_link link_state;

int demo_open(void)
{
    const struct zarc_service service = {
        .resources = 1u, .mandatory = true, .hardware_ready = true
    };
    memset(&runtime, 0, sizeof runtime);
    zarc_link_close(&link_state);
    if (zarc_compose(&runtime, &service, 1) != ZARC_OK ||
        zarc_start(&runtime) != ZARC_OK || !zarc_ready(&runtime)) return 1;
    zarc_link_open(&link_state, 1);
    return 0;
}

int demo_encode(unsigned char value, unsigned int id, unsigned char *wire)
{
    struct zarc_request request = {
        .major = 1, .method = 1, .value = value, .session = 1,
        .id = id, .valid_until_ms = 1000, .principal = 1
    };
    return (int)zarc_encode(&request, wire, ZARC_WIRE_SIZE);
}

int demo_admit(const unsigned char *wire)
{
    struct zarc_request request;
    bool repeat = false;
    enum zarc_result result = zarc_decode(wire, ZARC_WIRE_SIZE, &request);
    if (result != ZARC_OK) return (int)result;
    /* Fixed logical time and locally trusted fixture principal only. */
    return (int)zarc_admit(&link_state, &request, 1, true, 0, &repeat);
}

void demo_close(void)
{
    zarc_stop(&runtime);
    zarc_link_close(&link_state);
}
