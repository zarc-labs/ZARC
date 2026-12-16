/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/redundant_observation.h"
#include "zarc/replica_observation.h"
#include "zarc/native_e2e.h"
#include "test_check.h"

static void redundant(void)
{
    struct zarc_redundant_receiver r={0};
    struct zarc_path_observation o={1,1,100,42},out={0};
    bool deliver=false;
    ZARC_TEST_CHECK(zarc_redundant_open(&r,1,10,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_redundant_path(&r,0,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_redundant_path(&r,1,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_redundant_receive(&r,0,&o,100,true,&deliver)==ZARC_OK && deliver);
    ZARC_TEST_CHECK(zarc_redundant_receive(&r,1,&o,101,true,&deliver)==ZARC_OK && !deliver);
    ZARC_TEST_CHECK(zarc_redundant_path(&r,0,false)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_redundant_read(&r,105,&out)==ZARC_OK && out.value==42);
    ZARC_TEST_CHECK(zarc_redundant_path(&r,1,false)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_redundant_read(&r,105,&out)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(zarc_redundant_path(&r,0,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_redundant_read(&r,105,&out)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(zarc_redundant_receive(&r,0,&o,105,true,&deliver)==ZARC_OK && !deliver);
    ZARC_TEST_CHECK(zarc_redundant_read(&r,111,&out)==ZARC_EXPIRED);
    o.sequence=2; o.timestamp_ms=112;
    ZARC_TEST_CHECK(zarc_redundant_receive(&r,0,&o,112,true,&deliver)==ZARC_OK && deliver);
    ZARC_TEST_CHECK(zarc_redundant_path(&r,1,true)==ZARC_OK);
    o.value=43;
    ZARC_TEST_CHECK(zarc_redundant_receive(&r,1,&o,112,true,&deliver)==ZARC_CONFLICT && !deliver);
    ZARC_TEST_CHECK(zarc_redundant_read(&r,112,&out)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_redundant_open(&r,1,10,true)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_redundant_open(&r,2,10,false)==ZARC_DENIED);
    ZARC_TEST_CHECK(zarc_redundant_open(&r,2,10,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_redundant_path(&r,1,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_redundant_receive(&r,1,&o,112,true,&deliver)==ZARC_DENIED);
    o.epoch=2; o.sequence=1;
    ZARC_TEST_CHECK(zarc_redundant_receive(&r,1,&o,112,true,&deliver)==ZARC_OK && deliver);
    ZARC_TEST_CHECK(zarc_redundant_read(&r,111,&out)==ZARC_CONFLICT);
}

static void replicas(void)
{
    struct zarc_replica_pair p={0};
    uint32_t out=0;
    ZARC_TEST_CHECK(zarc_replica_open(&p,1,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_replica_begin(&p,1,10,20)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_replica_submit(&p,0,1,1,42,11)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_replica_finish(&p,12,&out)==ZARC_UNAVAILABLE && !out);
    ZARC_TEST_CHECK(zarc_replica_submit(&p,0,1,1,42,13)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_replica_submit(&p,1,1,1,42,14)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_replica_finish(&p,15,&out)==ZARC_OK && out==42);
    ZARC_TEST_CHECK(zarc_replica_finish(&p,16,&out)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(zarc_replica_begin(&p,2,20,30)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_replica_submit(&p,0,1,2,43,21)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_replica_submit(&p,1,1,2,44,22)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_replica_finish(&p,23,&out)==ZARC_CONFLICT && out==42);
    ZARC_TEST_CHECK(zarc_replica_open(&p,2,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_replica_begin(&p,1,30,40)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_replica_submit(&p,0,1,1,42,31)==ZARC_DENIED);
    ZARC_TEST_CHECK(zarc_replica_submit(&p,0,2,1,42,31)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_replica_finish(&p,40,&out)==ZARC_EXPIRED && out==42);
    ZARC_TEST_CHECK(zarc_replica_open(&p,3,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_replica_begin(&p,1,50,60)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_replica_begin(&p,2,60,70)==ZARC_EXPIRED);
    ZARC_TEST_CHECK(p.fault && !p.pending);
    ZARC_TEST_CHECK(zarc_replica_open(&p,4,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_replica_begin(&p,1,80,90)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_replica_begin(&p,2,79,90)==ZARC_CONFLICT);
}
static void e2e_accounting(void)
{
    struct zarc_e2e_tracked_receiver r={0};
    uint8_t input=42, wire[ZARC_E2E_MAX_FRAME], output=0;
    size_t size=0, written=0;
    enum zarc_e2e_frame_result detail;
    ZARC_TEST_CHECK(zarc_e2e_open_tracked(&r,7,1,false)==ZARC_DENIED);
    ZARC_TEST_CHECK(zarc_e2e_open_tracked(&r,7,1,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_e2e_encode(7,1,1,&input,1,wire,sizeof wire,&size)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_e2e_receive_tracked(&r,wire,size,&output,1,&written,&detail)==ZARC_OK &&
        detail==ZARC_E2E_ACCEPTED && output==42 && written==1);
    ZARC_TEST_CHECK(zarc_e2e_receive_tracked(&r,wire,size,&output,1,&written,&detail)==ZARC_CONFLICT &&
        detail==ZARC_E2E_STALE);
    ZARC_TEST_CHECK(zarc_e2e_encode(7,1,3,&input,1,wire,sizeof wire,&size)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_e2e_receive_tracked(&r,wire,size,&output,1,&written,&detail)==ZARC_CONFLICT &&
        detail==ZARC_E2E_GAP && r.receiver.sequence==1);
    ZARC_TEST_CHECK(zarc_e2e_open_tracked(&r,7,1,true)==ZARC_INVALID);
    ZARC_TEST_CHECK(zarc_e2e_open_tracked(&r,8,2,true)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_e2e_open_tracked(&r,7,2,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_e2e_receive_tracked(&r,wire,size,&output,1,&written,&detail)==ZARC_UNAVAILABLE &&
        detail==ZARC_E2E_WRONG_CONTEXT);
    ZARC_TEST_CHECK(r.metrics.received==4 && r.metrics.accepted==1 && r.metrics.rejected==3 &&
        r.metrics.stale==1 && r.metrics.gap_frames==1 && r.metrics.wrong_context==1);
}
int main(void)
{
    e2e_accounting();
    redundant();
    replicas();
    return 0;
}
