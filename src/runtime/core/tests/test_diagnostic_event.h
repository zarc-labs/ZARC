/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/diagnostic_event.h"
#include "zarc/diagnostic_history_codec.h"
struct diag_fixture { unsigned evidence, calls; bool retain; };
static bool diag_sink(void *ctx, uint16_t code, uint32_t now,
                      enum zarc_diag_quality q, bool enabled, bool storage, int32_t value)
{
    struct diag_fixture *f = ctx;
    (void)code; (void)now; (void)q; (void)enabled; (void)storage; (void)value;
    ++f->evidence;
    return f->retain;
}
static enum zarc_result diag_call(void *ctx)
{
    ++((struct diag_fixture *)ctx)->calls;
    return ZARC_OK;
}
static int diagnostic_event_test(void)
{
    const struct zarc_diag_policy p = {1, 2, 2, 2, 10, true};
    struct zarc_diag_event e = {0};
    struct diag_fixture f = {0, 0, true};
    const struct zarc_diag_dependency dep = {&e, &p};
    CHECK(zarc_diag_dispatch(true, &dep, 1, 0, diag_call, &f) == ZARC_DENIED);
    CHECK(zarc_diag_sample(&e,&p,1,ZARC_DIAG_FAIL,true,false,42,diag_sink,&f)==ZARC_OK);
    CHECK(e.status==ZARC_DIAG_PENDING && !e.occurrences);
    CHECK(zarc_diag_sample(&e,&p,2,ZARC_DIAG_FAIL,true,false,43,diag_sink,&f)==ZARC_OK);
    CHECK(e.status==ZARC_DIAG_CONFIRMED && e.occurrences==1 && !e.stored);
    CHECK(zarc_diag_sample(&e,&p,3,ZARC_DIAG_FAIL,true,true,44,diag_sink,&f)==ZARC_OK);
    CHECK(e.stored && e.frame==44 && e.occurrences==1);
    CHECK(zarc_diag_sample(&e,&p,4,ZARC_DIAG_FAIL,false,false,45,diag_sink,&f)==ZARC_OK);
    CHECK(e.measured==ZARC_DIAG_FAIL && e.status==ZARC_DIAG_UNQUALIFIED && e.stored);
    CHECK(zarc_diag_dispatch(true,&dep,1,4,diag_call,&f)==ZARC_DENIED && !f.calls);
    CHECK(zarc_diag_dispatch(true,NULL,0,4,diag_call,&f)==ZARC_OK && f.calls==1);
    CHECK(zarc_diag_sample(&e,&p,5,ZARC_DIAG_PASS,false,true,0,diag_sink,&f)==ZARC_OK);
    CHECK(e.measured==ZARC_DIAG_PASS && e.stored && !zarc_diag_available(&e,&p,5));
    CHECK(zarc_diag_sample(&e,&p,6,ZARC_DIAG_PASS,true,false,0,diag_sink,&f)==ZARC_OK);
    CHECK(zarc_diag_sample(&e,&p,7,ZARC_DIAG_PASS,true,false,0,diag_sink,&f)==ZARC_OK);
    CHECK(e.stored && zarc_diag_available(&e,&p,7));
    CHECK(zarc_diag_dispatch(false,&dep,1,7,diag_call,&f)==ZARC_DENIED);
    CHECK(zarc_diag_dispatch(true,&dep,1,7,diag_call,&f)==ZARC_OK && f.calls==2);
    CHECK(zarc_diag_dispatch(true,&dep,1,17,diag_call,&f)==ZARC_DENIED && f.calls==2);
    CHECK(zarc_diag_sample(&e,&p,8,ZARC_DIAG_PASS,true,true,0,diag_sink,&f)==ZARC_OK && e.stored);
    CHECK(zarc_diag_sample(&e,&p,9,ZARC_DIAG_PASS,true,true,0,diag_sink,&f)==ZARC_OK && !e.stored);
    CHECK(f.evidence==9);
    e.occurrences=UINT16_MAX;
    CHECK(zarc_diag_sample(&e,&p,10,ZARC_DIAG_FAIL,true,true,1,diag_sink,&f)==ZARC_OK);
    CHECK(zarc_diag_sample(&e,&p,11,ZARC_DIAG_FAIL,true,true,2,diag_sink,&f)==ZARC_OK);
    CHECK(e.saturated && e.occurrences==UINT16_MAX);
    f.retain=false;
    CHECK(zarc_diag_sample(&e,&p,12,ZARC_DIAG_PASS,true,true,0,diag_sink,&f)==ZARC_UNAVAILABLE);
    f.retain=true;
    CHECK(zarc_diag_sample(&e,&p,13,ZARC_DIAG_PASS,true,true,0,diag_sink,&f)==ZARC_UNAVAILABLE);
    CHECK(e.status==ZARC_DIAG_PASSED && !zarc_diag_available(&e,&p,13));
    CHECK(zarc_diag_sample(&e,&p,13,ZARC_DIAG_PASS,true,true,0,diag_sink,&f)==ZARC_INVALID);
    return 0;
}

