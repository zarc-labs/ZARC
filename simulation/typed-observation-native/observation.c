/* SPDX-License-Identifier: Apache-2.0 */
#include "observation.h"

_Static_assert(sizeof(uint32_t) == 4 && sizeof(int32_t) == 4, "32-bit fields required");
/* Closed origin table, listed from the generated contract header. An id whose
   entry is absent keeps length zero and is therefore never admissible. */
static const char *const zarc_obs_origin_text[ZARC_OBS_ORIGIN_COUNT] = {
    [ZARC_OBS_ORIGIN_RUNTIME - 1u] = ZARC_OBS_ORIGIN_RUNTIME_TEXT,
    [ZARC_OBS_ORIGIN_SIMULATED - 1u] = ZARC_OBS_ORIGIN_SIMULATED_TEXT,
    [ZARC_OBS_ORIGIN_FIXTURE - 1u] = ZARC_OBS_ORIGIN_FIXTURE_TEXT,
    [ZARC_OBS_ORIGIN_DEMO - 1u] = ZARC_OBS_ORIGIN_DEMO_TEXT,
};
static const uint8_t zarc_obs_origin_length[ZARC_OBS_ORIGIN_COUNT] = {
    [ZARC_OBS_ORIGIN_RUNTIME - 1u] = ZARC_OBS_ORIGIN_RUNTIME_LENGTH,
    [ZARC_OBS_ORIGIN_SIMULATED - 1u] = ZARC_OBS_ORIGIN_SIMULATED_LENGTH,
    [ZARC_OBS_ORIGIN_FIXTURE - 1u] = ZARC_OBS_ORIGIN_FIXTURE_LENGTH,
    [ZARC_OBS_ORIGIN_DEMO - 1u] = ZARC_OBS_ORIGIN_DEMO_LENGTH,
};
static uint32_t origin_size(uint8_t id) {
    return id >= 1u && id <= ZARC_OBS_ORIGIN_COUNT ? zarc_obs_origin_length[id - 1u] : 0u;
}
static const char *origin_word(uint8_t id) {
    return id >= 1u && id <= ZARC_OBS_ORIGIN_COUNT ? zarc_obs_origin_text[id - 1u] : 0;
}
typedef struct { uint8_t *data; size_t length, position; } writer;
typedef struct { const uint8_t *data; size_t length, position; } reader;

static int put(writer *w, uint8_t value) {
    if (w->position >= w->length) return 0;
    w->data[w->position++] = value;
    return 1;
}
static int get(reader *r, uint8_t *value) {
    if (r->position >= r->length) return 0;
    *value = r->data[r->position++];
    return 1;
}
static int expect(reader *r, uint8_t expected) {
    uint8_t value;
    return get(r, &value) && value == expected;
}
static int valid(const zarc_observation *o) {
    if (o->version != ZARC_OBS_VERSION_VALUE || o->epoch < ZARC_OBS_EPOCH_MIN || o->quality > ZARC_OBS_QUALITY_MAX ||
        o->producer_length < ZARC_OBS_PRODUCER_MIN || o->producer_length > ZARC_OBS_PRODUCER_MAX ||
        origin_size(o->origin) == 0u) return 0;
    for (size_t i = 0; i < o->producer_length; ++i) {
        uint8_t c = o->producer[i];
        if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
              (c >= '0' && c <= '9') || c == '_' || c == '-')) return 0;
    }
    return 1;
}
static uint32_t zigzag(int32_t value) {
    if (value >= 0) return (uint32_t)value * 2u;
    return (uint32_t)(-(int64_t)value) * 2u - 1u;
}
static int32_t unzigzag(uint32_t value) {
    int32_t magnitude = (int32_t)(value >> 1);
    return value & 1u ? -magnitude - 1 : magnitude;
}
static int put_var(writer *w, uint32_t value) {
    while (value >= 128u) {
        if (!put(w, (uint8_t)((value & 127u) | 128u))) return 0;
        value >>= 7;
    }
    return put(w, (uint8_t)value);
}
static int get_var(reader *r, uint32_t *value) {
    uint32_t result = 0;
    for (unsigned i = 0; i < 5; ++i) {
        uint8_t byte;
        if (!get(r, &byte) || (i == 4 && byte > 15u)) return 0;
        result |= (uint32_t)(byte & 127u) << (7u * i);
        if (!(byte & 128u)) {
            if (i && byte == 0) return 0;
            *value = result;
            return 1;
        }
    }
    return 0;
}
static int put_text(writer *w, const uint8_t *text, uint32_t length) {
    for (uint32_t i = 0; i < length; ++i) if (!put(w, text[i])) return 0;
    return 1;
}
static int get_producer(reader *r, zarc_observation *o, uint32_t length) {
    if (length < ZARC_OBS_PRODUCER_MIN || length > ZARC_OBS_PRODUCER_MAX || length > r->length - r->position) return 0;
    o->producer_length = (uint8_t)length;
    for (uint32_t i = 0; i < length; ++i) if (!get(r, &o->producer[i])) return 0;
    return 1;
}
/* Exact match against the closed token table. Unlisted text is refused, never
   approximated, and the reader position is restored on every failed candidate. */
