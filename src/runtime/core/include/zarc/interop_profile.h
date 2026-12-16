/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_INTEROP_PROFILE_H
#define ZARC_INTEROP_PROFILE_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate versioned interoperability binding (ZARC-INT-001, ZARC-ADOPT-021).
 *
 * Each selected peer gets an explicitly versioned binding that states the
 * direction it covers, the roles it accepts, the approved semantic profile, the
 * behaviours the peer's binding makes mandatory, which of those this integration
 * actually realizes, and the numeric limit it is declared to. Untested
 * capability stays unclaimed: a mandatory behaviour that is not realized is
 * refused at admission and named, so it can never be assumed to work.
 *
 * A version this binding does not publish is a mismatch, not a fallback, and a
 * peer with no binding at all is unknown. The link is admitted, loss is recorded
 * explicitly, and recovery is a new admission of the same profile. The binding
 * describes the integration's contract with the peer; a network protocol claim
 * still needs its own admitted fixture. No I/O. */

#define ZARC_INTEROP_PROFILES 4u

enum zarc_interop_peer {
    ZARC_PEER_AUTOSAR = 0,
    ZARC_PEER_OEM,
    ZARC_PEER_J1939,
    ZARC_PEER_ISOBUS,
    ZARC_PEER_FILE,
    ZARC_PEER_NETWORK
};

enum zarc_interop_direction {
    ZARC_INTEROP_NONE = 0,
    ZARC_INTEROP_RECEIVE,
    ZARC_INTEROP_SEND,
    ZARC_INTEROP_EXCHANGE
};

struct zarc_interop_profile {
    uint16_t peer;
    uint16_t version;
    enum zarc_interop_direction direction;
    uint32_t role_mask;
    uint32_t mandatory;
    uint32_t realized;
    uint32_t limit;
    uint32_t semantics;
};

struct zarc_interop_binding {
    struct zarc_interop_profile profiles[ZARC_INTEROP_PROFILES];
    uint8_t count;
    uint8_t active;
    uint16_t active_peer;
    uint32_t refusals;
    uint32_t mismatches;
    uint32_t losses;
    uint32_t recoveries;
    uint32_t exchanges;
    bool linked;
    bool lost;
};

/* One binding per peer and version. A binding without a direction, a role, a
 * mandatory behaviour, a declared limit or an approved semantic profile is not
 * a binding. */
enum zarc_result zarc_interop_publish(struct zarc_interop_binding *binding,
    enum zarc_interop_peer peer, uint16_t version,
    enum zarc_interop_direction direction, uint32_t role_mask, uint32_t mandatory,
    uint32_t realized, uint32_t limit, uint32_t semantics);
/* Admits a version and role. A version the peer does not publish is a mismatch,
 * an unrealized mandatory behaviour is named in `missing` and refused, and an
 * unauthorized role is denied. */
enum zarc_result zarc_interop_admit(struct zarc_interop_binding *binding,
    enum zarc_interop_peer peer, uint16_t version, uint32_t role,
    uint32_t *missing);
/* Exchanges only over an admitted link, only in a direction the binding covers,
 * and always reports the declared limit. */
enum zarc_result zarc_interop_exchange(struct zarc_interop_binding *binding,
    enum zarc_interop_direction direction, uint32_t *limit);
/* Records an explicit link loss; recovery is the next successful admission. */
enum zarc_result zarc_interop_lost(struct zarc_interop_binding *binding);
#ifdef __cplusplus
}
#endif
#endif
