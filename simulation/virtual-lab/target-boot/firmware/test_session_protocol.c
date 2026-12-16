/* SPDX-License-Identifier: Apache-2.0 */
#include "src/session_protocol.h"
#include "../../../../src/runtime/core/tests/test_check.h"

int main(void)
{
    struct vhl_sample sample = {0};
    ZARC_TEST_CHECK(vhl_parse_sample("VHL SAMPLE 4294967295 65535 1 0 1", &sample));
    ZARC_TEST_CHECK(sample.sequence == UINT32_MAX && sample.supply_mv == UINT16_MAX);
    ZARC_TEST_CHECK(sample.valid && !sample.request && sample.maintenance);
    const char *invalid[] = {
        "", "VHL SAMPLE 4294967296 1 0 0 0", "VHL SAMPLE 1 65536 0 0 0",
        "VHL SAMPLE 1 1 2 0 0", "VHL SAMPLE 0 1 0 0 0",
        "VHL SAMPLE 1 1 0 0 0 x", "VHL SAMPLE 1  1 0 0 0",
        "VHL SAMPLE -1 1 0 0 0", "VHL SAMPLE 1 1 0 0", "VHL SAMPLE 1 1 0 0 0\r"
    };
    for (size_t i = 0; i < sizeof invalid / sizeof invalid[0]; ++i) {
        ZARC_TEST_CHECK(!vhl_parse_sample(invalid[i], &sample));
        ZARC_TEST_CHECK(sample.sequence == UINT32_MAX);
    }
    return 0;
}
