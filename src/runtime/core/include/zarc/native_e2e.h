/* SPDX-License-Identifier: MIT */
#ifndef ZARC_NATIVE_E2E_H
#define ZARC_NATIVE_E2E_H
#include "zarc/core.h"
#ifdef __cplusplus
extern "C" {
#endif
/* Optional synthetic reference profile only; NOT AUTOSAR or safety evidence.
 * Single owner. No dynamic allocation, no cryptographic authentication. */
#define ZARC_E2E_MAX_PAYLOAD 256u
#define ZARC_E2E_MAX_FRAME 274u
struct zarc_e2e_receiver { uint32_t data_id, epoch, sequence; };
enum zarc_result zarc_e2e_init(struct zarc_e2e_receiver *, uint32_t, uint32_t);
enum zarc_result zarc_e2e_restart(struct zarc_e2e_receiver *, uint32_t);
enum zarc_result zarc_e2e_encode(uint32_t, uint32_t, uint32_t,
    const uint8_t *, size_t, uint8_t *, size_t, size_t *);
enum zarc_result zarc_e2e_receive(struct zarc_e2e_receiver *,
    const uint8_t *, size_t, uint8_t *, size_t, size_t *);
#ifdef __cplusplus
}
#endif
#endif
