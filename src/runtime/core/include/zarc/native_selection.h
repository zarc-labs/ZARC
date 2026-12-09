/* SPDX-License-Identifier: MIT */
#ifndef ZARC_NATIVE_SELECTION_H
#define ZARC_NATIVE_SELECTION_H
#include "zarc/native_app.h"
#include <string.h>

/* Candidate bounded native composition. Inventory indices are independent of
 * runtime registration order. Caller supplies trusted target capabilities,
 * execution mode and allocations; these are not measured timing evidence.
 * A selection admits a complete inventory: the descriptor fields of disabled
 * entries are validated with the same rules as selected entries, while
 * dependency, capability, placement and allocation checks apply only to
 * selected entries. Neither check set is measured target qualification. */
struct zarc_native_selection_entry {
    struct zarc_native_descriptor descriptor;
    uint32_t required_features, forbidden_features, allowed_modes;
    struct zarc_native_allocation allocation;
    bool selected, allocation_declared;
};
/* Complete descriptor field validation shared by registration and selection.
 * A disabled entry must still describe a well-formed service. */
static inline bool zarc_native_descriptor_admissible(const struct zarc_native_descriptor *d)
{
    if (!d || !d->id || !d->deadline_ms || d->dependency_count>=ZARC_MAX_SERVICES ||
        !d->start || !d->stop || !d->pause || !d->resume || !d->event) return false;
    struct zarc_native_observation probe={.version=1,.epoch=1};
    memcpy(probe.producer,d->producer,sizeof probe.producer);
    return zarc_native_observation_validate(&probe)==ZARC_OK;
}
static inline bool zarc_native_allocation_add(struct zarc_native_allocation *sum,
    const struct zarc_native_allocation *a,const struct zarc_native_allocation *budget)
{
    if (!sum || !a || !budget || sum->ram_bytes>budget->ram_bytes ||
        sum->flash_bytes>budget->flash_bytes || sum->cpu_permille>budget->cpu_permille ||
        a->ram_bytes>budget->ram_bytes-sum->ram_bytes ||
        a->flash_bytes>budget->flash_bytes-sum->flash_bytes ||
        a->cpu_permille>budget->cpu_permille-sum->cpu_permille) return false;
    sum->ram_bytes+=a->ram_bytes;
    sum->flash_bytes+=a->flash_bytes;
    sum->cpu_permille+=a->cpu_permille;
    return true;
}
/* Resolve every declared dependency, reject cycles even in disabled entries,
 * reject missing mandatory selections and selected resource conflicts.
 * Composition is transactional: neither runtime nor totals changes on error.
 * Only legal on an initialized, empty runtime before lifecycle start.
 * Allocations are declared estimates, not measured/approved consumption.
 * A zero allocation is allowed only under the external product policy;
 * disabled descriptors are inventory/dependency-checked, not registered.
 * Reserve stack for the full temporary runtime candidate in addition to
 * admitted steady-state service budgets. */
 * The admitted target, aggregate allocation (with the weakest evidence basis
 * of its contributions), placement decision and transient stack requirement
 * are retained on the runtime for later reporting.
 * Only legal on an initialized, empty runtime before lifecycle start. */
