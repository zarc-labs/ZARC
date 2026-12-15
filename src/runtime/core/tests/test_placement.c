/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/placement.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static struct zarc_placement placement(enum zarc_placement_kind kind,
    bool link_required)
{
    struct zarc_placement value;
    memset(&value, 0, sizeof(value));
    value.kind = kind;
    value.cpu_budget_us = 200u;
    value.latency_budget_us = 50u;
    value.authority_granted = true;
    value.link_required = link_required;
    return value;
}

static void test_declaration(void)
{
    struct zarc_placement_set set;
    struct zarc_placement value;
    memset(&set, 0, sizeof(set));
    memset(&value, 0, sizeof(value));

    CHECK(zarc_placement_add(&set, &value) == ZARC_INVALID);
    CHECK(zarc_placement_declare(&set, "", 1u) == ZARC_INVALID);
    CHECK(zarc_placement_declare(&set, "lamp", 0u) == ZARC_INVALID);
    CHECK(zarc_placement_declare(&set, "lamp", 77u) == ZARC_OK);
    CHECK(set.declared == true);
    CHECK(set.source_hash == 77u);

    value = placement((enum zarc_placement_kind)7, false);
    CHECK(zarc_placement_add(&set, &value) == ZARC_INVALID);
    value = placement(ZARC_PLACE_LOCAL, false);
    value.cpu_budget_us = 0u;
    CHECK(zarc_placement_add(&set, &value) == ZARC_INVALID);
    /* A placement without its own authority is refused. */
    value = placement(ZARC_PLACE_LOCAL, false);
    value.authority_granted = false;
    CHECK(zarc_placement_add(&set, &value) == ZARC_DENIED);
    CHECK(set.refusals == 1u);
    /* Only a distributed placement may depend on a link. */
    value = placement(ZARC_PLACE_LOCAL, true);
    CHECK(zarc_placement_add(&set, &value) == ZARC_INCOMPATIBLE);

    /* The same source is placed three ways. */
    value = placement(ZARC_PLACE_STANDALONE, false);
    CHECK(zarc_placement_add(&set, &value) == ZARC_OK);
    value = placement(ZARC_PLACE_LOCAL, false);
    CHECK(zarc_placement_add(&set, &value) == ZARC_OK);
    value = placement(ZARC_PLACE_LOCAL, false);
    CHECK(zarc_placement_add(&set, &value) == ZARC_CONFLICT);
    value = placement(ZARC_PLACE_DISTRIBUTED, true);
    CHECK(zarc_placement_add(&set, &value) == ZARC_OK);
    CHECK(zarc_placement_add(&set, &value) == ZARC_CONFLICT);

    CHECK(zarc_placement_admit(&set) == ZARC_OK);
    CHECK(set.admitted == true);
    CHECK(set.count == 3u);
}

static void test_admission(void)
{
    struct zarc_placement_set set;
    struct zarc_placement value;
    bool matches = false;
    memset(&set, 0, sizeof(set));
    CHECK(zarc_placement_declare(&set, "fan", 5u) == ZARC_OK);
    /* An empty set is not a placement. */
    CHECK(zarc_placement_admit(&set) == ZARC_INVALID);

    /* A distributed placement without its link contract is not admitted. */
    value = placement(ZARC_PLACE_DISTRIBUTED, false);
    CHECK(zarc_placement_add(&set, &value) == ZARC_OK);
    CHECK(zarc_placement_admit(&set) == ZARC_INCOMPATIBLE);
    CHECK(set.admitted == false);

    memset(&set, 0, sizeof(set));
    CHECK(zarc_placement_declare(&set, "fan", 5u) == ZARC_OK);
    value = placement(ZARC_PLACE_STANDALONE, false);
    CHECK(zarc_placement_add(&set, &value) == ZARC_OK);
    CHECK(zarc_placement_admit(&set) == ZARC_OK);
    CHECK(zarc_placement_compare(&set, ZARC_PLACE_STANDALONE, 100, 100, 0,
        &matches) == ZARC_OK);
    CHECK(matches == true);
}

