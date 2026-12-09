/* SPDX-License-Identifier: MIT */
#include <stdio.h>

#include "zarc/core.h"

/* The evidence is that the exported target and installed header resolve; the
 * close result of a never-opened invocation is not a product claim. */
int main(void)
{
    struct zarc_invocation invocation = {0};
    enum zarc_result result = zarc_invocation_close(&invocation);
    printf("zarc_invocation_close=%d\n", (int)result);
    return 0;
}
