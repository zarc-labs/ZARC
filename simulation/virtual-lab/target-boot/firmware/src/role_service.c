/* SPDX-License-Identifier: Apache-2.0 */
#include "role_service.h"
#include <stddef.h>

bool vhl_init(struct vhl_service *s, enum vhl_role role)
{
    if (s == NULL || (role != VHL_BODY && role != VHL_POWER &&
                      role != VHL_SAFETY_OBSERVER))
        return false;
    *s = (struct vhl_service){.role=role, .initialized=true};
    return true;
}

bool vhl_step(struct vhl_service *s, const struct vhl_sample *x,
              struct vhl_status *status)
{
    if (s == NULL || x == NULL || status == NULL || !s->initialized)
        return false;
    /* Invalid/stale observations latch a local hold. Sequence wrap is
     * rejected; a new explicit service initialization is necessary. */
    if (!x->sequence || x->sequence <= s->sequence) {
        s->armed = false;
        /* The rejected sample still carries an observed request, so it is
         * published. Eligibility is an explicit hold decision (nothing is
         * admitted while held), never a defaulted zero presented as a fact. */
        *status = (struct vhl_status){.sequence=s->sequence,
            .mode=s->role == VHL_SAFETY_OBSERVER ? VHL_DEGRADED : VHL_HOLD,
                                      .requested=x->request, .eligible=false};
        return false;
    }
    s->sequence = x->sequence;
    const bool known_supply = x->supply_mv >= 10500u && x->supply_mv <= 16000u;
    if (!x->valid || x->maintenance || !known_supply)
        s->armed = false;
    else if (!x->request)
        s->armed = true;
    const bool usable = s->armed && x->valid && !x->maintenance && known_supply;
    *status = (struct vhl_status){
        .sequence=x->sequence,
        .mode=usable ? VHL_READY : VHL_HOLD,
        .requested=x->request,
        .eligible=usable && x->request && s->role != VHL_SAFETY_OBSERVER
    };
    /* The R5 candidate is strictly an observer: never publishes an
     * output request. Its status indicates availability of observations. */
    if (s->role == VHL_SAFETY_OBSERVER && !usable)
        status->mode = VHL_DEGRADED;
    return true;
}
