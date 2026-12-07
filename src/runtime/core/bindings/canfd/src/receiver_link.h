/* SPDX-License-Identifier: MIT */
#ifndef ZARC_FIXTURE_RECEIVER_LINK_H
#define ZARC_FIXTURE_RECEIVER_LINK_H
#include "zarc/core.h"
#ifdef __cplusplus
extern "C" {
#endif
/* Local isolated fixture context only; CAN identifiers are not credentials. */
enum zarc_result zarc_fixture_link_begin(uint32_t (*clock_ms)(void));
enum zarc_result zarc_fixture_link_request(const uint8_t *,size_t,bool *,bool *,enum zarc_result *);
void zarc_fixture_link_end(void);
uint32_t zarc_fixture_link_handled(void);
uint8_t zarc_fixture_link_value(void);
#ifdef __cplusplus
}
#endif
#endif
