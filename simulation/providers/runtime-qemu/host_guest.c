/* SPDX-License-Identifier: MIT */
#include "grant_protocol.h"
#include <stdio.h>
#include <assert.h>
#include <string.h>
static int selftest(void) {
    struct zarc_qg_state s={0}; uint8_t in[ZARC_QG_PACKET]={0},out[ZARC_QG_PACKET];
    in[0]='G'; in[1]=1; assert(!zarc_qg_apply(&s,in,out) && out[0]=='E' && !s.time);
    in[0]='C'; assert(zarc_qg_apply(&s,in,out) && s.id==1);
    in[0]='G'; assert(zarc_qg_apply(&s,in,out) && s.time==1);
    assert(!zarc_qg_apply(&s,in,out) && s.time==1);
    memset(in,0,sizeof in); in[0]='M'; in[1]=1; in[5]=1; in[13]=1; in[21]=1; in[29]=1; in[33]=2;
    assert(!zarc_qg_apply(&s,in,out) && !s.seen);
    in[33]=1; in[37]=42; assert(zarc_qg_apply(&s,in,out) && s.seen);
    in[5]=2; assert(!zarc_qg_apply(&s,in,out) && s.epoch==1);
    memset(in,0,sizeof in); in[0]='O'; assert(zarc_qg_apply(&s,in,out) && out[37]==42);
    in[0]='S'; assert(zarc_qg_apply(&s,in,out) && s.stopped);
    assert(!zarc_qg_apply(&s,in,out)); return 0;
}
int main(int argc,char **argv) {
    if (argc==2 && !strcmp(argv[1],"selftest")) return selftest();
    struct zarc_qg_state s={0}; uint8_t in[ZARC_QG_PACKET],out[ZARC_QG_PACKET];
    int bad=argc==2 && !strcmp(argv[1],"bad");
    int hang=argc==2 && !strcmp(argv[1],"hang");
    if (fwrite(ZARC_QG_READY,1,4,stdout)!=4 || fflush(stdout)) return 1;
    while (fread(in,1,sizeof in,stdin)==sizeof in) {
        if (hang && in[0]=='G') { while (fgetc(stdin)!=EOF) {} return 1; }
        zarc_qg_apply(&s,in,out);
        if (bad && in[0]=='G') out[0]='E';
        if (fwrite(out,1,sizeof out,stdout)!=sizeof out || fflush(stdout)) return 1;
        if (s.stopped) return 0;
    }
    return 1;
}
