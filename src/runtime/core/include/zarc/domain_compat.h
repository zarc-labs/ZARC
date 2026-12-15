/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_DOMAIN_COMPAT_H
#define ZARC_DOMAIN_COMPAT_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Versioned processor-domain compatibility and initialization data
 * (ZARC-NET-003).
 *
 * An integrated real-time target is a composition of processor domains that
 * each own part of the SoC across the device, reset, clock, memory, boot-image
 * and DMA boundaries. Every domain profile records, per boundary, which owner
 * holds it and whether that ownership is exclusive, together with its profile
 * version, the firmware dependency (boot image) it needs and the identity of
 * the initialization evidence that establishes it.
 *
 * A set is admitted only when every boundary of every profile is claimed and
 * initialized, and no boundary is exclusively claimed by two different owners.
 * A conflicting set is excluded rather than resolved by ordering. An
 * independent restart keeps the recorded composition and versioned dependency
 * data but drops the initialization evidence, so an approved compatible set is
 * re-established after every restart while an incompatible set fails admission
 * again. No I/O. */

#define ZARC_DOMAIN_PROFILES 4u
#define ZARC_DOMAIN_COUNT 6u
#define ZARC_DOMAIN_ALL ((uint32_t)((1u << ZARC_DOMAIN_COUNT) - 1u))

enum zarc_domain_boundary {
    ZARC_DOMAIN_DEVICE = 0,
    ZARC_DOMAIN_RESET,
    ZARC_DOMAIN_CLOCK,
    ZARC_DOMAIN_MEMORY,
    ZARC_DOMAIN_BOOT_IMAGE,
    ZARC_DOMAIN_DMA
};

struct zarc_domain_claim {
    uint32_t owner;
    bool exclusive;
    bool initialized;
};

struct zarc_domain_profile {
    uint32_t id;
    uint16_t version;
    uint32_t boot_image;
    uint32_t initialization;
    struct zarc_domain_claim claims[ZARC_DOMAIN_COUNT];
};

struct zarc_domain_set {
    struct zarc_domain_profile profiles[ZARC_DOMAIN_PROFILES];
    uint8_t count;
    uint32_t refusals;
    uint32_t conflicts;
    uint32_t restarts;
    uint32_t admissions;
    bool admitted;
};

/* Records one versioned domain profile with its firmware dependency and its
 * initialization evidence identity. */
enum zarc_result zarc_domain_record(struct zarc_domain_set *set, uint32_t id,
    uint16_t version, uint32_t boot_image, uint32_t initialization);
/* Claims one boundary for an owner. A boundary is claimed once per profile. */
enum zarc_result zarc_domain_claim(struct zarc_domain_set *set, uint32_t id,
    enum zarc_domain_boundary boundary, uint32_t owner, bool exclusive);
/* Marks a claimed boundary as initialized. A boundary with no claim cannot be
 * initialized, so ownership is never implied by evidence alone. */
enum zarc_result zarc_domain_initialize(struct zarc_domain_set *set, uint32_t id,
    enum zarc_domain_boundary boundary);
/* Admits the whole set. `missing` names, bit per boundary, what is unclaimed or
 * uninitialized; an exclusive boundary held by two owners is a conflict. */
enum zarc_result zarc_domain_admit(struct zarc_domain_set *set, uint32_t *missing);
/* Records an independent restart: the recorded composition survives, the
 * initialization evidence does not, and admission has to be re-established. */
enum zarc_result zarc_domain_restart(struct zarc_domain_set *set);
#ifdef __cplusplus
}
#endif
#endif
