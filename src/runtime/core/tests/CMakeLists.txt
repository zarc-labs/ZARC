# SPDX-License-Identifier: Apache-2.0
cmake_minimum_required(VERSION 3.20)
project(zarc_host_execution LANGUAGES C CXX)
find_package(Threads REQUIRED)
enable_testing()
# Keep all native implementation and include paths under one selected source root.
set(ZARC_NATIVE_BASE "${CMAKE_CURRENT_SOURCE_DIR}/.." CACHE PATH "Existing native core source root")
foreach(target test_execution benchmark_execution test_link_session)
  add_executable(${target} ${target}.cpp)
  target_compile_features(${target} PRIVATE cxx_std_17)
  target_include_directories(${target} PRIVATE "${ZARC_NATIVE_BASE}/include")
  target_link_libraries(${target} PRIVATE Threads::Threads)
  if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(${target} PRIVATE -Wall -Wextra -Wpedantic -Werror -UNDEBUG)
  elseif(MSVC)
    # MD-D1-F13: no CI job compiles this branch, so /W4 /WX has never been
    # enforced for it. The proven host matrix for these targets is GNU + Clang on
    # Linux: the only workflows that configure src/runtime/core/tests
    # (native-review.yml "host" job with its gcc/clang matrix, smoke-test.yml,
    # verify-priority-batch.yml) run on ubuntu runners. The repository does have
    # a Windows leg -- verify-distribution-packaging.yml "portable-sdk-release"
    # over os [ubuntu-24.04, windows-2025] -- but it builds src/runtime/core and
    # its SDK consumer through src/runtime/core/sdk/verify_install.py and never
    # this tests directory. Anyone who configures this package with cl.exe does
    # select this branch; that it compiles and passes there has not been
    # demonstrated by any run recorded here. The line is kept rather than deleted
    # so such a configure inherits the strictness instead of silently losing it,
    # and the untested-by-CI boundary is recorded in
    # docs/verification/measurement-plan.md.
    target_compile_options(${target} PRIVATE /W4 /WX /UNDEBUG)
  endif()
endforeach()
target_sources(test_execution PRIVATE test_execution_teardown.cpp)
target_compile_definitions(test_execution PRIVATE ZARC_TEARDOWN_INTEGRATED)
add_test(NAME host_execution COMMAND test_execution)
set_tests_properties(host_execution PROPERTIES TIMEOUT 15)
add_test(NAME host_link_session COMMAND test_link_session)
set_tests_properties(host_link_session PROPERTIES TIMEOUT 15)

add_executable(test_execution_c test_execution_c.c "${ZARC_NATIVE_BASE}/src/execution_c.cpp")
target_compile_features(test_execution_c PRIVATE c_std_11 cxx_std_17)
target_include_directories(test_execution_c PRIVATE "${ZARC_NATIVE_BASE}/include")
target_link_libraries(test_execution_c PRIVATE Threads::Threads)
if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang" AND CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(test_execution_c PRIVATE -Wall -Wextra -Wpedantic -Werror -UNDEBUG)
endif()
add_test(NAME host_execution_c COMMAND test_execution_c)
set_tests_properties(host_execution_c PROPERTIES TIMEOUT 15)

add_library(native_observation SHARED "${ZARC_NATIVE_BASE}/src/native_observation.c" "${ZARC_NATIVE_BASE}/src/cbor_schema.c")
target_include_directories(native_observation PUBLIC "${ZARC_NATIVE_BASE}/include")
target_compile_features(native_observation PRIVATE c_std_11)
set_target_properties(native_observation PROPERTIES WINDOWS_EXPORT_ALL_SYMBOLS ON)
add_executable(test_native_observation test_native_observation.c)
target_link_libraries(test_native_observation PRIVATE native_observation)
add_executable(test_native_app test_native_app.c test_native_cpp.cpp test_native_queue.c "${ZARC_NATIVE_BASE}/src/native_queue.c" "${ZARC_NATIVE_BASE}/src/native_request.c" "${ZARC_NATIVE_BASE}/src/native_app.c" "${ZARC_NATIVE_BASE}/src/core.c")
target_compile_features(test_native_app PRIVATE cxx_std_17)
target_link_libraries(test_native_app PRIVATE native_observation)
foreach(target native_observation test_native_observation test_native_app)
  target_compile_features(${target} PRIVATE c_std_11)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(${target} PRIVATE -Wall -Wextra -Wpedantic -Werror -UNDEBUG)
  endif()
