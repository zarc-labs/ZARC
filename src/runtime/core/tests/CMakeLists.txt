# SPDX-License-Identifier: MIT
cmake_minimum_required(VERSION 3.20)
project(zarc_host_execution LANGUAGES C CXX)
find_package(Threads REQUIRED)
enable_testing()

# Default uses the existing tracked core. A separate read-only snapshot may be
# used for a scoped local build, but it must be a complete source root: mixing a
# snapshot root with working-tree sources would test a source set that no build
# manifest records.
set(ZARC_NATIVE_BASE "${CMAKE_CURRENT_SOURCE_DIR}/.." CACHE PATH "Complete native core source root")
foreach(required
    src/core.c src/native_observation.c src/cbor_schema.c src/native_queue.c
    src/native_request.c src/native_app.c src/execution_c.cpp
    bindings/canfd/src/receiver_link.cpp include/zarc/core.h include/zarc/native_observation.h)
  if(NOT EXISTS "${ZARC_NATIVE_BASE}/${required}")
    message(FATAL_ERROR "ZARC_NATIVE_BASE is not a complete native core source root: ${ZARC_NATIVE_BASE}/${required} is missing")
  endif()
endforeach()

# Benchmark evidence must identify the exact source revision and configuration it
# measured; an anonymous timing number is not reproducible evidence.
set(ZARC_SOURCE_REVISION "NOT RECORDED")
find_package(Git QUIET)
if(Git_FOUND)
  execute_process(
    COMMAND "${GIT_EXECUTABLE}" -C "${CMAKE_CURRENT_SOURCE_DIR}" rev-parse HEAD
    OUTPUT_VARIABLE ZARC_SOURCE_REVISION RESULT_VARIABLE ZARC_GIT_RESULT
    OUTPUT_STRIP_TRAILING_WHITESPACE ERROR_QUIET)
  if(NOT ZARC_GIT_RESULT EQUAL 0)
    set(ZARC_SOURCE_REVISION "NOT RECORDED")
  endif()
endif()

foreach(target test_execution benchmark_execution test_link_session)
  add_executable(${target} ${target}.cpp)
  target_compile_features(${target} PRIVATE cxx_std_17)
  target_include_directories(${target} PRIVATE ../include)
  target_link_libraries(${target} PRIVATE Threads::Threads)
  if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(${target} PRIVATE -Wall -Wextra -Wpedantic -Werror -UNDEBUG)
  elseif(MSVC)
    target_compile_options(${target} PRIVATE /W4 /WX /UNDEBUG)
  endif()
endforeach()
target_sources(test_execution PRIVATE test_execution_teardown.cpp)
target_compile_definitions(test_execution PRIVATE ZARC_TEARDOWN_INTEGRATED)
target_compile_definitions(benchmark_execution PRIVATE
  "ZARC_BENCHMARK_REVISION=\"${ZARC_SOURCE_REVISION}\""
  "ZARC_BENCHMARK_BUILD_TYPE=\"$<CONFIG>\"")
add_test(NAME host_execution COMMAND test_execution)
set_tests_properties(host_execution PROPERTIES TIMEOUT 15)
add_test(NAME host_link_session COMMAND test_link_session)
set_tests_properties(host_link_session PROPERTIES TIMEOUT 15)
# Built and registered: a host CTest run must not pass while the measurement
# executable was compiled but never executed.
add_test(NAME host_execution_benchmark COMMAND benchmark_execution)
set_tests_properties(host_execution_benchmark PROPERTIES TIMEOUT 60)

add_executable(test_execution_c test_execution_c.c "${ZARC_NATIVE_BASE}/src/execution_c.cpp")
target_compile_features(test_execution_c PRIVATE c_std_11 cxx_std_17)
target_include_directories(test_execution_c PRIVATE ../include)
target_link_libraries(test_execution_c PRIVATE Threads::Threads)
if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang" AND CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(test_execution_c PRIVATE -Wall -Wextra -Wpedantic -Werror -UNDEBUG)
elseif(MSVC)
  # A release configuration defines NDEBUG, which removes the fixture's
  # assert() checks entirely; /UNDEBUG keeps them active.
  target_compile_options(test_execution_c PRIVATE /W4 /WX /UNDEBUG)
endif()
add_test(NAME host_execution_c COMMAND test_execution_c)
set_tests_properties(host_execution_c PROPERTIES TIMEOUT 15)

add_library(native_observation SHARED
  "${ZARC_NATIVE_BASE}/src/native_observation.c" "${ZARC_NATIVE_BASE}/src/cbor_schema.c")
target_include_directories(native_observation PUBLIC "${ZARC_NATIVE_BASE}/include")
target_compile_features(native_observation PRIVATE c_std_11)
# Windows shared libraries export no symbols by default; the observation codec is
# consumed by the C++ link tests, so the export set is declared explicitly.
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
  elseif(MSVC)
    # The native fixtures assert on ZARC_TEST_CHECK; a release configuration
    # would define NDEBUG and delete those checks, so /UNDEBUG keeps them.
    # Producer names are copied into fixed descriptor buffers with strcpy;
    # that CRT deprecation (C4996) would otherwise fail /WX.
    target_compile_options(${target} PRIVATE /W4 /WX /UNDEBUG)
    target_compile_definitions(${target} PRIVATE _CRT_SECURE_NO_WARNINGS)
  endif()
