/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_CAMERA_LINK_H
#define ZARC_CAMERA_LINK_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
enum result { OK, BAD, ORDER, UNLOCKED, FULL, EMPTY, TIMEOUT };
enum { WIDTH=8, HEIGHT=4, PIXELS=32, ROW_BYTES=24, CAP=2 };
struct packet { uint8_t vc, type; uint16_t field; uint8_t data[ROW_BYTES]; size_t length; };
struct camera { uint8_t vc, rows; bool open, valid; uint16_t frame; uint8_t work[PIXELS], image[PIXELS]; };
static inline void abort_frame(struct camera *c) { c->open=false; c->rows=0; c->valid=false; }
/* At the decoded packet boundary: header integrity verified by upstream receiver. */
static inline enum result camera_rx(struct camera *c,const struct packet *p)
{
    if(p->vc!=c->vc)return BAD;
    if(p->type==0 && p->length==0){ if(c->open){abort_frame(c);return ORDER;} c->open=true;c->rows=0;c->frame=p->field;c->valid=false;return OK; }
    if(!c->open)return ORDER;
    if(p->type==0x2a && p->field==WIDTH && p->length==WIDTH && c->rows<HEIGHT){memcpy(c->work+c->rows*WIDTH,p->data,WIDTH);c->rows++;return OK;}
    if(p->type==1 && p->length==0 && p->field==c->frame && c->rows==HEIGHT){memcpy(c->image,c->work,PIXELS);c->open=false;c->valid=true;return OK;}
    abort_frame(c);return BAD;
}
struct display { uint8_t vc, rows; bool open, valid; uint8_t work[HEIGHT*ROW_BYTES], image[HEIGHT*ROW_BYTES]; };
static inline enum result display_rx(struct display *d,const struct packet *p)
{
    if(p->vc!=d->vc)return BAD;
    if(p->type==1 && p->length==0){if(d->open){d->rows=0;d->open=false;d->valid=false;return ORDER;}d->rows=0;d->open=true;d->valid=false;return OK;}
    if(d->open && p->type==0x3e && p->length==ROW_BYTES && p->field==ROW_BYTES && d->rows<HEIGHT){memcpy(d->work+d->rows*ROW_BYTES,p->data,ROW_BYTES);d->rows++;return OK;}
    if(d->open && p->type==0x11 && p->length==0 && d->rows==HEIGHT){memcpy(d->image,d->work,sizeof d->image);d->valid=true;d->open=false;d->rows=HEIGHT+1;return OK;}
    d->valid=false;d->open=false;d->rows=HEIGHT+1;return ORDER;
}
/* Private transport, not a standardized serializer or PHY. */
/* lost counts loss episodes; discarded counts queued packets cleared by
 * loss or explicit relock. Saturation is separately observable. */
struct link { bool locked, discarded_saturated; unsigned count,head; uint32_t last, now, lost, discarded; struct packet q[CAP]; };
static inline void link_discard(struct link *l){
    if(l->count>UINT32_MAX-l->discarded){l->discarded=UINT32_MAX;l->discarded_saturated=true;}
    else l->discarded+=l->count;
    l->head=l->count=0;
}
static inline void link_loss(struct link *l){l->locked=false;link_discard(l);if(l->lost!=UINT32_MAX)l->lost++;}
static inline void link_lock(struct link *l){link_discard(l);l->locked=true;l->last=l->now;}
static inline enum result link_advance(struct link *l,uint32_t now){if(now<l->now)return ORDER;l->now=now;if(l->locked&&now-l->last>10){link_loss(l);return TIMEOUT;}return OK;}
static inline enum result link_send(struct link *l,const struct packet *p,bool integrity_ok){if(!l->locked)return UNLOCKED;if(!integrity_ok||p->length>ROW_BYTES){link_loss(l);return BAD;}if(l->count==CAP){link_loss(l);return FULL;}l->q[(l->head+l->count)%CAP]=*p;l->count++;l->last=l->now;return OK;}
static inline enum result link_read(struct link *l,struct packet *p){if(!l->locked)return UNLOCKED;if(!l->count)return EMPTY;*p=l->q[l->head];l->head=(l->head+1)%CAP;l->count--;return OK;}
#endif