endforeach()
add_test(NAME native_observation COMMAND test_native_observation)
target_sources(test_native_app PRIVATE test_native_teardown.c)
target_compile_definitions(test_native_app PRIVATE ZARC_TEARDOWN_INTEGRATED)
add_test(NAME native_app COMMAND test_native_app)
option(ZARC_NATIVE_PROTOBUF_PEER "Run optional independent real Protobuf test" OFF)
if(ZARC_NATIVE_PROTOBUF_PEER)
  find_package(Python3 REQUIRED COMPONENTS Interpreter)
  add_test(NAME native_protobuf_peer COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/test_native_observation_peer.py $<TARGET_FILE:native_observation>)
endif()

add_executable(test_request_link test_request_link.cpp "${ZARC_NATIVE_BASE}/src/native_app.c" "${ZARC_NATIVE_BASE}/src/core.c")
target_compile_features(test_request_link PRIVATE c_std_11 cxx_std_17)
target_link_libraries(test_request_link PRIVATE native_observation)
add_executable(test_canfd_link test_canfd_link.c "${ZARC_NATIVE_BASE}/bindings/canfd/src/receiver_link.cpp" "${ZARC_NATIVE_BASE}/src/core.c")
target_compile_features(test_canfd_link PRIVATE c_std_11 cxx_std_17)
target_include_directories(test_canfd_link PRIVATE "${ZARC_NATIVE_BASE}/include" "${ZARC_NATIVE_BASE}/bindings/canfd/src")
foreach(target test_request_link test_canfd_link)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang" AND CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(${target} PRIVATE -Wall -Wextra -Wpedantic -Werror -UNDEBUG)
  endif()
  add_test(NAME ${target} COMMAND ${target})
  set_tests_properties(${target} PROPERTIES TIMEOUT 15)
endforeach()

# The portable core regressions also run on the host; no target SDK required.
add_executable(test_core test_core.c "${ZARC_NATIVE_BASE}/src/core.c")
target_include_directories(test_core PRIVATE "${ZARC_NATIVE_BASE}/include")
target_compile_features(test_core PRIVATE c_std_11)
if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(test_core PRIVATE -Wall -Wextra -Wpedantic -Werror -UNDEBUG)
endif()
add_test(NAME portable_core COMMAND test_core)
set_tests_properties(portable_core PROPERTIES TIMEOUT 15)
foreach(case
    event_count_test
    diagnostic_event_test
    power_loss_response_test
    diagnostic_history_test
    diagnostic_history_codec_test
    diagnostic_transition_matrix_test
    periodic_supervision_test
    independent_supervision_test
    response_time_conformance_test
    invoke_test
    grouped_signals_test
    invocation_copy_test
    numeric_test
    work_buffer_test
    trigger_observation_test
    dma_ownership_test
    verified_feedback_test
    verified_initial_state_test
    portfolio_outcomes_test
    rt_native_gaps_test
)
  add_test(NAME portable_core_${case} COMMAND test_core ${case})
  set_tests_properties(portable_core_${case} PROPERTIES TIMEOUT 15)
endforeach()
add_test(NAME host_benchmark_execution COMMAND benchmark_execution)
set_tests_properties(host_benchmark_execution PROPERTIES TIMEOUT 30)

# Contract data path: cyclic exchange, packed signals, ISO-TP and observation
# freshness. Compiled directly so the host harness stays independent of the
# installed package.
add_executable(test_contract_path test_contract_path.c
  "${ZARC_NATIVE_BASE}/src/cyclic_exchange.c"
  "${ZARC_NATIVE_BASE}/src/packed_signals.c"
  "${ZARC_NATIVE_BASE}/src/isotp.c"
  "${ZARC_NATIVE_BASE}/src/observation_freshness.c")
