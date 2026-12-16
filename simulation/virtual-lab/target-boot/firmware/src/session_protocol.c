/* SPDX-License-Identifier: Apache-2.0 */
#include "session_protocol.h"
#include <string.h>

static bool decimal(const char **cursor, uint32_t limit, uint32_t *value)
{
    const char *p = *cursor;
    uint32_t result = 0;
    if (*p < '0' || *p > '9') return false;
    do {
        const uint32_t digit = (uint32_t)(*p - '0');
        if (digit > limit || result > (limit - digit) / 10u) return false;
        result = result * 10u + digit;
        ++p;
    } while (*p >= '0' && *p <= '9');
    *cursor = p;
    *value = result;
    return true;
}

bool vhl_parse_sample(const char *line, struct vhl_sample *sample)
{
    const char prefix[] = "VHL SAMPLE ";
    uint32_t values[5];
    const uint32_t limits[5] = {UINT32_MAX, UINT16_MAX, 1, 1, 1};
    if (line == NULL || sample == NULL ||
        strncmp(line, prefix, sizeof prefix - 1u) != 0) return false;
    const char *p = line + sizeof prefix - 1u;
    for (size_t i = 0; i < 5u; ++i) {
        if (!decimal(&p, limits[i], &values[i])) return false;
        if (i < 4u && *p++ != ' ') return false;
    }
    if (*p != '\0' || values[0] == 0) return false;
    *sample = (struct vhl_sample){values[0], (uint16_t)values[1],
                                  values[2] != 0, values[3] != 0, values[4] != 0};
    return true;
}
