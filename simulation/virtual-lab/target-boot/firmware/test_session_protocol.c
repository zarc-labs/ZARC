/* SPDX-License-Identifier: MIT */
#include "src/session_protocol.h"
#include <assert.h>

int main(void)
{
    struct vhl_sample sample = {0};
    assert(vhl_parse_sample("VHL SAMPLE 4294967295 65535 1 0 1", &sample));
    assert(sample.sequence == UINT32_MAX && sample.supply_mv == UINT16_MAX);
    assert(sample.valid && !sample.request && sample.maintenance);
    const char *invalid[] = {
        "", "VHL SAMPLE 4294967296 1 0 0 0", "VHL SAMPLE 1 65536 0 0 0",
        "VHL SAMPLE 1 1 2 0 0", "VHL SAMPLE 0 1 0 0 0",
        "VHL SAMPLE 1 1 0 0 0 x", "VHL SAMPLE 1  1 0 0 0",
        "VHL SAMPLE -1 1 0 0 0", "VHL SAMPLE 1 1 0 0", "VHL SAMPLE 1 1 0 0 0\r"
    };
    for (size_t i = 0; i < sizeof invalid / sizeof invalid[0]; ++i) {
        assert(!vhl_parse_sample(invalid[i], &sample));
        assert(sample.sequence == UINT32_MAX);
    }
    return 0;
}