static void test_comparison(void)
{
    struct zarc_placement_set set;
    struct zarc_placement value;
    bool matches = false;
    memset(&set, 0, sizeof(set));
    CHECK(zarc_placement_declare(&set, "fan", 5u) == ZARC_OK);
    value = placement(ZARC_PLACE_STANDALONE, false);
    CHECK(zarc_placement_add(&set, &value) == ZARC_OK);
    value = placement(ZARC_PLACE_LOCAL, false);
    CHECK(zarc_placement_add(&set, &value) == ZARC_OK);
    value = placement(ZARC_PLACE_DISTRIBUTED, true);
    CHECK(zarc_placement_add(&set, &value) == ZARC_OK);
    /* Comparison requires an admitted set. */
    CHECK(zarc_placement_compare(&set, ZARC_PLACE_LOCAL, 10, 10, 0, &matches) ==
        ZARC_INVALID);
    CHECK(zarc_placement_admit(&set) == ZARC_OK);

    CHECK(zarc_placement_compare(&set, ZARC_PLACE_STANDALONE, 42, 42, 0,
        &matches) == ZARC_OK);
    CHECK(matches == true);
    CHECK(zarc_placement_compare(&set, ZARC_PLACE_LOCAL, 42, 40, 2, &matches) ==
        ZARC_OK);
    CHECK(matches == true);
    /* A divergence outside the predeclared tolerance is reported. */
    CHECK(zarc_placement_compare(&set, ZARC_PLACE_DISTRIBUTED, 42, 40, 1,
        &matches) == ZARC_OK);
    CHECK(matches == false);
    CHECK(zarc_placement_compare(&set, ZARC_PLACE_DISTRIBUTED, 42, 30, 5,
        &matches) == ZARC_OK);
    CHECK(matches == false);
    CHECK(zarc_placement_compare(&set, (enum zarc_placement_kind)7, 1, 1, 0,
        &matches) == ZARC_INVALID);
}

static void test_link_loss(void)
{
    struct zarc_placement_set set;
    struct zarc_placement value;
    memset(&set, 0, sizeof(set));
    CHECK(zarc_placement_declare(&set, "fan", 5u) == ZARC_OK);
    value = placement(ZARC_PLACE_STANDALONE, false);
    CHECK(zarc_placement_add(&set, &value) == ZARC_OK);
    value = placement(ZARC_PLACE_LOCAL, false);
    CHECK(zarc_placement_add(&set, &value) == ZARC_OK);
    value = placement(ZARC_PLACE_DISTRIBUTED, true);
    CHECK(zarc_placement_add(&set, &value) == ZARC_OK);
    CHECK(zarc_placement_admit(&set) == ZARC_OK);

    /* A distributed placement starts without its link. */
    CHECK(zarc_placement_operational(&set, ZARC_PLACE_DISTRIBUTED) == false);
    CHECK(zarc_placement_operational(&set, ZARC_PLACE_STANDALONE) == true);
    CHECK(zarc_placement_operational(&set, ZARC_PLACE_LOCAL) == true);
    CHECK(zarc_placement_link(&set, ZARC_PLACE_DISTRIBUTED, true) == ZARC_OK);
    CHECK(zarc_placement_operational(&set, ZARC_PLACE_DISTRIBUTED) == true);

    /* Losing the link degrades only the distributed placement. */
    CHECK(zarc_placement_link(&set, ZARC_PLACE_DISTRIBUTED, false) == ZARC_OK);
    CHECK(zarc_placement_operational(&set, ZARC_PLACE_DISTRIBUTED) == false);
    CHECK(zarc_placement_operational(&set, ZARC_PLACE_LOCAL) == true);
    CHECK(zarc_placement_operational(&set, ZARC_PLACE_STANDALONE) == true);
    CHECK(zarc_placement_link(&set, ZARC_PLACE_LOCAL, true) == ZARC_INVALID);
    CHECK(zarc_placement_operational(&set, (enum zarc_placement_kind)7) == false);
}

int main(void)
{
    test_declaration();
    test_admission();
    test_comparison();
    test_link_loss();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-PLACEMENT PASS\n");
    return 0;
}
