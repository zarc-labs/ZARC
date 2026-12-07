/* SPDX-License-Identifier: MIT */
/* Portable, bounded fixture calculations; no vehicle I/O. */
#include "reference_vectors.h"

static int clip(int v, int lo, int hi) { return v < lo ? lo : v > hi ? hi : v; }

static int step(unsigned role, const int *x, int *y) {
    switch (role) {
    case 0: y[0]=x[1]?x[0]:0; y[1]=x[1]; return 2;
    case 1: y[0]=x[0]*4; y[1]=x[0]>0; return 2;
    case 2: { int m=x[1]>2000?15:30; y[0]=clip(x[0],-m,m); return 1; }
    case 3: y[0]=!x[0]?0:x[1]?500:4000; return 1;
    case 4: {
        int ready=x[0]&&x[2]&&!x[3], target=x[4]<x[5]?x[4]:x[5];
        y[0]=ready; y[1]=ready&&!x[6]?clip((target-x[1])/10,0,200):0; return 2;
    }
    case 5: { int load=x[3]?0:x[1]; y[0]=clip(x[0]+load-x[2],0,4000); y[1]=load; return 2; }
    case 6: { int soc=clip(x[0]+x[1]-x[2]/50,0,1000); y[0]=soc; y[1]=soc>100&&x[3]<70; return 2; }
    case 7: y[0]=x[0]; y[1]=x[0]&&x[1]<900?10:0; return 2;
    case 8: y[0]=20+x[0]/10+x[1]; return 1;
    case 9: case 10: case 11: case 12: case 13: case 14: y[0]=x[0]; return 1;
    case 15: y[0]=3-x[0]-x[1]-x[2]; return 1;
    case 16: y[0]=x[0]&&!x[1]; return 1;
    case 17: y[0]=x[0]?x[1]:0; return 1;
    case 18: case 19: case 20: {
        int n=role==18?4:role==19?3:7;
        for (int i=0;i<n;++i) y[i]=x[i];
        return n;
    }
    default: return 0;
    }
}

/* The volatile result is inspectable in an emulator. 1 = match, 2 = mismatch. */
volatile unsigned zarc_vector_result;
volatile unsigned zarc_vectors_checked;

int zarc_verify_vectors(void) {
    zarc_vector_result=0;
    zarc_vectors_checked=0;
    for (unsigned i=0;i<ZARC_VECTOR_COUNT;++i) {
        int actual[7];
        const struct vector *v=&vectors[i];
        int n=step(v->role,v->input,actual);
        if (n!=v->count) { zarc_vector_result=2; return 1; }
        for (int j=0;j<n;++j) if (actual[j]!=v->expected[j]) {
            zarc_vector_result=2; return 1;
        }
        ++zarc_vectors_checked;
    }
    zarc_vector_result=1;
    return 0;
}

#ifdef ZARC_HOST
int main(void) { return zarc_verify_vectors(); }
#else
/* No device access; remain stopped at the explicit result variables. */
void target_main(void) {
    (void)zarc_verify_vectors();
    for (;;) { __asm__ volatile ("" ::: "memory"); }
}
#endif
