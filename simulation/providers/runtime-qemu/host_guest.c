/* SPDX-License-Identifier: Apache-2.0 */
#ifndef _DEFAULT_SOURCE
#define _DEFAULT_SOURCE
#endif
#include "grant_protocol.h"
#include <stdio.h>
#include "../../../src/runtime/core/tests/test_check.h"
#include <string.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <errno.h>
static int selftest(void) {
    struct zarc_qg_state s={0}; uint8_t in[ZARC_QG_PACKET]={0},out[ZARC_QG_PACKET];
    in[0]='G'; in[1]=1; ZARC_TEST_CHECK(!zarc_qg_apply(&s,in,out) && out[0]=='E' && !s.time);
    in[0]='C'; ZARC_TEST_CHECK(zarc_qg_apply(&s,in,out) && s.id==1);
    in[0]='G'; ZARC_TEST_CHECK(zarc_qg_apply(&s,in,out) && s.time==1);
    ZARC_TEST_CHECK(!zarc_qg_apply(&s,in,out) && s.time==1);
    memset(in,0,sizeof in); in[0]='M'; in[1]=1; in[5]=1; in[13]=1; in[21]=1; in[29]=1; in[33]=2;
    ZARC_TEST_CHECK(!zarc_qg_apply(&s,in,out) && !s.seen);
    in[33]=1; in[37]=42; ZARC_TEST_CHECK(zarc_qg_apply(&s,in,out) && s.seen);
    in[5]=2; ZARC_TEST_CHECK(!zarc_qg_apply(&s,in,out) && s.epoch==1);
    memset(in,0,sizeof in); in[0]='O'; ZARC_TEST_CHECK(zarc_qg_apply(&s,in,out) && out[37]==42);
    in[0]='S'; ZARC_TEST_CHECK(zarc_qg_apply(&s,in,out) && s.stopped);
    ZARC_TEST_CHECK(!zarc_qg_apply(&s,in,out)); return 0;
}
/* Test-only diagnostics. Keep stdout reserved for the guest protocol. */
/* Observe the allocator's real return value, even in an optimized test build. */
static void *(*volatile allocate_for_limit_test)(size_t) = malloc;
static int check_limit(int resource,const char *name,rlim_t expected,int check_hard) {
    struct rlimit limit;
    if (getrlimit(resource,&limit)) {
        fprintf(stderr,"host guest: cannot read %s limit: %s\n",name,strerror(errno));
        return 0;
    }
    if (limit.rlim_cur!=expected || (check_hard && limit.rlim_max!=limit.rlim_cur)) {
        fprintf(stderr,"host guest: %s limit differs from admitted test budget\n",name);
        return 0;
    }
    return 1;
}
int main(int argc,char **argv) {
    if (argc==2 && !strcmp(argv[1],"selftest")) return selftest();
    if (argc==2 && !strcmp(argv[1],"limits")) {
        if (!check_limit(RLIMIT_AS,"address space",64u*1024u*1024u,1) ||
            !check_limit(RLIMIT_STACK,"stack",1024u*1024u,0) ||
            !check_limit(RLIMIT_CPU,"CPU",2,0) ||
            !check_limit(RLIMIT_NOFILE,"file descriptors",32,0) ||
            !check_limit(RLIMIT_FSIZE,"file size",4096,0) ||
            !check_limit(RLIMIT_CORE,"core dump",0,0)) return 1;
        errno=0;
        void *allocation=allocate_for_limit_test(128u*1024u*1024u);
        if (allocation) {
            free(allocation);
            fputs("host guest: over-budget allocation was not refused\n",stderr);
            return 1;
        }
        if (errno!=ENOMEM) {
            fprintf(stderr,"host guest: allocation failed unexpectedly: %s\n",strerror(errno));
            return 1;
        }
        /* Probe the kernel's address-space limit without allocator policy. */
        const size_t size = 128u * 1024u * 1024u;
        errno=0;
        void *mapping = mmap(NULL, size, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (mapping != MAP_FAILED) {
            munmap(mapping, size);
            fputs("host guest: over-budget address mapping was not refused\n", stderr);
            return 1;
        }
        if (errno != ENOMEM) {
            perror("host guest: unexpected address mapping error");
            return 1;
        }
    }
    struct zarc_qg_state s={0}; uint8_t in[ZARC_QG_PACKET],out[ZARC_QG_PACKET];
    int bad=argc==2 && !strcmp(argv[1],"bad");
    int hang=argc==2 && !strcmp(argv[1],"hang");
    if (fwrite(ZARC_QG_READY,1,4,stdout)!=4 || fflush(stdout)) return 1;
    while (fread(in,1,sizeof in,stdin)==sizeof in) {
        if (argc==2 && !strcmp(argv[1],"cpu") && in[0]=='G') { volatile unsigned x=0; for (;;) ++x; }
        if (hang && in[0]=='G') { while (fgetc(stdin)!=EOF) {} return 1; }
        zarc_qg_apply(&s,in,out);
        if (bad && in[0]=='G') out[0]='E';
        if (fwrite(out,1,sizeof out,stdout)!=sizeof out || fflush(stdout)) return 1;
        if (s.stopped) return 0;
    }
    return 1;
}
