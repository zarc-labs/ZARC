/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_NATIVE_SELECTION_H
#define ZARC_NATIVE_SELECTION_H
#include "zarc/native_app.h"

/* Candidate bounded native composition. Inventory indices are independent of
 * runtime registration order. Caller supplies trusted target capabilities,
 * execution mode and allocations; these are not measured timing evidence. */
struct zarc_native_allocation {
    uint32_t ram_bytes, flash_bytes, cpu_permille;
};
struct zarc_native_selection_entry {
    struct zarc_native_descriptor descriptor;
    uint32_t required_features, forbidden_features, allowed_modes;
    struct zarc_native_allocation allocation;
    bool selected, allocation_declared;
};
struct zarc_native_selection_target {
    uint32_t known_features, available_features, known_modes, mode;
    struct zarc_native_allocation budget;
};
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
        target->budget.cpu_permille>1000u) return ZARC_INVALID;
    if (!runtime->capacity || runtime->count || runtime->route_count ||
        runtime->logical.admitted || runtime->busy || runtime->running ||
        runtime->faulted || runtime->started) return ZARC_CONFLICT;
    uint16_t selected=0,done=0,dependencies[ZARC_MAX_SERVICES]={0};
    struct zarc_native_allocation sum={0,0,0};
    for (size_t i=0;i<count;++i) {
        const struct zarc_native_selection_entry *e=&entries[i];
        if (!e->descriptor.id || e->descriptor.dependency_count>=ZARC_MAX_SERVICES ||
            !e->allowed_modes || (e->allowed_modes&~target->known_modes) ||
            ((e->required_features|e->forbidden_features)&~target->known_features) ||
            (e->required_features&e->forbidden_features)) return ZARC_INVALID;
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
        if (!(e->allowed_modes&target->mode) ||
            (e->required_features&~target->available_features) ||
            (e->forbidden_features&target->available_features)) return ZARC_UNAVAILABLE;
        if (!zarc_native_allocation_add(&sum,&e->allocation,&target->budget))
            return ZARC_FULL;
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
    *runtime=candidate;
    *totals=sum;
    return ZARC_OK;
}

/* Explicit, local controller placement authority for selected services.
 * Controller identities are configured one-hot bits, not hardware discovery.
 * This gate validates one local composition; cross-controller scheduling and
 * actual execution affinity require separate platform enforcement. */
struct zarc_native_placement {
    uint32_t service_id, allowed_controllers;
};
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
    return zarc_native_select(runtime,target,entries,count,routes,route_count,totals);
}
/* Caller-owned admission evidence; no physical placement or measured
 * consumption claim. The report is published only on successful selection.
 * Inputs and output must not alias each other or the runtime. */
struct zarc_native_selection_record {
    uint32_t service_id, required_features, forbidden_features, allowed_modes;
    struct zarc_native_allocation allocation;
    uint32_t allowed_controllers;
    bool selected, allocation_declared;
    uint32_t abi, deadline_ms;
    uint16_t resources;
    uint8_t dependency_count;
    uint32_t dependencies[ZARC_MAX_SERVICES-1];
    bool mandatory;
};
/* The report records admitted topology and caller-declared budget estimates.
 * candidate_bytes is the size of the temporary runtime copy alone. It does
 * not include the full selection call stack or measure target consumption. */
struct zarc_native_selection_report {
    struct zarc_native_selection_target target;
    struct zarc_native_allocation totals;
    uint32_t known_controllers, controller;
    size_t count;
    struct zarc_native_selection_record entries[ZARC_MAX_SERVICES];
    size_t route_count, candidate_bytes;
    struct zarc_native_route routes[ZARC_NATIVE_ROUTES];
};
static inline enum zarc_result zarc_native_select_placed_report(
    struct zarc_native_app *runtime,const struct zarc_native_selection_target *target,
    const struct zarc_native_selection_entry *entries,size_t count,
    const struct zarc_native_route *routes,size_t route_count,
    uint32_t known_controllers,uint32_t controller,
    const struct zarc_native_placement *placements,size_t placement_count,
    struct zarc_native_selection_report *report)
{
    if (!report) return ZARC_INVALID;
    struct zarc_native_allocation totals={0};
    enum zarc_result result=zarc_native_select_placed(runtime,target,entries,count,
        routes,route_count,known_controllers,controller,placements,placement_count,&totals);
    if (result!=ZARC_OK) return result;
    struct zarc_native_selection_report next={0};
    next.target=*target;
    next.totals=totals;
    next.known_controllers=known_controllers;
    next.controller=controller;
    next.count=count;
    next.candidate_bytes=sizeof *runtime;
    next.route_count=runtime->route_count;
    for (size_t i=0;i<next.route_count;++i) next.routes[i]=runtime->routes[i];
    for (size_t i=0;i<count;++i) {
        const struct zarc_native_selection_entry *e=&entries[i];
        struct zarc_native_selection_record *r=&next.entries[i];
        r->service_id=e->descriptor.id;
        r->required_features=e->required_features;
        r->forbidden_features=e->forbidden_features;
        r->allowed_modes=e->allowed_modes;
        r->allocation=e->allocation;
        r->selected=e->selected;
        r->allocation_declared=e->allocation_declared;
        r->abi=e->descriptor.abi;
        r->deadline_ms=e->descriptor.deadline_ms;
        r->resources=e->descriptor.resources;
        r->dependency_count=e->descriptor.dependency_count;
        for (uint8_t d=0;d<r->dependency_count;++d)
            r->dependencies[d]=e->descriptor.dependencies[d];
        r->mandatory=e->descriptor.mandatory;
        for (size_t j=0;j<placement_count;++j)
            if (placements[j].service_id==r->service_id)
                r->allowed_controllers=placements[j].allowed_controllers;
    }
    *report=next;
    return ZARC_OK;
}
#endif