static int get_origin(reader *r, zarc_observation *o, uint32_t length) {
    for (uint8_t id = 1u; id <= ZARC_OBS_ORIGIN_COUNT; ++id) {
        uint32_t size = origin_size(id);
        if (size != length || size > r->length - r->position) continue;
        const char *word = origin_word(id);
        size_t start = r->position;
        int matched = 1;
        for (uint32_t i = 0; i < size; ++i) {
            uint8_t byte;
            if (!get(r, &byte) || byte != (uint8_t)word[i]) { matched = 0; break; }
        }
        if (matched) { o->origin = id; return 1; }
        r->position = start;
    }
    return 0;
}
static int put_origin(writer *w, uint8_t id) {
    uint32_t size = origin_size(id);
    return size && put_text(w, (const uint8_t *)origin_word(id), size);
}
static int proto_encode(writer *w, const zarc_observation *o) {
    return put(w, ZARC_OBS_TAG_VERSION) && put_var(w, o->version) && put(w, ZARC_OBS_TAG_PRODUCER) && put_var(w, o->producer_length) &&
        put_text(w, o->producer, o->producer_length) && put(w, ZARC_OBS_TAG_EPOCH) && put_var(w, o->epoch) &&
        put(w, ZARC_OBS_TAG_GENERATION) && put_var(w, o->generation) && put(w, ZARC_OBS_TAG_TICK) && put_var(w, o->tick) &&
        put(w, ZARC_OBS_TAG_VALUE) && put_var(w, zigzag(o->value)) && put(w, ZARC_OBS_TAG_QUALITY) && put_var(w, o->quality) &&
        put(w, ZARC_OBS_TAG_ORIGIN) && put_var(w, origin_size(o->origin)) && put_origin(w, o->origin);
}
static int proto_decode(reader *r, zarc_observation *o) {
    uint32_t length, value;
    if (!expect(r, ZARC_OBS_TAG_VERSION) || !get_var(r, &o->version) || !expect(r, ZARC_OBS_TAG_PRODUCER) || !get_var(r, &length) ||
        !get_producer(r, o, length) || !expect(r, ZARC_OBS_TAG_EPOCH) || !get_var(r, &o->epoch) ||
        !expect(r, ZARC_OBS_TAG_GENERATION) || !get_var(r, &o->generation) || !expect(r, ZARC_OBS_TAG_TICK) || !get_var(r, &o->tick) ||
        !expect(r, ZARC_OBS_TAG_VALUE) || !get_var(r, &value) || !expect(r, ZARC_OBS_TAG_QUALITY) || !get_var(r, &o->quality) ||
        !expect(r, ZARC_OBS_TAG_ORIGIN) || !get_var(r, &length) || !get_origin(r, o, length)) return 0;
    o->value = unzigzag(value);
    return 1;
}
static int put_head(writer *w, uint8_t major, uint32_t value) {
    uint8_t base = (uint8_t)(major << 5);
    if (value < 24u) return put(w, (uint8_t)(base | value));
    unsigned width = value <= 255u ? 1u : value <= 65535u ? 2u : 4u;
    uint8_t code = width == 1 ? 24 : width == 2 ? 25 : 26;
    if (!put(w, (uint8_t)(base | code))) return 0;
    for (unsigned i = width; i > 0; --i) if (!put(w, (uint8_t)(value >> (8u * (i - 1u))))) return 0;
    return 1;
}
static int get_head(reader *r, uint8_t *major, uint32_t *value) {
    uint8_t head;
    if (!get(r, &head)) return 0;
    *major = (uint8_t)(head >> 5);
    uint8_t code = (uint8_t)(head & 31u);
    if (code < 24) { *value = code; return 1; }
    if (code > 26) return 0; /* no uint64, indefinite-length, or reserved arguments */
    unsigned width = 1u << (code - 24u);
    uint32_t result = 0;
    for (unsigned i = 0; i < width; ++i) {
        uint8_t byte;
        if (!get(r, &byte)) return 0;
        result = (result << 8) | byte;
    }
    if (result < (width == 1 ? 24u : width == 2 ? 256u : 65536u)) return 0;
    *value = result;
    return 1;
}
static int get_major(reader *r, uint8_t expected, uint32_t *value) {
    uint8_t major;
    return get_head(r, &major, value) && major == expected;
}
static int key(writer *w, const char *name, uint8_t length) {
    return put_head(w, 3, length) && put_text(w, (const uint8_t *)name, length);
}
static int expect_key(reader *r, const char *name, uint8_t length) {
    uint32_t size;
    if (!get_major(r, 3, &size) || size != length) return 0;
    for (uint8_t i = 0; i < length; ++i) if (!expect(r, (uint8_t)name[i])) return 0;
    return 1;
}
static int cbor_encode(writer *w, const zarc_observation *o) {
    uint32_t magnitude = o->value < 0 ? (uint32_t)(-1 - (int64_t)o->value) : (uint32_t)o->value;
    return put_head(w, 5, ZARC_OBS_FIELD_COUNT) && key(w, "tick", 4) && put_head(w, 0, o->tick) &&
        key(w, "epoch", 5) && put_head(w, 0, o->epoch) && key(w, "value", 5) &&
        put_head(w, o->value < 0 ? 1 : 0, magnitude) && key(w, "origin", 6) &&
        put_head(w, 3, origin_size(o->origin)) && put_origin(w, o->origin) && key(w, "quality", 7) &&
        put_head(w, 0, o->quality) && key(w, "version", 7) && put_head(w, 0, o->version) &&
        key(w, "producer", 8) && put_head(w, 3, o->producer_length) &&
        put_text(w, o->producer, o->producer_length) && key(w, "generation", 10) && put_head(w, 0, o->generation);
}
static int cbor_decode(reader *r, zarc_observation *o) {
    uint8_t major;
    uint32_t size, value;
    if (!get_major(r, 5, &size) || size != ZARC_OBS_FIELD_COUNT || !expect_key(r, "tick", 4) || !get_major(r, 0, &o->tick) ||
        !expect_key(r, "epoch", 5) || !get_major(r, 0, &o->epoch) || !expect_key(r, "value", 5) ||
        !get_head(r, &major, &value) || major > 1 || value > INT32_MAX) return 0;
    o->value = major == 0 ? (int32_t)value : -(int32_t)value - 1;
    return expect_key(r, "origin", 6) && get_major(r, 3, &size) && get_origin(r, o, size) &&
        expect_key(r, "quality", 7) && get_major(r, 0, &o->quality) &&
        expect_key(r, "version", 7) && get_major(r, 0, &o->version) &&
        expect_key(r, "producer", 8) && get_major(r, 3, &size) && get_producer(r, o, size) &&
        expect_key(r, "generation", 10) && get_major(r, 0, &o->generation);
}

