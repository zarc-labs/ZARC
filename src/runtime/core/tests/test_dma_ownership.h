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
static int dma_registry_test(void)
{
    _Alignas(32) uint8_t bytes[96]={0};
    struct zarc_dma_owner a={0},b={0},overlap={0};
    struct dma_fixture fa={.expected=bytes},fb={.expected=bytes+32},fc={.expected=bytes};
    struct zarc_dma_registry registry={0};
    uint32_t first=0,second=0;
    CHECK(zarc_dma_init(&a,bytes,32,32,&fa,dma_prepare,dma_finish)==ZARC_OK);
    CHECK(zarc_dma_init(&b,bytes+32,32,32,&fb,dma_prepare,dma_finish)==ZARC_OK);
    CHECK(zarc_dma_init(&overlap,bytes,64,32,&fc,dma_prepare,dma_finish)==ZARC_OK);
    CHECK(zarc_dma_register(&registry,1,10,&a)==ZARC_OK);
    CHECK(zarc_dma_registry_begin(&registry,10,1,ZARC_DMA_TO_DEVICE,&first)==ZARC_DENIED);
    CHECK(zarc_dma_register(&registry,1,11,&b)==ZARC_CONFLICT);
    CHECK(zarc_dma_register(&registry,2,11,&overlap)==ZARC_CONFLICT);
    CHECK(zarc_dma_register(&registry,2,11,&b)==ZARC_OK);
    CHECK(zarc_dma_seal(&registry)==ZARC_OK);
    CHECK(zarc_dma_register(&registry,3,12,&overlap)==ZARC_CONFLICT);
    CHECK(zarc_dma_registry_begin(&registry,11,1,ZARC_DMA_TO_DEVICE,&first)==ZARC_DENIED && !fa.before);
    CHECK(zarc_dma_registry_begin(&registry,10,1,ZARC_DMA_TO_DEVICE,&first)==ZARC_OK);
    CHECK(zarc_dma_registry_begin(&registry,11,2,ZARC_DMA_FROM_DEVICE,&second)==ZARC_OK);
    CHECK(zarc_dma_registry_complete(&registry,11,1,first)==ZARC_DENIED && !fa.after);
    CHECK(zarc_dma_registry_cancel(&registry,10,1,first)==ZARC_OK);
    CHECK(zarc_dma_registry_complete(&registry,10,1,first)==ZARC_OK);
    CHECK(zarc_dma_cpu_owned(&a) && !zarc_dma_cpu_owned(&b));
    CHECK(zarc_dma_registry_complete(&registry,11,2,second)==ZARC_OK);
    CHECK(zarc_dma_cpu_owned(&b) && fa.after==1 && fb.after==1);
    return 0;
}
static int dma_capacity_test(void)
{
    _Alignas(32) uint8_t region[32u*ZARC_MAX_RESOURCES]={0};
    _Alignas(32) uint8_t spare[32]={0};
    struct zarc_dma_owner owners[ZARC_MAX_RESOURCES]={0}, extra={0}, exhausted={0};
    struct dma_fixture f={.expected=region};
    struct zarc_dma_registry registry={0};
    uint32_t token=0;
    for (uint32_t i=0;i<ZARC_MAX_RESOURCES;++i)
        CHECK(zarc_dma_init(&owners[i],region+32u*i,32,32,&f,dma_prepare,dma_finish)==ZARC_OK);
    CHECK(zarc_dma_init(&extra,spare,32,32,&f,dma_prepare,dma_finish)==ZARC_OK);
    for (uint32_t i=0;i<ZARC_MAX_RESOURCES;++i)
        CHECK(zarc_dma_register(&registry,i+1u,100u+i,&owners[i])==ZARC_OK);
    /* The maximum supported population is accepted and the next binding is
     * refused as full rather than silently reused. */
    CHECK(registry.count==ZARC_MAX_RESOURCES);
    CHECK(zarc_dma_register(&registry,ZARC_MAX_RESOURCES+1u,999u,&extra)==ZARC_FULL);
    CHECK(registry.count==ZARC_MAX_RESOURCES);
    /* Generation exhaustion is a distinct permanent result, not a conflict. */
    CHECK(zarc_dma_init(&exhausted,spare,32,32,&f,dma_prepare,dma_finish)==ZARC_OK);
    exhausted.generation=UINT32_MAX;
    CHECK(zarc_dma_begin(&exhausted,ZARC_DMA_TO_DEVICE,&token)==ZARC_FULL);
    CHECK(token==0 && zarc_dma_cpu_owned(&exhausted) && f.before==0);
    return 0;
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
    o.generation=UINT32_MAX;
    unsigned before=f.before;
    CHECK(zarc_dma_begin(&o,ZARC_DMA_TO_DEVICE,&second)==ZARC_FULL && f.before==before);
    CHECK(dma_registry_test()==0);
    CHECK(dma_capacity_test()==0);
    return 0;
}
#endif
