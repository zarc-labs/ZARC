/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/security_lifecycle.h"

#include <string.h>

static const uint32_t known_capabilities =
    ZARC_CAP_HW_BACKED | ZARC_CAP_ATTESTATION | ZARC_CAP_REGIONAL_POLICY;

static void copy_text(char *dst, size_t cap, const char *src)
{
    size_t i = 0;
    if (cap == 0) return;
    if (src == NULL) { dst[0] = '\0'; return; }
    while (src[i] != '\0' && i + 1u < cap) { dst[i] = src[i]; i++; }
    dst[i] = '\0';
}

static bool named(const char *text) { return text != NULL && text[0] != '\0'; }

static bool hex_digest(const char *digest)
{
    size_t i;
    if (digest == NULL || strlen(digest) != ZARC_SEC_DIGEST_MAX - 1u) return false;
    for (i = 0; i < ZARC_SEC_DIGEST_MAX - 1u; i++) {
        char c = digest[i];
        bool ok = (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
        if (!ok) return false;
    }
    return true;
}

static struct zarc_credential *find_credential(struct zarc_security *security,
    const char *identity)
{
    size_t i;
    for (i = 0; i < security->credential_count && i < ZARC_SEC_CREDENTIALS; i++)
        if (strcmp(security->credentials[i].identity, identity) == 0)
            return &security->credentials[i];
    return NULL;
}

enum zarc_result zarc_security_provider(struct zarc_security *security,
    const struct zarc_identity_provider *provider, uint32_t required_capabilities,
    uint32_t key_latency_budget_us)
{
    if (security == NULL || provider == NULL) return ZARC_INVALID;
    if (!named(provider->name) || !named(provider->owner) || !named(provider->region))
        return ZARC_INVALID;
    if ((provider->capabilities & ~known_capabilities) != 0u) return ZARC_INVALID;
    if ((required_capabilities & ~known_capabilities) != 0u) return ZARC_INVALID;
    if ((provider->capabilities & required_capabilities) != required_capabilities)
        return ZARC_DENIED;
    if (key_latency_budget_us == 0u) return ZARC_INVALID;
    memset(security, 0, sizeof(*security));
    security->provider = *provider;
    security->key_latency_budget_us = key_latency_budget_us;
    security->key.provider[0] = '\0';
    security->provider_set = true;
    security->configured = true;
    return ZARC_OK;
}

enum zarc_result zarc_security_provision(struct zarc_security *security,
    const char *identity, bool hardware_backed_required)
{
    struct zarc_credential *slot;
    if (security == NULL || !security->provider_set) return ZARC_INVALID;
    if (!named(identity) || strlen(identity) >= ZARC_SEC_NAME_MAX) return ZARC_INVALID;
    if (find_credential(security, identity) != NULL) { security->denials++; return ZARC_CONFLICT; }
    if (security->credential_count >= ZARC_SEC_CREDENTIALS) return ZARC_FULL;
    if (hardware_backed_required &&
        (security->provider.capabilities & ZARC_CAP_HW_BACKED) == 0u) {
        security->denials++;
        return ZARC_DENIED;
    }
    slot = &security->credentials[security->credential_count];
    memset(slot, 0, sizeof(*slot));
    copy_text(slot->identity, ZARC_SEC_NAME_MAX, identity);
    copy_text(slot->region, ZARC_SEC_REGION_MAX, security->provider.region);
    slot->state = ZARC_CRED_PROVISIONED;
    slot->epoch = 1u;
    slot->hardware_backed = (security->provider.capabilities & ZARC_CAP_HW_BACKED) != 0u;
    security->credential_count++;
    security->provisions++;
    return ZARC_OK;
}

enum zarc_result zarc_security_rotate(struct zarc_security *security,
    const char *identity, uint32_t *epoch)
{
    struct zarc_credential *credential;
    if (security == NULL || !security->provider_set || !named(identity)) return ZARC_INVALID;
    credential = find_credential(security, identity);
    if (credential == NULL) return ZARC_UNAVAILABLE;
    if (credential->state != ZARC_CRED_PROVISIONED) { security->denials++; return ZARC_CONFLICT; }
    credential->epoch++;
    security->rotations++;
    if (epoch != NULL) *epoch = credential->epoch;
    return ZARC_OK;
}

enum zarc_result zarc_security_revoke(struct zarc_security *security, const char *identity)
{
    struct zarc_credential *credential;
    if (security == NULL || !security->provider_set || !named(identity)) return ZARC_INVALID;
    credential = find_credential(security, identity);
    if (credential == NULL) return ZARC_UNAVAILABLE;
    if (credential->state == ZARC_CRED_REVOKED) return ZARC_CONFLICT;
    credential->state = ZARC_CRED_REVOKED;
    credential->epoch++;
    security->revocations++;
    return ZARC_OK;
}

enum zarc_result zarc_security_replace(struct zarc_security *security,
    const char *old_identity, const char *new_identity, bool transfer_authorized)
{
    enum zarc_result result;
    if (security == NULL || !security->provider_set) return ZARC_INVALID;
    if (!named(old_identity) || !named(new_identity)) return ZARC_INVALID;
    result = zarc_security_revoke(security, old_identity);
    if (result != ZARC_OK) return result;
    if (!transfer_authorized) {
        copy_text(security->disposition, ZARC_SEC_NAME_MAX, "revoked-no-transfer");
        security->denials++;
        return ZARC_DENIED;
    }
    result = zarc_security_provision(security, new_identity, false);
    if (result != ZARC_OK) return result;
    copy_text(security->disposition, ZARC_SEC_NAME_MAX, "transferred");
    return ZARC_OK;
}

enum zarc_result zarc_security_decommission(struct zarc_security *security,
    bool data_purged)
{
    size_t i;
    if (security == NULL || !security->provider_set) return ZARC_INVALID;
    if (!data_purged) { security->denials++; return ZARC_DENIED; }
    for (i = 0; i < security->credential_count && i < ZARC_SEC_CREDENTIALS; i++) {
        if (security->credentials[i].state == ZARC_CRED_REVOKED) continue;
        security->credentials[i].state = ZARC_CRED_REVOKED;
        security->credentials[i].epoch++;
        security->revocations++;
    }
    security->key.active = false;
    copy_text(security->disposition, ZARC_SEC_NAME_MAX, "decommissioned,data-purged");
    return ZARC_OK;
}

enum zarc_result zarc_security_approve_image(struct zarc_security *security,
    const char *digest)
{
    if (security == NULL || !security->provider_set) return ZARC_INVALID;
    if (!hex_digest(digest)) return ZARC_INVALID;
    if (security->image_count >= ZARC_SEC_IMAGES) return ZARC_FULL;
    copy_text(security->approved_images[security->image_count], ZARC_SEC_DIGEST_MAX, digest);
    security->image_count++;
    return ZARC_OK;
}

enum zarc_result zarc_security_boot_admit(struct zarc_security *security,
    const char *digest, bool chain_verified)
{
    size_t i;
    bool approved = false;
    if (security == NULL || !security->provider_set) return ZARC_INVALID;
    if (!hex_digest(digest)) return ZARC_INVALID;
    if (!chain_verified) { security->denials++; return ZARC_DENIED; }
    for (i = 0; i < security->image_count && i < ZARC_SEC_IMAGES; i++)
        if (strcmp(security->approved_images[i], digest) == 0) approved = true;
    if (!approved) { security->denials++; return ZARC_DENIED; }
    security->boot_admissions++;
    return ZARC_OK;
}

enum zarc_result zarc_security_key_activate(struct zarc_security *security,
    uint32_t id, uint32_t epoch, uint32_t now_ms, uint32_t lifetime_ms,
    uint32_t latency_us)
{
    if (security == NULL || !security->provider_set) return ZARC_INVALID;
    if (lifetime_ms == 0u) return ZARC_INVALID;
    if (latency_us > security->key_latency_budget_us) { security->denials++; return ZARC_DENIED; }
    if (security->key.active && epoch < security->key.epoch) {
        security->denials++;
        return ZARC_DENIED;
    }
    security->key.id = id;
    security->key.epoch = epoch;
    security->key.activated_ms = now_ms;
    security->key.lifetime_ms = lifetime_ms;
    security->key.expires_ms = now_ms + lifetime_ms;
    security->key.latency_us = latency_us;
    copy_text(security->key.provider, ZARC_SEC_NAME_MAX, security->provider.name);
    security->key.active = true;
    return ZARC_OK;
}

enum zarc_result zarc_security_key_poll(struct zarc_security *security, uint32_t now_ms)
{
    if (security == NULL || !security->provider_set) return ZARC_INVALID;
    if (!security->key.active) return ZARC_UNAVAILABLE;
    if (now_ms - security->key.activated_ms > security->key.lifetime_ms) {
        security->key.active = false;
        return ZARC_EXPIRED;
    }
    return ZARC_OK;
}

bool zarc_security_key_available(const struct zarc_security *security, uint32_t now_ms)
{
    if (security == NULL || !security->provider_set || !security->key.active) return false;
    return now_ms - security->key.activated_ms <= security->key.lifetime_ms;
}
