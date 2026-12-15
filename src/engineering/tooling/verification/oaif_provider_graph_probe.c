/* SPDX-License-Identifier: Apache-2.0 */
/* Synthetic four-profile inventory; all previews operate on copies. */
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
    struct review_provider_request request = {
        {(uint16_t)a[0], (uint16_t)a[1], (enum zarc_interop_direction)a[2],
         a[3], a[4], a[5], a[6], a[7]}, a[8], (enum zarc_interop_direction)a[9]};
    enum review_status status = REVIEW_INVALID;
    for (unsigned state = 0u; state < 3u; ++state) {
        struct zarc_interop_binding local, before;
        memset(&local, 0, sizeof(local));
        for (uint16_t version = 1u; version <= 4u; ++version) {
            uint32_t mask = version == 3u ? UINT32_C(2147483648) : 1u;
            if (zarc_interop_publish(&local, ZARC_PEER_FILE, version,
                ZARC_INTEROP_SEND, 3u, mask, mask, 16u, version) != ZARC_OK) return 3;
        }
        /* Unlinked, linked to a different profile, and explicitly lost. */
        if (state) {
            uint32_t missing = 0u;
            uint16_t active = a[1] == 4u ? 1u : 4u;
            if (zarc_interop_admit(&local, ZARC_PEER_FILE, active, 1u, &missing) != ZARC_OK || missing) return 3;
            if (state == 2u && zarc_interop_lost(&local) != ZARC_OK) return 3;
        }
        memcpy(&before, &local, sizeof(local));
        const struct review_result result = review_provider_preview(&local, &request);
        if (memcmp(&before, &local, sizeof(local))) return 4;
        if (state && result.status != status) return 5;
        status = result.status;
        if (status == REVIEW_PREVIEW_ONLY) {
            if (!result.native_called || result.native_status != ZARC_OK || result.value != 16u) return 6;
        } else if (result.native_called || result.value != 0u) return 7;
    }
    if (status == REVIEW_PREVIEW_ONLY) puts("PREVIEW_ONLY states=3");
    else if (status == REVIEW_IDENTITY) puts("REFUSED identity states=3");
    else if (status == REVIEW_ROLE) puts("REFUSED role states=3");
    else if (status == REVIEW_DIRECTION) puts("REFUSED direction states=3");
    else return 8;
    return 0;
}