endforeach()
add_test(NAME native_observation COMMAND test_native_observation)
set_tests_properties(native_observation PROPERTIES TIMEOUT 60)
target_sources(test_native_app PRIVATE test_native_teardown.c)
target_compile_definitions(test_native_app PRIVATE ZARC_TEARDOWN_INTEGRATED)
add_test(NAME native_app COMMAND test_native_app)
set_tests_properties(native_app PROPERTIES TIMEOUT 60)
# One CTest result per scenario: an early exit or a crash in one fixture no
# longer hides which fixture failed. The list must stay in step with the
# scenarios[] table in test_native_app.c.
set(zarc_native_app_scenarios storage_provider storage_multi_event
    lifecycle_requalification execution_gate bounded_records
    provider_substitution request_clock teardown cpp startup_window
    checked_startup_window inter_transition_clock checked_lifecycle
    independent_routed_service checked_failed_cleanup descriptor_flows queue)
foreach(native_scenario IN LISTS zarc_native_app_scenarios)
  add_test(NAME "native_app_${native_scenario}" COMMAND test_native_app --scenario ${native_scenario})
  set_tests_properties("native_app_${native_scenario}" PROPERTIES TIMEOUT 60)
endforeach()

# The principal native regression suite and the assertion fixture belong to the
# host inventory the smoke workflow runs; otherwise smoke can be green while the
# largest native fixture was never built.
add_executable(test_core test_core.c "${ZARC_NATIVE_BASE}/src/core.c")
target_include_directories(test_core PRIVATE "${ZARC_NATIVE_BASE}/include")
target_compile_features(test_core PRIVATE c_std_11)
add_test(NAME host_core_regression COMMAND test_core)
set_tests_properties(host_core_regression PROPERTIES TIMEOUT 120)
# One CTest result per subordinate fixture: an early exit in the aggregate no
# longer hides which fixture failed.
set(zarc_core_cases event_count diagnostic_event power_loss_response
    diagnostic_history diagnostic_recovery diagnostic_history_codec
    diagnostic_transition_matrix diagnostic_direct_transition
    periodic_supervision independent_supervision invoke grouped_signals
    invocation_copy numeric work_buffer trigger_observation dma_ownership
    verified_feedback verified_initial_state)
foreach(core_case IN LISTS zarc_core_cases)
  add_test(NAME "host_core_${core_case}" COMMAND test_core "${core_case}")
  set_tests_properties("host_core_${core_case}" PROPERTIES TIMEOUT 30)
endforeach()
add_executable(test_check test_check.c)
target_include_directories(test_check PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}")
target_compile_features(test_check PRIVATE c_std_11)
add_test(NAME host_assertion_fixture COMMAND test_check)
set_tests_properties(host_assertion_fixture PROPERTIES TIMEOUT 10)
foreach(target test_core test_check)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(${target} PRIVATE -Wall -Wextra -Wpedantic -Werror -UNDEBUG)
  elseif(MSVC)
    target_compile_options(${target} PRIVATE /W4 /WX /UNDEBUG)
  endif()
endforeach()

# Optional and OFF by default: a normal host run does not establish independent
# Protobuf interoperability. Enable ZARC_NATIVE_PROTOBUF_PEER to claim it.
option(ZARC_NATIVE_PROTOBUF_PEER "Run optional independent real Protobuf test" OFF)
if(ZARC_NATIVE_PROTOBUF_PEER)
  find_package(Python3 REQUIRED COMPONENTS Interpreter)
  add_test(NAME native_protobuf_peer COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/test_native_observation_peer.py $<TARGET_FILE:native_observation>)
  set_tests_properties(native_protobuf_peer PROPERTIES TIMEOUT 120 LABELS optional)
endif()

add_executable(test_request_link test_request_link.cpp "${ZARC_NATIVE_BASE}/src/native_app.c" "${ZARC_NATIVE_BASE}/src/core.c")
target_compile_features(test_request_link PRIVATE c_std_11 cxx_std_17)
target_link_libraries(test_request_link PRIVATE native_observation)
add_executable(test_canfd_link test_canfd_link.c "${ZARC_NATIVE_BASE}/bindings/canfd/src/receiver_link.cpp" "${ZARC_NATIVE_BASE}/src/core.c")
target_compile_features(test_canfd_link PRIVATE c_std_11 cxx_std_17)
target_include_directories(test_canfd_link PRIVATE ../include "${ZARC_NATIVE_BASE}/bindings/canfd/src")
foreach(target test_request_link test_canfd_link)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang" AND CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(${target} PRIVATE -Wall -Wextra -Wpedantic -Werror -UNDEBUG)
  endif()
  add_test(NAME ${target} COMMAND ${target})
  set_tests_properties(${target} PROPERTIES TIMEOUT 15)
endforeach()
