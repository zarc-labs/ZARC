/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_TEST_CHECK_H
#define ZARC_TEST_CHECK_H

/* Test-only checks must evaluate their expression exactly once even when
 * NDEBUG is defined. Never use this aborting fixture helper in runtime code. */
#include <stdio.h>
#include <stdlib.h>

#define ZARC_TEST_CHECK(condition) do { \
    if (!(condition)) { \
        (void)fprintf(stderr, "%s:%d: test check failed: %s\n", \
                      __FILE__, __LINE__, #condition); \
        abort(); \
    } \
} while (0)

#endif
