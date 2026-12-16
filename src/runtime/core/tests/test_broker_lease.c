/* SPDX-License-Identifier: Apache-2.0 */
#include <stdio.h>
#include "zarc/broker_lease.h"

#define CHECK(x) do { if (!(x)) { printf("ZARC-BROKER-LEASE FAIL line %d\n",__LINE__); return 1; } } while (0)

int main(void)
{
    struct zarc_broker_config config = {0};
    config.lease_ms = 100;
    config.max_lease_ms = 250;
    struct zarc_broker broker = {0};
    CHECK(zarc_broker_init(&broker, &config) == ZARC_OK);
    CHECK(zarc_broker_init(&broker, &config) == ZARC_CONFLICT);

    struct zarc_broker spare = {0};
    struct zarc_broker_config bad = {0};
    CHECK(zarc_broker_init(&spare, &bad) == ZARC_INVALID);
    bad.lease_ms = 100;
    bad.max_lease_ms = 50;
    CHECK(zarc_broker_init(&spare, &bad) == ZARC_INVALID);

    uint32_t token = 0;
    uint32_t other = 0;
    CHECK(zarc_broker_acquire(&broker, 0, 1000, &token) == ZARC_INVALID);
    CHECK(zarc_broker_acquire(&broker, 1, 1000, &token) == ZARC_OK);
    CHECK(token == 1);
    CHECK(zarc_broker_acquire(&broker, 2, 1000, &other) == ZARC_CONFLICT);
    CHECK(broker.denials == 1);
    CHECK(zarc_broker_owned(&broker, 1, 1, 1050));
    CHECK(!zarc_broker_owned(&broker, 1, 2, 1050));
    CHECK(!zarc_broker_owned(&broker, 2, 1, 1050));
    CHECK(zarc_broker_renew(&broker, 2, 1, 1050) == ZARC_DENIED);
    CHECK(zarc_broker_renew(&broker, 1, 1, 1050) == ZARC_OK);
    CHECK(broker.expiry_ms == 1150);
    CHECK(zarc_broker_owned(&broker, 1, 1, 1149));
    CHECK(!zarc_broker_owned(&broker, 1, 1, 1150));
    CHECK(zarc_broker_poll(&broker, 1150) == ZARC_OK);
    CHECK(broker.expiries == 1);

    CHECK(zarc_broker_acquire(&broker, 2, 1160, &token) == ZARC_OK);
    CHECK(token == 2);
    CHECK(!zarc_broker_owned(&broker, 1, 1, 1160));
    CHECK(zarc_broker_release(&broker, 1, 2) == ZARC_DENIED);
    CHECK(zarc_broker_release(&broker, 2, 2) == ZARC_OK);
    CHECK(!broker.held);

    CHECK(zarc_broker_acquire(&broker, 1, 1200, &token) == ZARC_OK);
    CHECK(token == 3);
    CHECK(zarc_broker_renew(&broker, 1, 3, 1250) == ZARC_OK);
    CHECK(broker.expiry_ms == 1350);
    CHECK(zarc_broker_renew(&broker, 1, 3, 1300) == ZARC_OK);
    CHECK(broker.expiry_ms == 1400);
    CHECK(zarc_broker_renew(&broker, 1, 3, 1390) == ZARC_OK);
    CHECK(broker.expiry_ms == 1450);
    CHECK(zarc_broker_renew(&broker, 1, 3, 1440) == ZARC_OK);
    CHECK(broker.expiry_ms == 1450);
    CHECK(zarc_broker_renew(&broker, 1, 3, 1451) == ZARC_EXPIRED);
    CHECK(!broker.held);
    broker.token = UINT32_MAX;
    CHECK(zarc_broker_acquire(&broker, 1, 1500, &token) == ZARC_FULL);
    CHECK(!broker.held);
    printf("ZARC-BROKER-LEASE PASS\n");
    return 0;
}