static int literal(writer *w, const char *text) {
    for (; *text; ++text) if (!put(w, (uint8_t)*text)) return 0;
    return 1;
}
static int expect_literal(reader *r, const char *text) {
    for (; *text; ++text) if (!expect(r, (uint8_t)*text)) return 0;
    return 1;
}
static int put_decimal(writer *w, uint32_t value) {
    uint8_t digits[10];
    unsigned n = 0;
    do {
        digits[n++] = (uint8_t)('0' + value % 10u);
        value /= 10u;
    } while (value);
    while (n) if (!put(w, digits[--n])) return 0;
    return 1;
}
static int get_decimal(reader *r, uint32_t *value) {
    if (r->position >= r->length) return 0;
    uint8_t c = r->data[r->position];
    if (c < '0' || c > '9') return 0;
    if (c == '0') { ++r->position; *value = 0; return 1; }
    uint32_t result = 0;
    while (r->position < r->length) {
        c = r->data[r->position];
        if (c < '0' || c > '9') break;
        uint32_t digit = (uint32_t)(c - '0');
        if (result > (UINT32_MAX - digit) / 10u) return 0;
        result = result * 10u + digit;
        ++r->position;
    }
    *value = result;
    return 1;
}
static int get_signed_decimal(reader *r, int32_t *value) {
    int negative = r->position < r->length && r->data[r->position] == '-';
    if (negative) ++r->position;
    uint32_t magnitude;
    if (!get_decimal(r, &magnitude)) return 0;
    if (negative) {
        if (!magnitude || magnitude > (uint32_t)INT32_MAX + 1u) return 0;
        *value = -(int32_t)(magnitude - 1u) - 1;
    } else {
        if (magnitude > INT32_MAX) return 0;
        *value = (int32_t)magnitude;
    }
    return 1;
}
static int json_encode(writer *w, const zarc_observation *o) {
    uint32_t magnitude = o->value < 0 ? (uint32_t)(-(int64_t)o->value) : (uint32_t)o->value;
    return literal(w, "{\"epoch\":") && put_decimal(w, o->epoch) &&
        literal(w, ",\"generation\":") && put_decimal(w, o->generation) &&
        literal(w, ",\"origin\":\"") && put_origin(w, o->origin) && literal(w, "\"") &&
        literal(w, ",\"producer\":\"") && put_text(w, o->producer, o->producer_length) &&
        literal(w, "\",\"quality\":") && put_decimal(w, o->quality) &&
        literal(w, ",\"tick\":") && put_decimal(w, o->tick) && literal(w, ",\"value\":") &&
        (o->value >= 0 || put(w, '-')) && put_decimal(w, magnitude) &&
        literal(w, ",\"version\":") && put_decimal(w, o->version) && put(w, '}');
}
static int get_json_origin(reader *r, zarc_observation *o) {
    if (!expect_literal(r, ",\"origin\":\"") || r->position >= r->length) return 0;
    uint8_t first = r->data[r->position];
    for (uint8_t id = 1u; id <= ZARC_OBS_ORIGIN_COUNT; ++id) {
        uint32_t size = origin_size(id);
        const char *word = origin_word(id);
        if (!size || (uint8_t)word[0] != first) continue;
        size_t start = r->position;
        int matched = 1;
        for (uint32_t i = 0u; i < size; ++i) if (!expect(r, (uint8_t)word[i])) { matched = 0; break; }
        if (matched && expect(r, '"')) { o->origin = id; return 1; }
        r->position = start;
    }
    return 0;
}
static int json_decode(reader *r, zarc_observation *o) {
    if (!expect_literal(r, "{\"epoch\":") || !get_decimal(r, &o->epoch) ||
        !expect_literal(r, ",\"generation\":") || !get_decimal(r, &o->generation) ||
        !get_json_origin(r, o) || !expect_literal(r, ",\"producer\":\"")) return 0;
    uint8_t c;
    for (;;) {
        if (!get(r, &c)) return 0;
        if (c == '"') break;
        if (o->producer_length >= ZARC_OBS_PRODUCER_MAX) return 0;
        o->producer[o->producer_length++] = c;
    }
    return expect_literal(r, ",\"quality\":") && get_decimal(r, &o->quality) &&
        expect_literal(r, ",\"tick\":") && get_decimal(r, &o->tick) &&
        expect_literal(r, ",\"value\":") && get_signed_decimal(r, &o->value) &&
        expect_literal(r, ",\"version\":") && get_decimal(r, &o->version) && expect(r, '}');
}

