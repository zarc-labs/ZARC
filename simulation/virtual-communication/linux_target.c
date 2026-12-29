/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/core.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
int demo_open(void);
int demo_encode(unsigned char value, unsigned int id, unsigned char *wire);
int demo_admit(const unsigned char *wire);
void demo_close(void);

static int nibble(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    return -1;
}

int main(int argc, char **argv)
{
    unsigned char wire[ZARC_WIRE_SIZE];
    int result = 1;
    if (argc != 3 || demo_open() != 0) return 1;
    if (strcmp(argv[1], "encode") == 0) {
        char *end;
        unsigned long id = strtoul(argv[2], &end, 10);
        if (*argv[2] && !*end && id > 0 && id <= 1000000 &&
            demo_encode((unsigned char)((id * 17) % 101), (unsigned int)id, wire) == 0) {
            for (size_t i = 0; i < sizeof wire; ++i) printf("%02x", wire[i]);
            puts("");
            result = 0;
        }
    } else if (strcmp(argv[1], "admit") == 0 && strlen(argv[2]) == sizeof wire * 2) {
        for (size_t i = 0; i < sizeof wire; ++i) {
            int hi = nibble(argv[2][2*i]), lo = nibble(argv[2][2*i+1]);
            if (hi < 0 || lo < 0) goto done;
            wire[i] = (unsigned char)(hi * 16 + lo);
        }
        if (demo_admit(wire) == 0) { puts("ACCEPTED"); result = 0; }
    }
done:
    demo_close();
    return result;
}
