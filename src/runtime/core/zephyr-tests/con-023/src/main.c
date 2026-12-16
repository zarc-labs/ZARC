/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/ztest.h>
#define ZARC_CBOR_CHECK(condition) zassert_true(condition)
#include "test_cbor_schema.h"
#undef ZARC_CBOR_CHECK

ZTEST(con023,test_selected_cbor_schema_boundaries)
{
    test_cbor_schema();
}
ZTEST_SUITE(con023,NULL,NULL,NULL,NULL,NULL);
