/* SPDX-License-Identifier: MIT */
#ifndef ZARC_CBOR_SCHEMA_H
#define ZARC_CBOR_SCHEMA_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Selected definite-length, preferred-encoding CBOR profile.
 * Schema descriptors are trusted, immutable local configuration and must
 * remain live for the call. No caller buffer is written, no heap is used.
 * Validation is admission of a representation, not authorization of an operation. */
#define ZARC_CBOR_MAX_DEPTH 16u
#define ZARC_CBOR_MAX_BYTES 65536u
#define ZARC_CBOR_MAX_FIELDS 32u
enum zarc_cbor_kind {
    ZARC_CBOR_UINT, ZARC_CBOR_INT, ZARC_CBOR_BOOL, ZARC_CBOR_NULL,
    ZARC_CBOR_BYTES, ZARC_CBOR_TEXT, ZARC_CBOR_ARRAY, ZARC_CBOR_MAP
};
struct zarc_cbor_schema;
struct zarc_cbor_field {
    const char *name;
    size_t name_size;
    const struct zarc_cbor_schema *value;
    bool required;
};
struct zarc_cbor_schema {
    enum zarc_cbor_kind kind;
    size_t max_count; /* bytes/text length or array/map item count */
    const struct zarc_cbor_schema *element; /* arrays only */
    const struct zarc_cbor_field *fields; /* maps only */
    size_t field_count;
};
struct zarc_cbor_limits {
    size_t max_encoded_bytes;
    size_t max_depth; /* root depth is zero; map keys count as children */
};
enum zarc_result zarc_cbor_validate(const uint8_t *,size_t,
    const struct zarc_cbor_schema *,struct zarc_cbor_limits);
#ifdef __cplusplus
}
#endif
#endif