zarc_obs_result zarc_obs_encode(zarc_obs_binding binding, const zarc_observation *record,
                                uint8_t *output, size_t capacity, size_t *written) {
    if (!record || !output || !written || !valid(record)) return ZARC_OBS_INVALID;
    uint8_t temporary[ZARC_OBS_WIRE_MAX];
    writer w = { temporary, sizeof temporary, 0 };
    int ok;
    if (binding == ZARC_OBS_PROTOBUF) ok = proto_encode(&w, record);
    else if (binding == ZARC_OBS_CBOR) ok = cbor_encode(&w, record);
    else if (binding == ZARC_OBS_JSON) ok = json_encode(&w, record);
    else return ZARC_OBS_INVALID;
    if (!ok || w.position > capacity) return ZARC_OBS_LIMIT;
    for (size_t i = 0; i < w.position; ++i) output[i] = temporary[i];
    *written = w.position;
    return ZARC_OBS_OK;
}
zarc_obs_result zarc_obs_decode(zarc_obs_binding binding, const uint8_t *input,
                                size_t length, zarc_observation *record) {
    if (!input || !record || !length) return ZARC_OBS_INVALID;
    if (length > ZARC_OBS_WIRE_MAX) return ZARC_OBS_LIMIT;
    reader r = { input, length, 0 };
    zarc_observation candidate = {0};
    int ok;
    if (binding == ZARC_OBS_PROTOBUF) ok = proto_decode(&r, &candidate);
    else if (binding == ZARC_OBS_CBOR) ok = cbor_decode(&r, &candidate);
    else if (binding == ZARC_OBS_JSON) ok = json_decode(&r, &candidate);
    else return ZARC_OBS_INVALID;
    if (!ok || r.position != length || !valid(&candidate)) return ZARC_OBS_INVALID;
    *record = candidate;
    return ZARC_OBS_OK;
}
