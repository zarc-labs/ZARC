/* SPDX-License-Identifier: Apache-2.0 */
/* Synthetic offline handoff to the existing native review preview. */
#include "oaif_compatibility_preview.h"
#include <stdio.h>
#include <string.h>

static bool decimal_u32(const char *text, uint32_t *value)
{
    size_t n = strlen(text);
    uint64_t parsed = 0u;
    if (!n || n > 10u || (n > 1u && text[0] == '0')) return false;
    for (size_t i = 0; i < n; ++i) {
        if (text[i] < '0' || text[i] > '9') return false;
        parsed = parsed * 10u + (uint64_t)(text[i] - '0');
    }
    if (parsed > UINT32_MAX) return false;
    *value = (uint32_t)parsed;
    return true;
}

int main(int argc, char **argv)
{
    uint32_t a[10];
    if (argc != 11) return 2;
    for (unsigned i = 0u; i < 10u; ++i)
        if (!decimal_u32(argv[i + 1u], &a[i])) return 2;
    if (a[0] > 5u || a[1] > UINT16_MAX || a[2] > 3u || a[9] > 3u) return 2;

    /* Only the known synthetic local profile is published, on a stack copy.
     * No transport, live provider, or caller-selected service is available. */
    struct zarc_interop_binding local, before;
    memset(&local, 0, sizeof(local));
    if (zarc_interop_publish(&local, ZARC_PEER_FILE, 1u,
        ZARC_INTEROP_SEND, 3u, UINT32_C(2147483649),
        UINT32_C(2147483649), 16u, 7u) != ZARC_OK) return 3;
    memcpy(&before, &local, sizeof(local));
    struct review_provider_request request = {
        {(uint16_t)a[0], (uint16_t)a[1], (enum zarc_interop_direction)a[2],
         a[3], a[4], a[5], a[6], a[7]}, a[8], (enum zarc_interop_direction)a[9]};
    const struct review_result result = review_provider_preview(&local, &request);
    if (memcmp(&before, &local, sizeof(local)) || local.linked) return 4;
    if (result.status == REVIEW_PREVIEW_ONLY) {
        if (!result.native_called || result.native_status != ZARC_OK ||
            result.value != 16u) return 5;
        puts("PREVIEW_ONLY limit=16 original_unchanged=true");
    } else {
        if (result.native_called || result.value != 0u) return 6;
        if (result.status == REVIEW_IDENTITY) puts("REFUSED identity");
        else if (result.status == REVIEW_ROLE) puts("REFUSED role");
        else if (result.status == REVIEW_DIRECTION) puts("REFUSED direction");
        else return 7;
    }
    return 0;
}
