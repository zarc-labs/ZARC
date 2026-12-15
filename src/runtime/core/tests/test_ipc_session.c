/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/ipc_session.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static void declare(struct zarc_ipc_link *link)
{
    memset(link, 0, sizeof(*link));
    CHECK(zarc_ipc_publish(link, 1u, ZARC_IPC_PCIE, 7u, 2u, 4u, true) == ZARC_OK);
    CHECK(zarc_ipc_publish(link, 2u, ZARC_IPC_MAILBOX, 8u, 1u, 2u, false) == ZARC_OK);
    CHECK(zarc_ipc_publish(link, 3u, ZARC_IPC_VENDOR, 9u, 3u, 8u, true) == ZARC_OK);
}

static void test_publication(void)
{
    struct zarc_ipc_link link;
    memset(&link, 0, sizeof(link));
    CHECK(zarc_ipc_publish(NULL, 1u, ZARC_IPC_PCIE, 1u, 1u, 1u, true) == ZARC_INVALID);
    CHECK(zarc_ipc_publish(&link, 0u, ZARC_IPC_PCIE, 1u, 1u, 1u, true) == ZARC_INVALID);
    CHECK(zarc_ipc_publish(&link, 1u, (enum zarc_ipc_transport)9, 1u, 1u, 1u, true) ==
        ZARC_INVALID);
    CHECK(zarc_ipc_publish(&link, 1u, ZARC_IPC_PCIE, 0u, 1u, 1u, true) == ZARC_INVALID);
    CHECK(zarc_ipc_publish(&link, 1u, ZARC_IPC_PCIE, 1u, 0u, 1u, true) == ZARC_INVALID);
    /* A channel with no depth carries nothing. */
    CHECK(zarc_ipc_publish(&link, 1u, ZARC_IPC_PCIE, 1u, 1u, 0u, true) == ZARC_INVALID);
    /* A depth beyond the bounded intent storage cannot be honoured. */
    CHECK(zarc_ipc_publish(&link, 1u, ZARC_IPC_PCIE, 1u, 1u,
        (uint16_t)(ZARC_IPC_INTENTS + 1u), true) == ZARC_INVALID);

    declare(&link);
    CHECK(link.count == 3u);
    CHECK(link.refusals == 0u);
    /* The same identifier is one channel, not two. */
    CHECK(zarc_ipc_publish(&link, 1u, ZARC_IPC_VENDOR, 4u, 4u, 1u, true) ==
        ZARC_CONFLICT);
    CHECK(link.refusals == 1u);
    CHECK(zarc_ipc_publish(&link, 4u, ZARC_IPC_PCIE, 10u, 5u, 1u, true) == ZARC_OK);
    CHECK(zarc_ipc_publish(&link, 5u, ZARC_IPC_PCIE, 11u, 6u, 1u, true) == ZARC_FULL);
    CHECK(link.count == ZARC_IPC_CHANNELS);
}

static void test_open(void)
{
    struct zarc_ipc_link link;
    struct zarc_ipc_session session;
    memset(&session, 0, sizeof(session));
    declare(&link);

    CHECK(zarc_ipc_open(NULL, &link, 1u, 1u) == ZARC_INVALID);
    CHECK(zarc_ipc_open(&session, NULL, 1u, 1u) == ZARC_INVALID);
    CHECK(zarc_ipc_open(&session, &link, 0u, 1u) == ZARC_INVALID);
    CHECK(zarc_ipc_open(&session, &link, 1u, 0u) == ZARC_INVALID);
    /* An unpublished channel is unknown rather than assumed. */
    CHECK(zarc_ipc_open(&session, &link, 9u, 1u) == ZARC_UNKNOWN);
    /* An unapproved contract is never admitted. */
    CHECK(zarc_ipc_open(&session, &link, 2u, 1u) == ZARC_DENIED);

    CHECK(zarc_ipc_open(&session, &link, 1u, 5u) == ZARC_OK);
    CHECK(session.state == ZARC_IPC_OPEN);
    CHECK(session.owner == ZARC_IPC_BUFFER_HOST);
    CHECK(session.channel == 1u);
    CHECK(session.peer == 7u);
    CHECK(session.epoch == 5u);
    CHECK(session.limit == 4u);
    /* A live session is not reopened, it is restarted. */
    CHECK(zarc_ipc_open(&session, &link, 3u, 5u) == ZARC_CONFLICT);
}

static void test_bounded(void)
{
    struct zarc_ipc_link link;
    struct zarc_ipc_session session;
    uint32_t intent;
    memset(&session, 0, sizeof(session));
    declare(&link);
    CHECK(zarc_ipc_open(&session, &link, 3u, 1u) == ZARC_OK);
    CHECK(session.limit == 8u);

    CHECK(zarc_ipc_submit(NULL, 1u, 1u) == ZARC_INVALID);
    CHECK(zarc_ipc_submit(&session, 0u, 1u) == ZARC_INVALID);
    CHECK(zarc_ipc_submit(&session, 1u, 0u) == ZARC_INVALID);
    CHECK(zarc_ipc_submit(&session, 100u, 1u) == ZARC_OK);
    CHECK(session.depth == 1u);
    CHECK(session.submitted == 1u);
    /* The same intent cannot be in flight twice. */
    CHECK(zarc_ipc_submit(&session, 100u, 1u) == ZARC_CONFLICT);
    CHECK(session.violations == 1u);

    for (intent = 101u; intent <= 107u; intent++)
        CHECK(zarc_ipc_submit(&session, intent, 1u) == ZARC_OK);
    CHECK(session.depth == 8u);
    /* The declared depth is the bound. */
    CHECK(zarc_ipc_submit(&session, 108u, 1u) == ZARC_FULL);
    CHECK(session.depth == 8u);

    CHECK(zarc_ipc_complete(NULL, 100u) == ZARC_INVALID);
    CHECK(zarc_ipc_complete(&session, 0u) == ZARC_INVALID);
    CHECK(zarc_ipc_complete(&session, 500u) == ZARC_UNKNOWN);
    CHECK(zarc_ipc_complete(&session, 100u) == ZARC_OK);
    CHECK(session.depth == 7u);
    CHECK(session.acknowledged == 1u);
    /* Completing releases room under the same bound. */
    CHECK(zarc_ipc_submit(&session, 108u, 1u) == ZARC_OK);
    CHECK(session.depth == 8u);
}

