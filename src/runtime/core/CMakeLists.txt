# SPDX-License-Identifier: MIT
cmake_minimum_required(VERSION 3.20)
project(ZarcNative VERSION 5.0.0 LANGUAGES C)
include(GNUInstallDirs)
include(CMakePackageConfigHelpers)
include(CTest)

# Selected portable C API. No Zephyr, OS transport, flashing or production
# conformance claim; the version denotes the SRS edition only.
#
# Distribution scope (deliberate, not an omission): this package installs the
# portable C runtime only. The C++ execution, link-session and request-link
# interfaces (include/zarc/execution.hpp, link_session.hpp, request_link.hpp)
# and their C binding (execution_c.h) are maintained in this repository but
# distributed separately. Evidence for those interfaces is produced by the host
# test configuration under tests/, not by this package. PACKAGE-SCOPE.md records
# the exact boundary and the evidence that remains outstanding.
add_library(zarc_native STATIC
  src/core.c src/cbor_schema.c src/native_app.c src/native_e2e.c
  src/native_observation.c src/native_queue.c src/native_request.c
  src/redundant_observation.c src/replica_observation.c)
add_library(Zarc::native ALIAS zarc_native)
set_target_properties(zarc_native PROPERTIES EXPORT_NAME native
  C_STANDARD 11 C_STANDARD_REQUIRED YES C_EXTENSIONS NO)
target_compile_features(zarc_native PUBLIC c_std_11)
target_include_directories(zarc_native PUBLIC
  "$<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>"
  "$<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}>")
if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(zarc_native PRIVATE -Wall -Wextra -Wpedantic)
endif()

set(native_headers
  core.h cbor_schema.h native_app.h native_e2e.h native_observation.h
  native_queue.h native_request.h native_records.h record_buffer.h
  native_diagnostic_gate.h
  diagnostic_event.h diagnostic_history_codec.h diagnostic_journal.h
  diagnostic_readonly.h diagnostic_session.h native_arbitration.h native_selection.h
  native_signal_conversion.h numeric.h resource_provider.h resource_feedback.h
  periodic_supervision.h power_loss_response.h grouped_signals.h
  scheduling.h event_count.h dma_ownership.h work_buffer.h trigger_observation.h
  native_indicator_sampler.h campaign_capture.h redundant_observation.h replica_observation.h)
foreach(header IN LISTS native_headers)
  install(FILES "include/zarc/${header}" DESTINATION "${CMAKE_INSTALL_INCLUDEDIR}/zarc")
endforeach()
install(TARGETS zarc_native EXPORT ZarcNativeTargets
  ARCHIVE DESTINATION "${CMAKE_INSTALL_LIBDIR}")
option(ZARC_NATIVE_OPENSSL_TRUST "Build selected host signature verification provider" OFF)
if(ZARC_NATIVE_OPENSSL_TRUST)
  find_package(OpenSSL 3.0 REQUIRED COMPONENTS Crypto)
  add_library(zarc_native_trust STATIC src/native_trust_openssl.c)
  add_library(Zarc::trust ALIAS zarc_native_trust)
  set_target_properties(zarc_native_trust PROPERTIES EXPORT_NAME trust
    C_STANDARD 11 C_STANDARD_REQUIRED YES C_EXTENSIONS NO)
  target_include_directories(zarc_native_trust PUBLIC
    "$<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>"
    "$<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}>")
  target_link_libraries(zarc_native_trust PUBLIC OpenSSL::Crypto)
  install(TARGETS zarc_native_trust EXPORT ZarcNativeTargets
    ARCHIVE DESTINATION "${CMAKE_INSTALL_LIBDIR}")
  install(FILES include/zarc/native_trust.h DESTINATION "${CMAKE_INSTALL_INCLUDEDIR}/zarc")
  # Strict diagnostics belong to the library, not to whether tests are built:
  # otherwise the same source is accepted with different warning treatment.
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(zarc_native_trust PRIVATE -Wall -Wextra -Wpedantic -Werror)
  endif()
  if(BUILD_TESTING)
    add_executable(test_native_trust tests/test_native_trust.c)
    target_link_libraries(test_native_trust PRIVATE zarc_native_trust)
    if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
      target_compile_options(test_native_trust PRIVATE -Wall -Wextra -Wpedantic -Werror)
    endif()
    add_test(NAME native_trust_selected_provider COMMAND test_native_trust)
    set_tests_properties(native_trust_selected_provider PROPERTIES TIMEOUT 30)
  endif()
