/* SPDX-License-Identifier: Apache-2.0 */
/* Isolated host fixture. No device I/O, network, or production control. */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static long clip(long v, long lo, long hi) { return v < lo ? lo : v > hi ? hi : v; }
static int number(const char *s, long *v) {
    char *end;
    errno = 0;
    *v = strtol(s, &end, 10);
    return !errno && end != s && !*end && *v >= -1000000 && *v <= 1000000;
}
#define ROLE(name, count) (!strcmp(role, name) && n == (count))
#define ONE(a) printf("%ld\n", (long)(a))
#define TWO(a,b) printf("%ld %ld\n", (long)(a), (long)(b))
int main(int argc, char **argv) {
    if (argc < 2 || argc > 12) return 2;
    const char *role = argv[1];
    const int n = argc - 2;
    long x[10] = {0};
    for (int i = 0; i < n; ++i) if (!number(argv[i+2], &x[i])) return 2;
    /* Inputs are ordered by the explicit Python adapter contract. */
    if (ROLE("sensor",2)) TWO(x[1] ? x[0] : 0,x[1]);
    else if (ROLE("brake",1)) TWO(x[0]*4,x[0]>0);
    else if (ROLE("steering",2)) { long m=x[1]>2000?15:30; ONE(clip(x[0],-m,m)); }
    else if (ROLE("adas",2)) ONE(!x[0]?0:x[1]?500:4000);
    else if (ROLE("vcu",7)) {
        long ready=x[0]&&x[2]&&!x[3];
        long target=x[4]<x[5]?x[4]:x[5];
        TWO(ready, ready&&!x[6]?clip((target-x[1])/10,0,200):0);
    }
    else if (ROLE("motor",4)) {
        long load=x[3]?0:x[1];
        TWO(clip(x[0]+load-x[2],0,4000),load);
    }
    else if (ROLE("bms",4)) {
        long soc=clip(x[0]+x[1]-x[2]/50,0,1000);
        TWO(soc,soc>100&&x[3]<70);
    }
    else if (ROLE("charger",2)) TWO(x[0],x[0]&&x[1]<900?10:0);
    else if (ROLE("thermal",2)) ONE(20+x[0]/10+x[1]);
    else if (ROLE("zone_fl",1)||ROLE("body",1)||ROLE("zone_fr",1)||
             ROLE("zone_rr",1)||ROLE("zone_rl",1)||ROLE("gateway",1)) ONE(x[0]);
    else if (ROLE("diagnostic",3)) ONE(3-x[0]-x[1]-x[2]);
    else if (ROLE("central",2)) ONE(x[0]&&!x[1]);
    else if (ROLE("infotainment",2)) ONE(x[0]?x[1]:0);
    else if (ROLE("cluster",4)||ROLE("telematics",3)||ROLE("observer",7)) {
        for (int i=0;i<n;++i) printf("%s%ld",i?" ":"",x[i]);
        putchar('\n');
    } else return 2;
    return ferror(stdout)?3:0;
}
