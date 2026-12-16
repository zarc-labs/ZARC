/* SPDX-License-Identifier: Apache-2.0 */
/* Isolated native boot probe. No vehicle actuation or safety qualification. */
#include <stdint.h>
#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include "zarc/core.h"
#include "role_service.h"

int vhl_console_session(void);

static int refuse(void)
{
    printk("ZARC-VHL BOOT FAIL role=%s\n", VHL_ROLE_NAME);
    return 1;
}

int main(void)
{
    const struct zarc_request input = {1, 1, 50, 0, VHL_ROLE_ID, 1, 100, 1};
    const uint8_t expected[ZARC_WIRE_SIZE] = {
        1, 1, 50, 0, VHL_ROLE_ID, 0, 0, 0, 1, 0, 0, 0,
        100, 0, 0, 0, 1, 0, 0, 0
    };
    uint8_t wire[ZARC_WIRE_SIZE];
    struct zarc_request decoded = {0};
    struct zarc_link link;
    bool repeat = false;
    if (zarc_encode(&input, wire, sizeof wire) != ZARC_OK ||
        memcmp(wire, expected, sizeof wire) != 0 ||
        zarc_decode(wire, sizeof wire, &decoded) != ZARC_OK ||
        decoded.session != VHL_ROLE_ID || decoded.id != 1)
        return refuse();
    zarc_link_open(&link, VHL_ROLE_ID);
    if (zarc_admit(&link, &decoded, 1, true, 0, &repeat) != ZARC_OK || repeat ||
        zarc_admit(&link, &decoded, 1, true, 1, &repeat) != ZARC_OK || !repeat)
        return refuse();
    const struct zarc_service service = {
        .mandatory = true, .hardware_ready = true, .state = ZARC_STOPPED
    };
    struct zarc_runtime runtime = {0};
    if (zarc_compose(&runtime, &service, 1) != ZARC_OK ||
        zarc_start(&runtime) != ZARC_OK || !zarc_ready(&runtime))
        return refuse();
    int64_t before = k_uptime_get();
    k_sleep(K_MSEC(30));
    if (k_uptime_get() - before < 20)
        return refuse();
    struct vhl_service role;
    struct vhl_status status;
    struct vhl_sample sample = {1, 12000, true, false, false};
    if (!vhl_init(&role, VHL_ROLE_ID) ||
        !vhl_step(&role, &sample, &status) || status.mode != VHL_READY)
        return refuse();
    sample.sequence++;
    sample.request = true;
    if (!vhl_step(&role, &sample, &status) ||
        status.eligible != (VHL_ROLE_ID != VHL_SAFETY_OBSERVER))
        return refuse();
    sample.sequence++;
    sample.valid = false;
    if (!vhl_step(&role, &sample, &status) || status.eligible)
        return refuse();
    sample.sequence++;
    sample.valid = true;
    if (!vhl_step(&role, &sample, &status) || status.eligible)
        return refuse();
    zarc_stop(&runtime);
    if (zarc_ready(&runtime))
        return refuse();
    printk("ZARC-VHL BOOT PASS role=%s codec=1 runtime=1 timer=1\n", VHL_ROLE_NAME);
    return vhl_console_session();
}
