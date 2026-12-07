/* SPDX-License-Identifier: MIT */
#ifndef ZARC_DMA_OWNERSHIP_TEST_H
#define ZARC_DMA_OWNERSHIP_TEST_H
#include "zarc/dma_ownership.h"
struct dma_fixture {
    unsigned before,after;
    bool fail_prepare,fail_finish;
    void *expected;
    struct zarc_dma_owner *reenter;
    enum zarc_result reenter_result;
};
static enum zarc_result dma_prepare(void *p,void *buffer,size_t size,enum zarc_dma_direction d)
{
    struct dma_fixture *f=p; ++f->before;
    if (f->reenter) f->reenter_result=zarc_dma_complete(f->reenter,f->reenter->generation);
    if (f->fail_prepare || buffer!=f->expected || size!=32 || d>ZARC_DMA_FROM_DEVICE)
        return ZARC_INVALID;
    return ZARC_OK;
}
static enum zarc_result dma_finish(void *p,void *buffer,size_t size,enum zarc_dma_direction d)
{
    struct dma_fixture *f=p; ++f->after;
    if (f->fail_finish || buffer!=f->expected || size!=32 || d>ZARC_DMA_FROM_DEVICE)
        return ZARC_INVALID;
    return ZARC_OK;
}
static int dma_ownership_test(void)
{
    _Alignas(32) uint8_t bytes[64]={0};
    struct zarc_dma_owner o={0}, fail={0}, after={0};
    struct dma_fixture f={.expected=bytes};
    uint32_t token=99, second=0;
    CHECK(zarc_dma_init(&o,bytes+1,32,32,&f,dma_prepare,dma_finish)==ZARC_INVALID);
    CHECK(zarc_dma_init(&o,bytes,31,32,&f,dma_prepare,dma_finish)==ZARC_INVALID);
    CHECK(zarc_dma_init(&o,bytes,32,3,&f,dma_prepare,dma_finish)==ZARC_INVALID);
    CHECK(zarc_dma_init(&o,bytes,32,32,&f,dma_prepare,dma_finish)==ZARC_OK);
    CHECK(zarc_dma_cpu_owned(&o));
    CHECK(zarc_dma_begin(&o,ZARC_DMA_TO_DEVICE,&token)==ZARC_OK && token==1);
    CHECK(!zarc_dma_cpu_owned(&o) && f.before==1 && f.after==0);
    CHECK(zarc_dma_begin(&o,ZARC_DMA_TO_DEVICE,&second)==ZARC_CONFLICT);
    CHECK(zarc_dma_cancel(&o,token)==ZARC_OK && !zarc_dma_cpu_owned(&o));
    CHECK(zarc_dma_cancel(&o,token)==ZARC_OK && f.after==0);
    CHECK(zarc_dma_complete(&o,token)==ZARC_OK && zarc_dma_cpu_owned(&o) && f.after==1);
    f.reenter=&o;
    CHECK(zarc_dma_begin(&o,ZARC_DMA_FROM_DEVICE,&second)==ZARC_OK && second==2);
    CHECK(f.reenter_result==ZARC_CONFLICT && f.after==1);
    f.reenter=NULL;
    CHECK(zarc_dma_complete(&o,token)==ZARC_UNKNOWN && !zarc_dma_cpu_owned(&o));
    CHECK(zarc_dma_complete(&o,second)==ZARC_OK && f.after==2);
    CHECK(zarc_dma_init(&fail,bytes,32,32,&f,dma_prepare,dma_finish)==ZARC_OK);
    f.fail_prepare=true;
    CHECK(zarc_dma_begin(&fail,ZARC_DMA_TO_DEVICE,&second)==ZARC_UNAVAILABLE);
    CHECK(!zarc_dma_cpu_owned(&fail) && fail.state==ZARC_DMA_FAULT && second==2);
    f.fail_prepare=false;
    CHECK(zarc_dma_init(&after,bytes,32,32,&f,dma_prepare,dma_finish)==ZARC_OK);
    CHECK(zarc_dma_begin(&after,ZARC_DMA_FROM_DEVICE,&second)==ZARC_OK);
    f.fail_finish=true;
    CHECK(zarc_dma_complete(&after,second)==ZARC_UNAVAILABLE && !zarc_dma_cpu_owned(&after));
    CHECK(zarc_dma_begin(&after,ZARC_DMA_FROM_DEVICE,&second)==ZARC_CONFLICT);
    return 0;
}
#endif
