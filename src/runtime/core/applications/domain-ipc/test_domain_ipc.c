/* SPDX-License-Identifier: Apache-2.0 */
#include "domain_ipc.h"
#include <assert.h>
#ifdef ZARC_IPC_PTHREAD_TEST
#include <pthread.h>
#endif

#define ITERATIONS 100000u
#ifdef ZARC_IPC_PTHREAD_TEST
static struct zarc_ipc_channel concurrent_channel;
static void *produce(void *unused)
{
    (void)unused;
    for (uint32_t i=0; i<ITERATIONS; ++i) {
        enum zarc_ipc_result result;
        do { result=zarc_ipc_send(&concurrent_channel, 2, &i, sizeof i); }
        while (result == ZARC_IPC_FULL);
        assert(result == ZARC_IPC_OK);
    }
    return NULL;
}
static void *consume(void *unused)
{
    (void)unused;
    for (uint32_t i=0; i<ITERATIONS; ++i) {
        struct zarc_ipc_frame frame;
        enum zarc_ipc_result result;
        do { result=zarc_ipc_receive(&concurrent_channel, &frame); }
        while (result == ZARC_IPC_EMPTY);
        assert(result == ZARC_IPC_OK && frame.topic == 2 && frame.size == sizeof i);
        uint32_t value;
        memcpy(&value, frame.data, sizeof value);
        assert(value == i);
    }
    return NULL;
}
#endif

int main(void)
{
    static struct zarc_ipc_channel channel;
    struct zarc_ipc_frame frame;
    uint32_t value = 42;
    assert(zarc_ipc_init(&channel, 7) == ZARC_IPC_OK);
    assert(zarc_ipc_attach(&channel, 7) == ZARC_IPC_OK);
    assert(zarc_ipc_attach(&channel, 8) == ZARC_IPC_INCOMPATIBLE);
    assert(zarc_ipc_receive(&channel, &frame) == ZARC_IPC_EMPTY);
    assert(zarc_ipc_send(&channel, 0, &value, sizeof value) == ZARC_IPC_INVALID);
    assert(zarc_ipc_send(&channel, 1, &value, ZARC_IPC_PAYLOAD+1u) == ZARC_IPC_INVALID);
    /* Exercise unsigned counter rollover without live endpoints. */
    atomic_store(&channel.write_index, UINT32_MAX-3u);
    atomic_store(&channel.read_index, UINT32_MAX-3u);
    for (unsigned i=0; i<ZARC_IPC_CAPACITY; ++i) {
        value=i;
        assert(zarc_ipc_send(&channel, 1, &value, sizeof value) == ZARC_IPC_OK);
    }
    assert(zarc_ipc_send(&channel, 1, &value, sizeof value) == ZARC_IPC_FULL);
    for (unsigned i=0; i<ZARC_IPC_CAPACITY; ++i) {
        uint32_t received;
        assert(zarc_ipc_receive(&channel, &frame) == ZARC_IPC_OK);
        assert(frame.topic == 1 && frame.size == sizeof received);
        memcpy(&received, frame.data, sizeof received);
        assert(received == i);
    }
    assert(zarc_ipc_receive(&channel, &frame) == ZARC_IPC_EMPTY);
    #ifdef ZARC_IPC_PTHREAD_TEST
    pthread_t producer, consumer;
    assert(zarc_ipc_init(&concurrent_channel, 1) == ZARC_IPC_OK);
    assert(pthread_create(&producer, NULL, produce, NULL) == 0);
    assert(pthread_create(&consumer, NULL, consume, NULL) == 0);
    assert(pthread_join(producer, NULL) == 0);
    assert(pthread_join(consumer, NULL) == 0);
    #endif
    return 0;
}
