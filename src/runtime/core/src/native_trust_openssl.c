/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/native_trust.h"
#include <openssl/crypto.h>
#include <openssl/evp.h>

enum zarc_trust_result zarc_openssl_verify(const struct zarc_trust_policy *policy,
    const uint8_t *key,size_t key_size,const uint8_t *message,size_t message_size,
    const uint8_t *signature,size_t signature_size)
{
    if (!policy) return ZARC_TRUST_INVALID;
    if (policy->algorithm!=ZARC_TRUST_ED25519_RAW_V1) return ZARC_TRUST_UNSUPPORTED;
    if (!key||key_size!=ZARC_TRUST_ED25519_KEY_BYTES||!message||
        message_size>ZARC_TRUST_MAX_MESSAGE||!signature||
        signature_size!=ZARC_TRUST_ED25519_SIGNATURE_BYTES) return ZARC_TRUST_INVALID;
    uint8_t digest[ZARC_TRUST_SHA256_BYTES];
    unsigned int length=0;
    if (EVP_Digest(key,key_size,digest,&length,EVP_sha256(),NULL)!=1||
        length!=sizeof digest) return ZARC_TRUST_PROVIDER_FAILURE;
    if (CRYPTO_memcmp(digest,policy->expected_key_sha256,sizeof digest)!=0)
        return ZARC_TRUST_KEY_MISMATCH;
    EVP_PKEY *public_key=EVP_PKEY_new_raw_public_key(EVP_PKEY_ED25519,NULL,key,key_size);
    if (!public_key) return ZARC_TRUST_PROVIDER_FAILURE;
    EVP_MD_CTX *context=EVP_MD_CTX_new();
    enum zarc_trust_result result=ZARC_TRUST_PROVIDER_FAILURE;
    if (context&&EVP_DigestVerifyInit(context,NULL,NULL,NULL,public_key)==1) {
        int verified=EVP_DigestVerify(context,signature,signature_size,message,message_size);
        if (verified==1) result=ZARC_TRUST_VERIFIED;
        else if (verified==0) result=ZARC_TRUST_BAD_SIGNATURE;
    }
    EVP_MD_CTX_free(context);
    EVP_PKEY_free(public_key);
    return result;
}
