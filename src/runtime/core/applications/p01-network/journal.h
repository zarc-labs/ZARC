/* SPDX-License-Identifier: MIT */
#ifndef ZARC_P01_JOURNAL_H
#define ZARC_P01_JOURNAL_H
#include "journal_codec.h"
int p01_journal_open(void);
int p01_journal_append(uint32_t kind,uint32_t code,uint32_t value,uint32_t tick,uint32_t epoch);
void p01_journal_close(void);
#endif