target_include_directories(test_contract_path PRIVATE "${ZARC_NATIVE_BASE}/include")
target_compile_features(test_contract_path PRIVATE c_std_11)
if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(test_contract_path PRIVATE -Wall -Wextra -Wpedantic -Werror -UNDEBUG)
endif()
add_test(NAME contract_path COMMAND test_contract_path)
set_tests_properties(contract_path PROPERTIES TIMEOUT 15)

# Vehicle mode coordination: transition policy, wake sources, prerequisite
# conditions and an independent host lifecycle (ZARC-SVC-018).
add_executable(test_vehicle_mode test_vehicle_mode.c
  "${ZARC_NATIVE_BASE}/src/vehicle_mode.c")
target_include_directories(test_vehicle_mode PRIVATE "${ZARC_NATIVE_BASE}/include")
target_compile_features(test_vehicle_mode PRIVATE c_std_11)
if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(test_vehicle_mode PRIVATE -Wall -Wextra -Wpedantic -Werror -UNDEBUG)
endif()
add_test(NAME vehicle_mode COMMAND test_vehicle_mode)
set_tests_properties(vehicle_mode PROPERTIES TIMEOUT 15)

# MD-D1-F2: the installed contract headers that previously collided on
# enumerator identifiers compile as one TU with value-pinned assertions.
add_executable(test_header_coexistence test_header_coexistence.c)
target_include_directories(test_header_coexistence PRIVATE "${ZARC_NATIVE_BASE}/include")
target_compile_features(test_header_coexistence PRIVATE c_std_11)
if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(test_header_coexistence PRIVATE -Wall -Wextra -Wpedantic -Werror -UNDEBUG)
endif()
add_test(NAME header_coexistence COMMAND test_header_coexistence)
set_tests_properties(header_coexistence PROPERTIES TIMEOUT 15)

# Integrated portable candidate module regression tests.
foreach(module doip someip_service power_sequence broker_lease sensor_sample
    safety_monitor
    update_admission update_plan
    ai_gate
    access_policy security_lifecycle
    host_adapter host_binding host_services relocation
    transport_profile zonal_traffic routing_map network_management lin_schedule
    contract_semantics service_descriptor lifecycle_ownership session_reset placement actuator_service
    lock_policy power_budget time_sync sample_admission device_binding
    diagnostic_catalog interop_profile ipc_session domain_compat record_identity
    guest_lifecycle broker_quota hal_mapping telemetry_export
    model_identity model_budget advisory_inference model_deploy)
  add_executable(test_${module} test_${module}.c "${ZARC_NATIVE_BASE}/src/${module}.c")
  target_include_directories(test_${module} PRIVATE "${ZARC_NATIVE_BASE}/include")
  target_compile_features(test_${module} PRIVATE c_std_11)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(test_${module} PRIVATE -Wall -Wextra -Wpedantic -Werror -UNDEBUG)
  endif()
  add_test(NAME ${module} COMMAND test_${module})
  set_tests_properties(${module} PROPERTIES TIMEOUT 15)
endforeach()

# The bounded IPC ring reaches core.c for its wire codec, so it cannot join the single-source
# foreach above; it is wired explicitly the way test_native_app wires its core dependency.
add_executable(test_ipc test_ipc.c "${ZARC_NATIVE_BASE}/src/ipc.c" "${ZARC_NATIVE_BASE}/src/core.c")
target_include_directories(test_ipc PRIVATE "${ZARC_NATIVE_BASE}/include")
target_compile_features(test_ipc PRIVATE c_std_11)
target_link_libraries(test_ipc PRIVATE Threads::Threads)
if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(test_ipc PRIVATE -Wall -Wextra -Wpedantic -Werror -UNDEBUG)
endif()
add_test(NAME ipc COMMAND test_ipc)
set_tests_properties(ipc PROPERTIES TIMEOUT 15)