endif()

if(BUILD_TESTING)
  # The principal native regression suite and the assertion fixture are part of
  # the package test inventory: a package CTest run must not report success while
  # the largest native fixture was never built.
  add_executable(test_core tests/test_core.c)
  target_link_libraries(test_core PRIVATE zarc_native)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(test_core PRIVATE -Wall -Wextra -Wpedantic -Werror)
  endif()
  add_test(NAME core_regression COMMAND test_core)
  set_tests_properties(core_regression PROPERTIES TIMEOUT 120)
  # One CTest result per subordinate fixture: an early exit in the aggregate no
  # longer hides which fixture failed.
  set(zarc_core_cases event_count diagnostic_event power_loss_response
      diagnostic_history diagnostic_history_codec diagnostic_transition_matrix
      periodic_supervision independent_supervision invoke grouped_signals
      invocation_copy numeric work_buffer trigger_observation dma_ownership
      verified_feedback verified_initial_state)
  foreach(core_case IN LISTS zarc_core_cases)
    add_test(NAME "core_${core_case}" COMMAND test_core "${core_case}")
    set_tests_properties("core_${core_case}" PROPERTIES TIMEOUT 30)
  endforeach()

  add_executable(test_check tests/test_check.c)
  target_include_directories(test_check PRIVATE tests)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(test_check PRIVATE -Wall -Wextra -Wpedantic -Werror)
  endif()
  add_test(NAME assertion_fixture COMMAND test_check)
  set_tests_properties(assertion_fixture PROPERTIES TIMEOUT 10)

  add_executable(test_redundant_replica tests/test_redundant_replica.c)
  target_link_libraries(test_redundant_replica PRIVATE zarc_native)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(test_redundant_replica PRIVATE -Wall -Wextra -Wpedantic -Werror)
  endif()
  add_test(NAME redundant_replica_observation COMMAND test_redundant_replica)
  set_tests_properties(redundant_replica_observation PROPERTIES TIMEOUT 10)
  if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
    add_executable(test_redundant_loopback tests/test_redundant_loopback.c)
    target_link_libraries(test_redundant_loopback PRIVATE zarc_native)
    if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
      target_compile_options(test_redundant_loopback PRIVATE -Wall -Wextra -Wpedantic -Werror)
    endif()
    add_test(NAME redundant_loopback_paths COMMAND test_redundant_loopback)
    set_tests_properties(redundant_loopback_paths PROPERTIES TIMEOUT 10)
  endif()
endif()

set(package_dir "${CMAKE_INSTALL_LIBDIR}/cmake/ZarcNative")
install(EXPORT ZarcNativeTargets NAMESPACE Zarc:: DESTINATION "${package_dir}")
configure_package_config_file(cmake/zarc-native-config.cmake.in
  "${CMAKE_CURRENT_BINARY_DIR}/ZarcNativeConfig.cmake"
  INSTALL_DESTINATION "${package_dir}")
write_basic_package_version_file("${CMAKE_CURRENT_BINARY_DIR}/ZarcNativeConfigVersion.cmake"
  VERSION "${PROJECT_VERSION}" COMPATIBILITY ExactVersion)
install(FILES "${CMAKE_CURRENT_BINARY_DIR}/ZarcNativeConfig.cmake"
  "${CMAKE_CURRENT_BINARY_DIR}/ZarcNativeConfigVersion.cmake"
  DESTINATION "${package_dir}")
install(FILES "${CMAKE_CURRENT_SOURCE_DIR}/../../../LICENSE" PACKAGE-SCOPE.md
  DESTINATION "${CMAKE_INSTALL_DATADIR}/ZarcNative")
