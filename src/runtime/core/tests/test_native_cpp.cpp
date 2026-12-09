/* SPDX-License-Identifier: MIT */
/* C++ consumers include the same native headers as the C fixtures. This
 * translation unit establishes that composition, the checked lifecycle
 * queries and the diagnostic gate link and behave under C++ linkage; it makes
 * no promise about C++ dynamic allocation or exception behaviour. */
#include "zarc/native_app.h"
#include "zarc/native_diagnostic_gate.h"
#include <cassert>
#include <cstring>

namespace {

struct cpp_fixture {
    zarc_native_app app{};
    zarc_native_diagnostic_gate gate{};
    struct service { cpp_fixture *f; unsigned id; } services[2]{};
    unsigned starts = 0, stops = 0;
};

int start(void *p)
{
    auto *s = static_cast<cpp_fixture::service *>(p);
    ++s->f->starts;
    return 0;
}
int stop(void *p)
{
    auto *s = static_cast<cpp_fixture::service *>(p);
    ++s->f->stops;
    return 0;
}
int change(void *) { return 0; }
int deliver(void *, const zarc_native_observation *) { return 0; }
uint32_t clock_ms(void *) { return 0; }
int resource(void *, uint8_t, uint32_t) { return 0; }

zarc_native_descriptor descriptor(unsigned id, const char *producer, void *context)
{
    zarc_native_descriptor d{};
    d.id = id;
    d.abi = ZARC_NATIVE_APP_ABI;
    d.deadline_ms = 10;
    d.resources = static_cast<uint16_t>(1u << (id - 1));
    d.mandatory = true;
    d.context = context;
    d.start = start;
    d.stop = stop;
    d.pause = change;
    d.resume = change;
    d.event = deliver;
    std::strcpy(d.producer, producer);
    return d;
}

} // namespace

extern "C" int zarc_native_cpp_regression(void)
{
    cpp_fixture f;
    zarc_native_app untouched{};
    assert(zarc_native_init(nullptr, 1, 1, nullptr, nullptr, nullptr) == ZARC_INVALID);
    assert(zarc_native_init(&f.app, 2, 3, &f, clock_ms, resource) == ZARC_OK);
    f.services[0].f = &f; f.services[0].id = 1;
    f.services[1].f = &f; f.services[1].id = 2;
    zarc_native_descriptor first = descriptor(1, "source", &f.services[0]);
    zarc_native_descriptor second = descriptor(2, "sink", &f.services[1]);
    second.dependency_count = 1;
    second.dependencies[0] = 1;

    /* An uncomposed runtime offers no selection evidence and no service
     * evidence for an identifier it never registered. */
    zarc_native_selection_report report{};
    assert(!zarc_native_selection_report_of(&f.app, &report));
    assert(!zarc_native_selection_report_of(&untouched, &report));
    zarc_native_service_evidence evidence{};
    assert(zarc_native_service_timing(&f.app, 1, &evidence) == ZARC_INVALID);
    assert(zarc_native_service_timing(nullptr, 1, &evidence) == ZARC_INVALID);
    assert(zarc_native_service_timing(&f.app, 1, nullptr) == ZARC_INVALID);

    assert(zarc_native_register(&f.app, &first) == ZARC_OK);
    assert(zarc_native_register(&f.app, &first) == ZARC_CONFLICT);
    assert(zarc_native_register(&f.app, &second) == ZARC_OK);
    assert(zarc_native_route_add(&f.app, 1, 2, 0) == ZARC_OK);
    assert(zarc_native_compose(&f.app) == ZARC_OK);

    /* The diagnostic gate rejects a second bind before any start, reports the
     * unrestored state per event, and releases only while stopped. */
    const zarc_diag_policy policy{41, 1, 1, 2, 100, true};
    assert(zarc_native_diagnostic_bind(&f.app, 2, &f.gate, &policy, 1, true) == ZARC_OK);
    assert(zarc_native_diagnostic_bind(&f.app, 2, &f.gate, &policy, 1, true) == ZARC_CONFLICT);
    assert(zarc_native_diagnostic_bind(&f.app, 9, &f.gate, &policy, 1, true) == ZARC_INVALID);
    zarc_native_diagnostic_restore restored{};
    assert(zarc_native_diagnostic_restore_status(&f.app, 2, 41, &restored) == ZARC_OK);
    assert(!restored.admitted && !restored.storage_bound && !restored.evidence_failed);
    assert(zarc_native_diagnostic_restore_status(&f.app, 2, 99, &restored) == ZARC_INVALID);
    assert(zarc_native_diagnostic_release(&f.app, 2) == ZARC_OK);
    assert(zarc_native_diagnostic_release(&f.app, 2) == ZARC_DENIED);

    assert(zarc_native_start(&f.app) == ZARC_OK && f.starts == 2);
    assert(zarc_native_service_timing(&f.app, 2, &evidence) == ZARC_OK);
    assert(evidence.samples == 0 && evidence.misses == 0 && evidence.delivered == 0);
    assert(zarc_native_stop(&f.app) == ZARC_OK && f.stops == 2);

    zarc_native_observation observation{};
    assert(zarc_native_observation_validate(&observation) != ZARC_OK);
    zarc_runtime core{};
    ZARC_TEST_CHECK(!zarc_ready(&core));
    ZARC_TEST_CHECK(zarc_native_app_find(&runtime,1)==-1);
    runtime.count=ZARC_MAX_SERVICES+1u;
    ZARC_TEST_CHECK(zarc_native_app_find(&runtime,1)==-1);
    return 0;
}
