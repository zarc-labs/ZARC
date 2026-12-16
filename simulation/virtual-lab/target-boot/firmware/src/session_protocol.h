/* SPDX-License-Identifier: Apache-2.0 */
#ifndef VHL_SESSION_PROTOCOL_H
#define VHL_SESSION_PROTOCOL_H
#include "role_service.h"
#include <stddef.h>

#define VHL_SESSION_LINE_MAX 64u
/* Exact ASCII sample record, no implicit defaults or hardware authority.
 * Returns false without modifying output on malformed input. */
bool vhl_parse_sample(const char *line, struct vhl_sample *sample);
#endif
