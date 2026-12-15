/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_FIXTURE_RECEIVER_LINK_H
#define ZARC_FIXTURE_RECEIVER_LINK_H
#include "zarc/core.h"
#ifdef __cplusplus
extern "C" {
#endif
/* Local isolated fixture context only; CAN identifiers are not credentials. */
enum zarc_result zarc_fixture_link_begin(uint32_t (*clock_ms)(void));
/* Trusted transport lifecycle callbacks, not a wire negotiation or credential.
 * Owner serializes calls; new wire sessions must increase without wrap. */
enum zarc_result zarc_fixture_link_begin_session(uint32_t (*clock_ms)(void),uint32_t,uint16_t,uint16_t,uint16_t);
enum zarc_result zarc_fixture_link_poll(void);
uint64_t zarc_fixture_link_epoch(void);
enum zarc_result zarc_fixture_link_heartbeat(uint64_t);
enum zarc_result zarc_fixture_link_begin_snapshot(uint64_t);
enum zarc_result zarc_fixture_link_snapshot(uint64_t,uint64_t,uint32_t);
enum zarc_result zarc_fixture_link_event(uint64_t,uint64_t,uint32_t);
bool zarc_fixture_link_observe(uint64_t *,uint32_t *);
enum zarc_result zarc_fixture_link_request(const uint8_t *,size_t,bool *,bool *,enum zarc_result *);
void zarc_fixture_link_end(void);
uint32_t zarc_fixture_link_handled(void);
uint8_t zarc_fixture_link_value(void);
#ifdef __cplusplus
}
#endif
#endif