struct diag_history_fixture {
    struct zarc_diag_history record;
    bool ok;
};
static bool diag_write_history(void *ctx, const struct zarc_diag_history *record)
{
    struct diag_history_fixture *f=ctx;
    if (!f->ok) return false;
    f->record=*record;
    return true;
}
static bool diag_read_history(void *ctx, struct zarc_diag_history *record)
{
    struct diag_history_fixture *f=ctx;
    if (!f->ok) return false;
    *record=f->record;
    return true;
}
static int diagnostic_history_test(void)
{
    const struct zarc_diag_policy p={12,1,1,2,10,true};
    struct zarc_diag_policy changed=p;
    changed.code=13;
    struct zarc_diag_event e={0}, restored={0}, bad={0}, unavailable={0};
    struct diag_fixture f={0,0,true};
    struct diag_history_fixture disk={.ok=true};
    uint32_t epoch=0;
    CHECK(zarc_diag_sample(&e,&p,1,ZARC_DIAG_FAIL,true,true,123,diag_sink,&f)==ZARC_OK);
    CHECK(zarc_diag_sample(&e,&changed,2,ZARC_DIAG_PASS,true,true,0,diag_sink,&f)==ZARC_CONFLICT);
    CHECK(f.evidence==1);
    CHECK(zarc_diag_save_history(&e,4,diag_write_history,&disk)==ZARC_OK);
    CHECK(e.frame_epoch==4);
    CHECK(zarc_diag_save_history(&e,5,diag_write_history,&disk)==ZARC_CONFLICT);
    CHECK(disk.record.frame_epoch==4 && e.frame_epoch==4);
    CHECK(zarc_diag_restore_history(&restored,&p,diag_read_history,&disk,&epoch)==ZARC_OK);
    CHECK(epoch==4 && restored.stored && restored.occurrences==1 && restored.frame==123);
    CHECK(restored.frame_epoch==4);
    CHECK(zarc_diag_save_history(&restored,5,diag_write_history,&disk)==ZARC_CONFLICT);
    CHECK(disk.record.frame_epoch==4);
    CHECK(restored.measured==ZARC_DIAG_UNKNOWN && !restored.seen);
    CHECK(!zarc_diag_available(&restored,&p,0));
    CHECK(zarc_diag_restore_history(&restored,&p,diag_read_history,&disk,&epoch)==ZARC_CONFLICT);
    CHECK(zarc_diag_restore_history(&bad,&changed,diag_read_history,&disk,&epoch)==ZARC_INCOMPATIBLE);
    CHECK(bad.evidence_failed);
    disk.ok=false;
    CHECK(zarc_diag_restore_history(&unavailable,&p,diag_read_history,&disk,&epoch)==ZARC_UNAVAILABLE);
    CHECK(unavailable.evidence_failed);
    CHECK(zarc_diag_sample(&restored,&p,0,ZARC_DIAG_PASS,true,true,0,diag_sink,&f)==ZARC_OK);
    CHECK(zarc_diag_available(&restored,&p,0) && !zarc_diag_available(&restored,&changed,0));
    CHECK(zarc_diag_save_history(&restored,epoch,diag_write_history,&disk)==ZARC_UNAVAILABLE);
    CHECK(!zarc_diag_available(&restored,&p,0));

    struct zarc_diag_event capture={0};
    uint32_t associated=0;
    disk.ok=true;
    CHECK(zarc_diag_sample_at_epoch(&capture,&p,7,&associated,1,ZARC_DIAG_FAIL,
          true,true,44,diag_sink,&f)==ZARC_OK);
    CHECK(capture.frame_epoch==7 && associated==7);
    associated=8;
    unsigned evidence=f.evidence;
    CHECK(zarc_diag_sample_at_epoch(&capture,&p,8,&associated,2,ZARC_DIAG_PASS,
          true,true,0,diag_sink,&f)==ZARC_CONFLICT);
    CHECK(capture.last_ms==1 && f.evidence==evidence);
    associated=7;
    CHECK(zarc_diag_sample_at_epoch(&capture,&p,8,&associated,2,ZARC_DIAG_PASS,
          true,true,0,diag_sink,&f)==ZARC_OK);
    CHECK(capture.frame_epoch==7 && associated==7);
    CHECK(zarc_diag_sample_at_epoch(&capture,&p,8,&associated,3,ZARC_DIAG_PASS,
          true,true,0,diag_sink,&f)==ZARC_OK);
    CHECK(!capture.stored && !capture.frame_epoch && !associated);
    CHECK(zarc_diag_sample_at_epoch(&capture,&p,8,&associated,4,ZARC_DIAG_FAIL,
          true,true,55,diag_sink,&f)==ZARC_OK);
    CHECK(capture.frame_epoch==8 && associated==8 && capture.frame==55);

    f.retain=false;
    CHECK(zarc_diag_sample(&capture,&p,5,ZARC_DIAG_PASS,true,false,0,diag_sink,&f)==ZARC_UNAVAILABLE);
    f.retain=true;
    CHECK(zarc_diag_save_history(&capture,8,diag_write_history,&disk)==ZARC_OK);
    CHECK(disk.record.version==ZARC_DIAG_HISTORY_VERSION && disk.record.incomplete);
    struct zarc_diag_event incomplete={0};
    CHECK(zarc_diag_restore_history(&incomplete,&p,diag_read_history,&disk,&epoch)==ZARC_OK);
    CHECK(incomplete.evidence_failed && incomplete.stored && epoch==8 && !incomplete.seen);
    CHECK(zarc_diag_sample(&incomplete,&p,1,ZARC_DIAG_PASS,true,false,0,diag_sink,&f)==ZARC_UNAVAILABLE);
    CHECK(!zarc_diag_available(&incomplete,&p,1));
    disk.record.version=ZARC_DIAG_HISTORY_VERSION_LEGACY;
    disk.record.incomplete=false;
    struct zarc_diag_event legacy={0};
    CHECK(zarc_diag_restore_history(&legacy,&p,diag_read_history,&disk,&epoch)==ZARC_OK);
    CHECK(legacy.evidence_failed && legacy.stored && epoch==8);
    CHECK(zarc_diag_sample(&legacy,&p,1,ZARC_DIAG_PASS,true,false,0,diag_sink,&f)==ZARC_UNAVAILABLE);
    CHECK(!zarc_diag_available(&legacy,&p,1));
    return 0;
}
static int diagnostic_transition_matrix_test(void)
{
    /* Every previous/next enable-storage pair, both occurrence policies,
     * and all three measured qualities. Existing evidence must be retained
     * independently from storage, including disabled transitions. */
    for (unsigned count=0;count<2;++count)
        for (unsigned before=0;before<4;++before)
            for (unsigned after=0;after<4;++after)
                for (unsigned q=0;q<3;++q) {
                    const struct zarc_diag_policy p={1,1,1,3,10,count!=0};
                    struct zarc_diag_event e={0};
                    struct diag_fixture f={0,0,true};
                    CHECK(zarc_diag_sample(&e,&p,1,ZARC_DIAG_FAIL,true,true,99,diag_sink,&f)==ZARC_OK);
                    CHECK(zarc_diag_sample(&e,&p,2,ZARC_DIAG_UNKNOWN,(before&2)!=0,(before&1)!=0,
                                           0,diag_sink,&f)==ZARC_OK);
                    CHECK(zarc_diag_sample(&e,&p,3,(enum zarc_diag_quality)q,(after&2)!=0,
                                           (after&1)!=0,17,diag_sink,&f)==ZARC_OK);
                    CHECK(e.measured==(enum zarc_diag_quality)q && e.stored && f.evidence==3);
                    CHECK(e.enabled==((after&2)!=0) && e.storage==((after&1)!=0));
                    CHECK(zarc_diag_available(&e,&p,3)==((after&2)!=0 && q==ZARC_DIAG_PASS));
                    if (!(after&2) || q==ZARC_DIAG_UNKNOWN)
                        CHECK(e.status==ZARC_DIAG_UNQUALIFIED);
                    if ((after&2) && q==ZARC_DIAG_FAIL) {
                        CHECK(e.status==ZARC_DIAG_CONFIRMED);
                        CHECK(e.occurrences==((count || (after&1))?2:1));
                        CHECK(e.frame==((after&1)?17:99));
                    } else CHECK(e.occurrences==1 && e.frame==99);
                }
    /* Direct qualified-to-qualified transitions without an UNKNOWN reset. */
    const struct zarc_diag_policy direct={1,1,1,3,10,true};
    for (unsigned before=ZARC_DIAG_PASS;before<=ZARC_DIAG_FAIL;++before)
        for (unsigned after=ZARC_DIAG_PASS;after<=ZARC_DIAG_FAIL;++after) {
            struct zarc_diag_event e={0};
            struct diag_fixture f={0,0,true};
            CHECK(zarc_diag_sample(&e,&direct,1,(enum zarc_diag_quality)before,true,true,11,diag_sink,&f)==ZARC_OK);
            CHECK(zarc_diag_sample(&e,&direct,2,(enum zarc_diag_quality)after,true,true,22,diag_sink,&f)==ZARC_OK);
            CHECK(e.status==(after==ZARC_DIAG_PASS?ZARC_DIAG_PASSED:ZARC_DIAG_CONFIRMED));
            CHECK(e.occurrences==(before==ZARC_DIAG_FAIL || after==ZARC_DIAG_FAIL?1:0));
            CHECK(e.stored==(before==ZARC_DIAG_FAIL || after==ZARC_DIAG_FAIL));
            if (e.stored) CHECK(e.frame==(before==ZARC_DIAG_FAIL?11:22));
            CHECK(f.evidence==2);
        }
    return 0;
}