static inline enum zarc_result zarc_native_select(
    struct zarc_native_app *runtime,const struct zarc_native_selection_target *target,
    const struct zarc_native_selection_entry *entries,size_t count,
    const struct zarc_native_route *routes,size_t route_count,
    struct zarc_native_allocation *totals)
{
    if (!runtime || !target || !entries || !totals || !count ||
        count>ZARC_MAX_SERVICES || route_count>ZARC_NATIVE_ROUTES ||
        (route_count && !routes) || !target->mode ||
        (target->mode&(target->mode-1u)) || (target->mode&~target->known_modes) ||
        (target->available_features&~target->known_features) ||
        target->budget.cpu_permille>1000u ||
        target->budget.basis>ZARC_ALLOCATION_APPROVED) return ZARC_INVALID;
    if (!runtime->capacity || runtime->count || runtime->route_count ||
        runtime->logical.admitted || runtime->busy || runtime->running ||
        runtime->faulted || runtime->started) return ZARC_CONFLICT;
    uint16_t selected=0,done=0,dependencies[ZARC_MAX_SERVICES]={0};
    struct zarc_native_allocation sum={.basis=ZARC_ALLOCATION_DECLARED};
    bool basis_first=true,basis_mixed=false;
    for (size_t i=0;i<count;++i) {
        const struct zarc_native_selection_entry *e=&entries[i];
        if (!zarc_native_descriptor_admissible(&e->descriptor)) return ZARC_INVALID;
        if (e->descriptor.abi!=ZARC_NATIVE_APP_ABI) return ZARC_INCOMPATIBLE;
        if (!e->allowed_modes || (e->allowed_modes&~target->known_modes) ||
            ((e->required_features|e->forbidden_features)&~target->known_features) ||
            (e->required_features&e->forbidden_features) ||
            e->allocation.basis>ZARC_ALLOCATION_APPROVED) return ZARC_INVALID;
        for (size_t j=0;j<i;++j)
            if (entries[j].descriptor.id==e->descriptor.id) return ZARC_CONFLICT;
        for (uint8_t d=0;d<e->descriptor.dependency_count;++d) {
            uint32_t id=e->descriptor.dependencies[d];
            size_t j=0;
            while (j<count && entries[j].descriptor.id!=id) ++j;
            if (j==count || j==i || (dependencies[i]&(1u<<j))) return ZARC_INVALID;
            dependencies[i]|=(uint16_t)(1u<<j);
        }
        if (!e->selected) {
            if (e->descriptor.mandatory) return ZARC_UNAVAILABLE;
            continue;
        }
        if (!e->allocation_declared) return ZARC_INVALID;
        /* A zero allocation is a policy decision, not an implicit default. */
        if (!e->allocation.ram_bytes && !e->allocation.flash_bytes &&
            !e->allocation.cpu_permille && !target->allow_zero_allocation)
            return ZARC_DENIED;
        if (!(e->allowed_modes&target->mode) ||
            (e->required_features&~target->available_features) ||
            (e->forbidden_features&target->available_features)) return ZARC_UNAVAILABLE;
        if (!zarc_native_allocation_add(&sum,&e->allocation,&target->budget))
            return ZARC_FULL;
        if (basis_first) { sum.basis=e->allocation.basis; basis_first=false; }
        else if (sum.basis!=e->allocation.basis) {
            basis_mixed=true;
            if (e->allocation.basis<sum.basis) sum.basis=e->allocation.basis;
        }
        selected|=(uint16_t)(1u<<i);
    }
    for (size_t i=0;i<count;++i)
        if ((selected&(1u<<i)) && (dependencies[i]&~selected)) return ZARC_UNAVAILABLE;
    for (size_t pass=0;pass<count;++pass)
        for (size_t i=0;i<count;++i)
            if (!(dependencies[i]&~done)) done|=(uint16_t)(1u<<i);
    if (done!=(uint16_t)((1u<<count)-1u)) return ZARC_CONFLICT;
    if (!selected) return ZARC_UNAVAILABLE;
    struct zarc_native_app candidate=*runtime;
    for (size_t i=0;i<count;++i) {
        if (!(selected&(1u<<i))) continue;
        enum zarc_result r=zarc_native_register(&candidate,&entries[i].descriptor);
        if (r!=ZARC_OK) return r;
    }
    for (size_t i=0;i<route_count;++i) {
        enum zarc_result r=zarc_native_route_add(&candidate,routes[i].source,
            routes[i].destination,routes[i].resource);
        if (r!=ZARC_OK) return r;
    }
    enum zarc_result r=zarc_native_compose(&candidate);
    if (r!=ZARC_OK) return r;
    candidate.target=*target;
    candidate.allocated=sum;
    candidate.target_bound=true;
    candidate.mixed_basis=basis_mixed;
    candidate.selection_stack=(uint32_t)sizeof candidate;
    candidate.placed=false; candidate.placement_count=0;
    candidate.placement_controller=0; candidate.placement_known=0;
    *runtime=candidate;
    *totals=sum;
    return ZARC_OK;
}

/* Explicit, local controller placement authority for selected services.
 * Controller identities are configured one-hot bits, not hardware discovery.
 * This gate validates one local composition; cross-controller scheduling and
 * actual execution affinity require separate platform enforcement. A successful
 * placed selection retains the controller and the placement configuration, so
 * the decision can be reported without re-deriving it. */
static inline enum zarc_result zarc_native_select_placed(
    struct zarc_native_app *runtime,const struct zarc_native_selection_target *target,
    const struct zarc_native_selection_entry *entries,size_t count,
    const struct zarc_native_route *routes,size_t route_count,
    uint32_t known_controllers,uint32_t controller,
    const struct zarc_native_placement *placements,size_t placement_count,
    struct zarc_native_allocation *totals)
{
    if (!entries || !count || count>ZARC_MAX_SERVICES || !placements ||
        !placement_count || placement_count>count || !controller ||
        (controller&(controller-1u)) || (controller&~known_controllers))
        return ZARC_INVALID;
    uint16_t covered=0,selected=0;
    for (size_t i=0;i<count;++i)
        if (entries[i].selected) selected|=(uint16_t)(1u<<i);
    for (size_t p=0;p<placement_count;++p) {
        const struct zarc_native_placement *placement=&placements[p];
        if (!placement->service_id || !placement->allowed_controllers ||
            (placement->allowed_controllers&~known_controllers))
            return ZARC_INVALID;
        size_t i=0;
        while (i<count && entries[i].descriptor.id!=placement->service_id) ++i;
        if (i==count) return ZARC_INVALID;
        const uint16_t bit=(uint16_t)(1u<<i);
        if (!(selected&bit)) return ZARC_INVALID;
        if (covered&bit) return ZARC_CONFLICT;
        if (!(placement->allowed_controllers&controller)) return ZARC_DENIED;
        covered|=bit;
    }
    if (covered!=selected) return ZARC_UNAVAILABLE;
    enum zarc_result result=zarc_native_select(runtime,target,entries,count,
        routes,route_count,totals);
    if (result!=ZARC_OK) return result;
    runtime->placed=true; runtime->placement_controller=controller;
    runtime->placement_known=known_controllers; runtime->placement_count=(uint8_t)placement_count;
    for (size_t p=0;p<placement_count && p<ZARC_MAX_SERVICES;++p)
        runtime->placements[p]=placements[p];
    return ZARC_OK;
}
#endif