static void test_restart(void)
{
    struct zarc_ipc_link link;
    struct zarc_ipc_session session;
    memset(&session, 0, sizeof(session));
    declare(&link);
    CHECK(zarc_ipc_open(&session, &link, 1u, 5u) == ZARC_OK);
    CHECK(zarc_ipc_submit(&session, 200u, 5u) == ZARC_OK);
    CHECK(zarc_ipc_submit(&session, 201u, 5u) == ZARC_OK);
    CHECK(session.depth == 2u);

    CHECK(zarc_ipc_restart(NULL, 6u) == ZARC_INVALID);
    CHECK(zarc_ipc_restart(&session, 0u) == ZARC_INVALID);
    /* The same generation is not a restart. */
    CHECK(zarc_ipc_restart(&session, 5u) == ZARC_CONFLICT);
    CHECK(session.violations == 1u);

    CHECK(zarc_ipc_restart(&session, 6u) == ZARC_OK);
    CHECK(session.state == ZARC_IPC_RESTARTED);
    CHECK(session.epoch == 6u);
    CHECK(session.restarts == 1u);
    CHECK(session.depth == 0u);
    CHECK(session.owner == ZARC_IPC_BUFFER_NONE);

    /* Old intent is rejected after the peer reset. */
    CHECK(zarc_ipc_submit(&session, 200u, 5u) == ZARC_EXPIRED);
    CHECK(session.rejected == 1u);
    /* The intent dropped by the restart is gone, not silently completed. */
    CHECK(zarc_ipc_complete(&session, 201u) == ZARC_UNKNOWN);
    /* No traffic until the session is reopened at the new generation. */
    CHECK(zarc_ipc_submit(&session, 200u, 6u) == ZARC_UNAVAILABLE);
    CHECK(zarc_ipc_reopen(&session) == ZARC_OK);
    CHECK(session.state == ZARC_IPC_OPEN);
    CHECK(session.owner == ZARC_IPC_BUFFER_HOST);
    CHECK(zarc_ipc_submit(&session, 200u, 6u) == ZARC_OK);
    CHECK(session.depth == 1u);
    /* A generation cannot be walked backwards. */
    CHECK(zarc_ipc_restart(&session, 5u) == ZARC_CONFLICT);
    CHECK(zarc_ipc_reopen(&session) == ZARC_CONFLICT);

    zarc_ipc_close(&session);
    CHECK(session.state == ZARC_IPC_CLOSED);
    CHECK(session.owner == ZARC_IPC_BUFFER_NONE);
    CHECK(zarc_ipc_restart(&session, 7u) == ZARC_UNAVAILABLE);
    CHECK(zarc_ipc_submit(&session, 300u, 6u) == ZARC_UNAVAILABLE);
    zarc_ipc_close(NULL);
}

static void test_ownership(void)
{
    struct zarc_ipc_link link;
    struct zarc_ipc_session session;
    memset(&session, 0, sizeof(session));
    declare(&link);
    CHECK(zarc_ipc_open(&session, &link, 1u, 5u) == ZARC_OK);

    CHECK(zarc_ipc_handover(NULL, ZARC_IPC_BUFFER_PEER) == ZARC_INVALID);
    CHECK(zarc_ipc_handover(&session, ZARC_IPC_BUFFER_NONE) == ZARC_INVALID);
    CHECK(zarc_ipc_handover(&session, (enum zarc_ipc_owner)9) == ZARC_INVALID);
    /* Handing the buffer to its current owner is not a transfer. */
    CHECK(zarc_ipc_handover(&session, ZARC_IPC_BUFFER_HOST) == ZARC_CONFLICT);
    CHECK(session.violations == 1u);

    CHECK(zarc_ipc_handover(&session, ZARC_IPC_BUFFER_PEER) == ZARC_OK);
    CHECK(session.owner == ZARC_IPC_BUFFER_PEER);
    /* While the peer owns the buffer the host cannot submit. */
    CHECK(zarc_ipc_submit(&session, 300u, 5u) == ZARC_DENIED);
    CHECK(session.violations == 2u);
    CHECK(zarc_ipc_handover(&session, ZARC_IPC_BUFFER_HOST) == ZARC_OK);

    CHECK(zarc_ipc_submit(&session, 300u, 5u) == ZARC_OK);
    /* Ownership does not move under an outstanding intent. */
    CHECK(zarc_ipc_handover(&session, ZARC_IPC_BUFFER_PEER) == ZARC_DENIED);
    CHECK(session.violations == 3u);
    CHECK(zarc_ipc_complete(&session, 300u) == ZARC_OK);
    CHECK(zarc_ipc_handover(&session, ZARC_IPC_BUFFER_PEER) == ZARC_OK);

    zarc_ipc_close(&session);
    CHECK(zarc_ipc_handover(&session, ZARC_IPC_BUFFER_HOST) == ZARC_UNAVAILABLE);
}

int main(void)
{
    test_publication();
    test_open();
    test_bounded();
    test_restart();
    test_ownership();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-IPC-SESSION PASS\n");
    return 0;
}
