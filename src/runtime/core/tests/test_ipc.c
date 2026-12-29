/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/ipc.h"
#include <assert.h>
#include <pthread.h>
#include <sched.h>
#include <stdio.h>
#define MESSAGES 100000u
static struct zarc_ipc channel;
static struct zarc_request request(unsigned id)
{
    return (struct zarc_request){.major=1,.method=1,.value=id%101u,
        .session=1,.id=id,.valid_until_ms=1000,.principal=1};
}
static void *produce(void *unused)
{
    (void)unused;
    for (unsigned i=1;i<=MESSAGES;i++) {
        struct zarc_request r=request(i);
        enum zarc_result result;
        while ((result=zarc_ipc_send(&channel,&r))==ZARC_FULL) sched_yield();
        assert(result==ZARC_OK);
    }
    return NULL;
}
static void *consume(void *unused)
{
    (void)unused;
    struct zarc_link link;
    zarc_link_open(&link,1);
    for (unsigned i=1;i<=MESSAGES;i++) {
        struct zarc_request r;
        enum zarc_result result;
        while ((result=zarc_ipc_receive(&channel,&r))==ZARC_UNAVAILABLE) sched_yield();
        assert(result==ZARC_OK && r.id==i && r.value==i%101u);
        bool repeat=false;
        assert(zarc_admit(&link,&r,1,true,0,&repeat)==ZARC_OK && !repeat);
    }
    return NULL;
}
int main(void)
{
    struct zarc_request r=request(1), out;
    assert(zarc_ipc_init(&channel));
    assert(zarc_ipc_receive(&channel,&out)==ZARC_UNAVAILABLE);
    for (unsigned i=0;i<ZARC_IPC_CAPACITY;i++) assert(zarc_ipc_send(&channel,&r)==ZARC_OK);
    assert(zarc_ipc_send(&channel,&r)==ZARC_FULL);
    for (unsigned i=0;i<ZARC_IPC_CAPACITY;i++) assert(zarc_ipc_receive(&channel,&out)==ZARC_OK);
    pthread_t a,b;
    assert(pthread_create(&a,NULL,produce,NULL)==0);
    assert(pthread_create(&b,NULL,consume,NULL)==0);
    assert(pthread_join(a,NULL)==0 && pthread_join(b,NULL)==0);
    puts("IPC SPSC: 100000 ordered messages admitted");
    return 0;
}
