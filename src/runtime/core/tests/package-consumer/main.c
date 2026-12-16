/* SPDX-License-Identifier: Apache-2.0 */
#include <stdio.h>
#include "zarc/core.h"

int main(void)
{
    struct zarc_invocation invocation = {0};
    if (zarc_invocation_close(&invocation) != ZARC_OK ||
        zarc_invocation_close(NULL) != ZARC_INVALID) {
        fprintf(stderr, "Installed invocation close contract failed\n");
        return 1;
    }
    puts("Installed portable package consumer PASS");
    return 0;
}