static int diagnostic_history_codec_test(void)
{
    const struct zarc_diag_policy policy={41,2,3,4,100,true};
    struct zarc_diag_history h={.version=1,.frame_epoch=3,.frame_ms=42,
        .policy=policy,.occurrences=UINT16_MAX,.frame=INT32_MIN,.stored=true,.saturated=true};
    const uint8_t golden[ZARC_DIAG_HISTORY_BYTES]={
        'Z','D','H','R',7,0,0,0,1,0,0,0,3,0,0,0,42,0,0,0,100,0,0,0,
        41,0,2,0,3,0,4,0,255,255,7,0,0,0,0,128};
    uint8_t bytes[ZARC_DIAG_HISTORY_BYTES];
    struct zarc_diag_history out={0};
    CHECK(zarc_diag_history_encode(&h,&policy,7,bytes,sizeof bytes)==ZARC_OK);
    for (size_t i=0;i<sizeof bytes;++i) CHECK(bytes[i]==golden[i]);
    CHECK(zarc_diag_history_decode(bytes,sizeof bytes,7,&policy,&out)==ZARC_OK);
    CHECK(out.frame==INT32_MIN && out.occurrences==UINT16_MAX && out.frame_epoch==3 &&
          out.frame_ms==42 && out.stored && out.saturated);
    CHECK(zarc_diag_history_decode(bytes,sizeof bytes-1,7,&policy,&out)==ZARC_INVALID);
    CHECK(zarc_diag_history_decode(bytes,sizeof bytes,8,&policy,&out)==ZARC_INCOMPATIBLE);
    struct zarc_diag_policy other=policy; other.fail_samples=3;
    CHECK(zarc_diag_history_decode(bytes,sizeof bytes,7,&other,&out)==ZARC_INCOMPATIBLE);
    /* Encoding against a policy the record does not carry is refused, as decode is. */
    CHECK(zarc_diag_history_encode(&h,&other,7,bytes,sizeof bytes)==ZARC_INVALID);
    bytes[35]=1;
    CHECK(zarc_diag_history_decode(bytes,sizeof bytes,7,&policy,&out)==ZARC_INCOMPATIBLE);
    bytes[35]=0; bytes[34]|=0x80u;
    CHECK(zarc_diag_history_decode(bytes,sizeof bytes,7,&policy,&out)==ZARC_INCOMPATIBLE);
    CHECK(out.frame==INT32_MIN && out.frame_epoch==3);
    h.frame=INT32_MAX;
    CHECK(zarc_diag_history_encode(&h,&policy,7,bytes,sizeof bytes)==ZARC_OK);
    CHECK(zarc_diag_history_decode(bytes,sizeof bytes,7,&policy,&out)==ZARC_OK && out.frame==INT32_MAX);
    h=(struct zarc_diag_history){.version=1,.policy=policy};
    CHECK(zarc_diag_history_encode(&h,&policy,7,bytes,sizeof bytes)==ZARC_OK);
    CHECK(zarc_diag_history_decode(bytes,sizeof bytes,7,&policy,&out)==ZARC_OK && !out.stored && !out.occurrences);
    bytes[34]|=8u;
    CHECK(zarc_diag_history_decode(bytes,sizeof bytes,7,&policy,&out)==ZARC_INCOMPATIBLE);
    h.incomplete=true;
    CHECK(zarc_diag_history_encode(&h,&policy,7,bytes,sizeof bytes)==ZARC_INVALID);
    h.version=ZARC_DIAG_HISTORY_VERSION;
    CHECK(zarc_diag_history_encode(&h,&policy,7,bytes,sizeof bytes)==ZARC_OK);
    CHECK(bytes[8]==2 && (bytes[34]&8u));
    CHECK(zarc_diag_history_decode(bytes,sizeof bytes,7,&policy,&out)==ZARC_OK && out.incomplete && out.version==2);
    h.incomplete=false;
    CHECK(zarc_diag_history_encode(&h,&policy,7,bytes,sizeof bytes)==ZARC_OK);
    CHECK(zarc_diag_history_decode(bytes,sizeof bytes,7,&policy,&out)==ZARC_OK && !out.incomplete);
    bytes[34]|=0x10u;
    CHECK(zarc_diag_history_decode(bytes,sizeof bytes,7,&policy,&out)==ZARC_INCOMPATIBLE);
    bytes[34]&=0x0fu; bytes[8]=3;
    CHECK(zarc_diag_history_decode(bytes,sizeof bytes,7,&policy,&out)==ZARC_INCOMPATIBLE);
    CHECK(out.version==2 && !out.incomplete);
    return 0;
}
