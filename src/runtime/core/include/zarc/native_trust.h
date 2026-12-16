/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_NATIVE_TRUST_H
#define ZARC_NATIVE_TRUST_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

/* Verification-only provider for a selected host profile. No key generation,
 * storage, remote identity, authorization, firmware loading or secure boot.
 * The expected fingerprint must come from independently admitted policy. */
#define ZARC_TRUST_SHA256_BYTES 32u
#define ZARC_TRUST_ED25519_KEY_BYTES 32u
#define ZARC_TRUST_ED25519_SIGNATURE_BYTES 64u
#define ZARC_TRUST_MAX_MESSAGE 4096u
enum zarc_trust_algorithm { ZARC_TRUST_ED25519_RAW_V1=1 };
enum zarc_trust_result { ZARC_TRUST_VERIFIED, ZARC_TRUST_INVALID,
    ZARC_TRUST_UNSUPPORTED, ZARC_TRUST_KEY_MISMATCH, ZARC_TRUST_BAD_SIGNATURE,
    ZARC_TRUST_PROVIDER_FAILURE };
struct zarc_trust_policy {
    enum zarc_trust_algorithm algorithm;
    uint8_t expected_key_sha256[ZARC_TRUST_SHA256_BYTES];
};
enum zarc_trust_result zarc_openssl_verify(const struct zarc_trust_policy *policy,
    const uint8_t *key,size_t key_size,const uint8_t *message,size_t message_size,
    const uint8_t *signature,size_t signature_size);
#ifdef __cplusplus
}
#endif
#endif
