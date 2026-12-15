/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_PLACEMENT_H
#define ZARC_PLACEMENT_H

#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate relocatable placement contract (ZARC-SYS-012).
 *
 * The same domain algorithm source may run stand-alone, inside a local
 * consolidated composition or distributed, but every admitted placement
 * declares its own resource and timing budget and its own authority. A
 * placement that needs a link is only admitted as a distributed placement, a
 * placement without authority is refused, and losing the link degrades only
 * the distributed placement. No I/O. */

#define ZARC_PLACEMENTS 3u
#define ZARC_PLACEMENT_SOURCE_MAX 24u

enum zarc_placement_kind {
    ZARC_PLACE_STANDALONE = 0,
    ZARC_PLACE_LOCAL,
    ZARC_PLACE_DISTRIBUTED
};

struct zarc_placement {
    enum zarc_placement_kind kind;
    uint32_t cpu_budget_us;
    uint32_t latency_budget_us;
    bool authority_granted;
    bool link_required;
    bool link_up;
};

struct zarc_placement_set {
    char source[ZARC_PLACEMENT_SOURCE_MAX];
    uint32_t source_hash;
    struct zarc_placement items[ZARC_PLACEMENTS];
    uint8_t count;
    uint32_t refusals;
    bool declared;
    bool admitted;
};

/* One source identity and build hash is shared by every placement of the
 * component, so a placement never silently changes the domain algorithm. */
enum zarc_result zarc_placement_declare(struct zarc_placement_set *set,
    const char *source, uint32_t source_hash);
/* A placement must be authorized and budgeted; a duplicate placement kind, a
 * missing authority or a link requirement outside a distributed placement is
 * refused. */
enum zarc_result zarc_placement_add(struct zarc_placement_set *set,
    const struct zarc_placement *placement);
/* Admits the declared set: at least one placement, and every distributed
 * placement must declare the link contract it depends on. */
enum zarc_result zarc_placement_admit(struct zarc_placement_set *set);
/* Compares typed semantic outputs of two placements of the same source within
 * a predeclared tolerance. */
enum zarc_result zarc_placement_compare(const struct zarc_placement_set *set,
    enum zarc_placement_kind kind, int32_t expected, int32_t observed,
    uint32_t tolerance, bool *matches);
/* Reports and sets the link state of a distributed placement only. */
enum zarc_result zarc_placement_link(struct zarc_placement_set *set,
    enum zarc_placement_kind kind, bool up);
bool zarc_placement_operational(const struct zarc_placement_set *set,
    enum zarc_placement_kind kind);
#ifdef __cplusplus
}
#endif
#endif
