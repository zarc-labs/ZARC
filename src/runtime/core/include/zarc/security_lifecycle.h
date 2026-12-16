/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_SECURITY_LIFECYCLE_H
#define ZARC_SECURITY_LIFECYCLE_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Identity and credential lifecycle, verified-boot admission, decommissioning
 * disposition and network protection key lifecycle (ZARC-ASR-005, ZARC-ASR-026,
 * ZARC-ASR-027, ZARC-NET-011).
 *
 * Credentials are held by a named provider with declared capabilities and an
 * accountable owner. Provisioning refuses a duplicate identity, an identity
 * that requires hardware backing the provider cannot offer, and a region the
 * provider policy does not cover. Rotation and revocation keep a monotonic
 * epoch, so a stale credential cannot be reinstated silently.
 *
 * Verified boot admits only an image digest on the approved list after the
 * trust chain is reported verified; it never substitutes for update admission.
 * Replacement and decommissioning revoke the identity or perform the authorized
 * transfer and record the disposition, and data purge is a precondition rather
 * than an assumption.
 *
 * Network protection keys follow an explicit activation, epoch and expiry
 * policy with an allocated latency budget; an expired or unavailable key
 * reports an unavailable state instead of continuing unprotected.
 *
 * No heap. The caller supplies provider capability, attestation results and
 * trust-chain evidence. */

#define ZARC_SEC_NAME_MAX 33
#define ZARC_SEC_REGION_MAX 17
#define ZARC_SEC_DIGEST_MAX 65
#define ZARC_SEC_CREDENTIALS 4
#define ZARC_SEC_IMAGES 4

enum zarc_credential_state {
    ZARC_CRED_ABSENT,
    ZARC_CRED_PROVISIONED,
    ZARC_CRED_ROTATING,
    ZARC_CRED_REVOKED
};
enum zarc_identity_capability {
    ZARC_CAP_HW_BACKED = 1u,
    ZARC_CAP_ATTESTATION = 2u,
    ZARC_CAP_REGIONAL_POLICY = 4u
};

struct zarc_identity_provider {
    char name[ZARC_SEC_NAME_MAX];
    char owner[ZARC_SEC_NAME_MAX];
    char region[ZARC_SEC_REGION_MAX];
    uint32_t capabilities;
};
struct zarc_credential {
    char identity[ZARC_SEC_NAME_MAX];
    enum zarc_credential_state state;
    uint32_t epoch;
    char region[ZARC_SEC_REGION_MAX];
    bool hardware_backed;
};
struct zarc_net_key {
    uint32_t id, epoch;
    uint32_t activated_ms, lifetime_ms, expires_ms, latency_us;
    char provider[ZARC_SEC_NAME_MAX];
    bool active;
};
struct zarc_security {
    struct zarc_identity_provider provider;
    struct zarc_credential credentials[ZARC_SEC_CREDENTIALS];
    size_t credential_count;
    char trust_anchor[ZARC_SEC_NAME_MAX];
    char approved_images[ZARC_SEC_IMAGES][ZARC_SEC_DIGEST_MAX];
    size_t image_count;
    struct zarc_net_key key;
    uint32_t key_latency_budget_us;
    char disposition[ZARC_SEC_NAME_MAX];
    uint32_t provisions, rotations, revocations, denials, boot_admissions;
    bool provider_set, configured;
};

/* Declares the provider and the capabilities the configuration requires. A
 * missing owner or region, an unknown capability bit or a capability the
 * provider does not offer is refused. */
enum zarc_result zarc_security_provider(struct zarc_security *security,
    const struct zarc_identity_provider *provider, uint32_t required_capabilities,
    uint32_t key_latency_budget_us);
/* Provisions a new identity. A duplicate identity (including a revoked one) is
 * refused; hardware backing is required when the configuration demands it. */
enum zarc_result zarc_security_provision(struct zarc_security *security,
    const char *identity, bool hardware_backed_required);
/* Rotation increments the epoch of a provisioned credential. */
enum zarc_result zarc_security_rotate(struct zarc_security *security,
    const char *identity, uint32_t *epoch);
enum zarc_result zarc_security_revoke(struct zarc_security *security, const char *identity);
/* Replacement: the old identity is revoked and the new one provisioned, or the
 * authorized transfer is recorded. */
enum zarc_result zarc_security_replace(struct zarc_security *security,
    const char *old_identity, const char *new_identity, bool transfer_authorized);
/* Decommissioning requires the data purge to have happened; every credential is
 * revoked and the disposition is recorded. */
enum zarc_result zarc_security_decommission(struct zarc_security *security,
    bool data_purged);
enum zarc_result zarc_security_approve_image(struct zarc_security *security,
    const char *digest);
/* Verified boot: the trust chain must be reported verified and the digest must
 * be on the approved list. */
enum zarc_result zarc_security_boot_admit(struct zarc_security *security,
    const char *digest, bool chain_verified);
/* Network protection key activation: a non-zero lifetime, a non-regressing
 * epoch and a measured latency inside the allocated budget are required. */
enum zarc_result zarc_security_key_activate(struct zarc_security *security,
    uint32_t id, uint32_t epoch, uint32_t now_ms, uint32_t lifetime_ms,
    uint32_t latency_us);
/* Expiry is settled here; an expired key is inactive and reported unavailable. */
enum zarc_result zarc_security_key_poll(struct zarc_security *security, uint32_t now_ms);
bool zarc_security_key_available(const struct zarc_security *security, uint32_t now_ms);
#ifdef __cplusplus
}
#endif
#endif
