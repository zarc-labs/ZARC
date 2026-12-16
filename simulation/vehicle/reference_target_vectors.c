/* SPDX-License-Identifier: Apache-2.0 */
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
/* The optional QEMU fixture uses only WRITE0 and EXIT_EXTENDED semihosting. */
#ifdef ZARC_QEMU
static void semihost(unsigned op, const void *arg) {
#if defined(__arm__)
    register unsigned operation __asm__("r0") = op;
    register const void *parameter __asm__("r1") = arg;
    __asm__ volatile ("bkpt 0xab" : "+r"(operation) : "r"(parameter) : "memory");
#elif defined(__riscv)
    register unsigned operation __asm__("a0") = op;
    register const void *parameter __asm__("a1") = arg;
    __asm__ volatile (".balign 16\n\tslli x0,x0,0x1f\n\tebreak\n\tsrai x0,x0,7"
                      : "+r"(operation) : "r"(parameter) : "memory");
#else
#error Unsupported semihost target
#endif
}
#endif
/* Decimal output follows the generated inventory, not a duplicated count. */
#ifdef ZARC_QEMU
static void print_vector_count(unsigned count) {
    char digits[sizeof(unsigned)*3u+2u];
    unsigned i=sizeof digits;
    digits[--i]='\0'; digits[--i]='\n';
    do { digits[--i]=(char)('0'+count%10u); count/=10u; } while(count);
    semihost(4,&digits[i]);
}
#endif
void target_main(void) {
    int result = zarc_verify_vectors();
#ifdef ZARC_QEMU
    unsigned status[2] = {0x20026, 1};
    if (!result && zarc_vector_result == 1 && zarc_vectors_checked == ZARC_VECTOR_COUNT) {
        semihost(4, "ZARC TARGET VECTOR MATCH ");
        print_vector_count(zarc_vectors_checked);
        status[1] = 0;
    } else {
        semihost(4, "ZARC TARGET VECTOR MISMATCH\n");
    }
    semihost(0x20, status);
#else
    (void)result;
#endif
    for (;;) { __asm__ volatile ("" ::: "memory"); }
}
#endif
