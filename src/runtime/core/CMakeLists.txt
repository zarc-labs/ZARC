# SPDX-License-Identifier: Apache-2.0
cmake_minimum_required(VERSION 3.20)
project(ZarcNative VERSION 3.0.0 LANGUAGES C CXX)
include(GNUInstallDirs)
include(CMakePackageConfigHelpers)

# Selected portable C API. No Zephyr, OS transport, flashing or production
# conformance claim; the version denotes the SRS edition only.
add_library(zarc_native STATIC
  src/core.c src/ipc.c src/cbor_schema.c src/native_app.c src/native_e2e.c
  src/native_observation.c src/native_queue.c src/native_request.c
  src/redundant_observation.c src/replica_observation.c
  src/cyclic_exchange.c src/packed_signals.c src/isotp.c
  src/observation_freshness.c src/vehicle_mode.c
  src/doip.c src/someip_service.c src/power_sequence.c src/broker_lease.c src/sensor_sample.c
  src/safety_monitor.c
  src/update_admission.c src/update_plan.c
  src/ai_gate.c
  src/access_policy.c src/security_lifecycle.c
  src/host_adapter.c src/host_binding.c src/host_services.c src/relocation.c
  src/transport_profile.c src/zonal_traffic.c src/routing_map.c src/network_management.c src/lin_schedule.c
  src/contract_semantics.c src/service_descriptor.c src/lifecycle_ownership.c src/session_reset.c src/placement.c src/actuator_service.c
  src/lock_policy.c src/power_budget.c src/time_sync.c src/sample_admission.c src/device_binding.c
  src/diagnostic_catalog.c src/interop_profile.c src/ipc_session.c src/domain_compat.c src/record_identity.c
  src/guest_lifecycle.c src/broker_quota.c src/hal_mapping.c src/telemetry_export.c
  src/model_identity.c src/model_budget.c src/advisory_inference.c src/model_deploy.c)
add_library(Zarc::native ALIAS zarc_native)
set_target_properties(zarc_native PROPERTIES EXPORT_NAME native
  C_STANDARD 11 C_STANDARD_REQUIRED YES C_EXTENSIONS NO)
target_compile_features(zarc_native PUBLIC c_std_11)
# The declared C11 standard does not reach cl.exe through the two mechanisms above.
# cmake_minimum_required(VERSION 3.20) on line 2 leaves policy CMP0128 OLD, and the MSVC
# /std:c11 emission driven by C_STANDARD/target_compile_features arrived with that 3.21
# policy, so cl.exe compiles src/ipc.c in a mode where vcruntime_c11_stdatomic.h raises
# error C1189 "C atomic support is not enabled" (measured: windows-2025 packaging leg,
# run 52562739980, job 162669483049, on src/runtime/core/src/ipc.c). Raising the CMake
# floor would be a consumer-facing contract change on a package whose version policy is
# documented as exact-pin, so the standard is spelled for the one compiler that cannot
# derive it. PUBLIC because include/zarc/ipc.h includes <stdatomic.h> unconditionally, so
# a C-mode consumer of the delivered header needs the same flag. GNU and Clang are
# untouched: they already receive -std=gnu11/-std=c11 from the property under OLD policy.
target_compile_options(zarc_native PUBLIC $<$<C_COMPILER_ID:MSVC>:/std:c11>)
# /std:c11 is necessary but not sufficient for cl.exe. The CRT header that
# include/zarc/ipc.h reaches for opens with two independent refusals -- read from
# the 14.51.36231 toolset copy of vcruntime_c11_stdatomic.h on the review host:
# line 12 `#error "C atomic support is not enabled"` under `#ifdef
# __STDC_NO_ATOMICS__`, then line 16 `#error "C atomics require C11 or later"`
# under `#if __STDC_VERSION__ < 201112L`. /std:c11 answers the second only, so
# the first still fires: measured as a pair, run 52562739980 (head a5f105dea0, no
# /std:c11 line in this file) and run 52643124811 (head 6193a9aef472, /std:c11
# present since 81bf41bc2) both fail identically at
# "vcruntime_c11_stdatomic.h(12,1): error C1189: #error: "C atomic support is not
# enabled" [zarc_native.vcxproj]" on src/runtime/core/src/ipc.c, in
# `verify-distribution-packaging / Relocated portable SDK release candidate
# (windows-2025)`, job 162909598183. The ubuntu sibling of that job was
# completed/success, so the gap is this switch and not the source. Second call
# rather than one expression because an unquoted ";" between two options is
# CMake's list separator; PUBLIC for the same reason as the line above, so the
# switch rides ZarcNativeTargets out to C-mode consumers of the header. GNU and
# Clang enable <stdatomic.h> without an equivalent.
target_compile_options(zarc_native PUBLIC $<$<C_COMPILER_ID:MSVC>:/experimental:c11atomics>)
target_include_directories(zarc_native PUBLIC
  "$<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>"
  "$<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}>")
if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(zarc_native PRIVATE -Wall -Wextra -Wpedantic)
endif()

# C++ execution layer and its stable C binding. The host test project compiles
# and runs this layer, so the delivered package needs an exported target, not
# only copied headers: execution.hpp, execution_wire.hpp, link_session.hpp and
# request_link.hpp are header-only, and execution_c.h is the C ABI implemented
# by src/execution_c.cpp. The layer guards its state with std::mutex and owns no
# threads; Threads::Threads carries the platform locking requirement to consumers.
find_package(Threads REQUIRED)
add_library(zarc_native_execution STATIC src/execution_c.cpp)
add_library(Zarc::execution ALIAS zarc_native_execution)
set_target_properties(zarc_native_execution PROPERTIES EXPORT_NAME execution
  CXX_STANDARD 17 CXX_STANDARD_REQUIRED YES CXX_EXTENSIONS NO)
target_compile_features(zarc_native_execution PUBLIC cxx_std_17)
target_include_directories(zarc_native_execution PUBLIC
  "$<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>"
  "$<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}>")
target_link_libraries(zarc_native_execution PUBLIC Threads::Threads)
if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(zarc_native_execution PRIVATE -Wall -Wextra -Wpedantic)
endif()

set(native_headers
  core.h ipc.h cbor_schema.h native_app.h native_e2e.h native_observation.h
  native_queue.h native_request.h native_records.h native_log_wire.h native_diagnostic_gate.h
  diagnostic_event.h diagnostic_history_codec.h diagnostic_journal.h
  diagnostic_readonly.h diagnostic_session.h native_arbitration.h native_selection.h
  native_signal_conversion.h numeric.h resource_provider.h resource_feedback.h
  periodic_supervision.h power_loss_response.h grouped_signals.h
  scheduling.h event_count.h dma_ownership.h work_buffer.h trigger_observation.h
  native_indicator_sampler.h campaign_capture.h redundant_observation.h replica_observation.h
  rt_allocation.h rt_measurement.h accelerator_admission.h accelerator_contract.h
  portfolio_evidence.h portfolio_lifecycle.h
  cyclic_exchange.h packed_signals.h isotp.h observation_freshness.h
  vehicle_mode.h doip.h someip_service.h power_sequence.h broker_lease.h sensor_sample.h
  safety_monitor.h
  update_admission.h update_plan.h
  ai_gate.h
  access_policy.h security_lifecycle.h
  host_adapter.h host_binding.h host_services.h relocation.h
  transport_profile.h zonal_traffic.h routing_map.h network_management.h lin_schedule.h
  contract_semantics.h service_descriptor.h lifecycle_ownership.h session_reset.h placement.h actuator_service.h
  lock_policy.h power_budget.h time_sync.h sample_admission.h device_binding.h
  diagnostic_catalog.h interop_profile.h ipc_session.h domain_compat.h record_identity.h
  guest_lifecycle.h broker_quota.h hal_mapping.h telemetry_export.h
  model_identity.h model_budget.h advisory_inference.h model_deploy.h)
foreach(header IN LISTS native_headers)
  install(FILES "include/zarc/${header}" DESTINATION "${CMAKE_INSTALL_INCLUDEDIR}/zarc")
endforeach()
# Headers exercised by the host test project that the portable C11 inventory
# above omitted. Each is product-facing: the execution layer (C++ core, wire
# form, stable C binding), the request/link session pair used by the CAN-FD
# receiver link, and the portable static-inline profiling and real-time
# measurement headers. Host-only and fixture headers stay excluded and are
# enumerated with their reason in sdk/verify_install_surface.py, which fails the
# build if a compiled header leaves the install set unexplained.
set(native_execution_headers
  execution.hpp execution_c.h execution_wire.hpp
  link_session.hpp request_link.hpp
  native_profile.h rt_campaign.h rt_memory_map.h)
foreach(header IN LISTS native_execution_headers)
  install(FILES "include/zarc/${header}" DESTINATION "${CMAKE_INSTALL_INCLUDEDIR}/zarc")
endforeach()
install(TARGETS zarc_native EXPORT ZarcNativeTargets
  ARCHIVE DESTINATION "${CMAKE_INSTALL_LIBDIR}")
install(TARGETS zarc_native_execution EXPORT ZarcNativeTargets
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
  include(CTest)
  if(BUILD_TESTING)
    add_executable(test_native_trust tests/test_native_trust.c)
    target_link_libraries(test_native_trust PRIVATE zarc_native_trust)
    if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
      target_compile_options(zarc_native_trust PRIVATE -Wall -Wextra -Wpedantic -Werror)
      target_compile_options(test_native_trust PRIVATE -Wall -Wextra -Wpedantic -Werror)
    endif()
    add_test(NAME native_trust_selected_provider COMMAND test_native_trust)
  endif()
endif()

include(CTest)
if(BUILD_TESTING)
  # Gate: every header reachable from a translation unit the host projects
  # compile must be installed or carry a documented exclusion. Runs without a
  # compiler and turns an uninstalled CI-tested header into a failed test.
  find_package(Python3 COMPONENTS Interpreter)
  if(Python3_Interpreter_FOUND)
    add_test(NAME native_install_surface
      COMMAND ${Python3_EXECUTABLE} "${CMAKE_CURRENT_SOURCE_DIR}/sdk/verify_install_surface.py"
              --core "${CMAKE_CURRENT_SOURCE_DIR}")
  endif()
  add_executable(test_diagnostic_readonly applications/p01-hpc/test_diagnostic_readonly.c)
  target_link_libraries(test_diagnostic_readonly PRIVATE zarc_native)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(test_diagnostic_readonly PRIVATE -Wall -Wextra -Wpedantic -Werror)
  endif()
  add_test(NAME diagnostic_readonly_session COMMAND test_diagnostic_readonly)
  set_tests_properties(diagnostic_readonly_session PROPERTIES TIMEOUT 10)
  add_executable(test_redundant_replica tests/test_redundant_replica.c)
  target_link_libraries(test_redundant_replica PRIVATE zarc_native)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(test_redundant_replica PRIVATE -Wall -Wextra -Wpedantic -Werror)
  endif()
  add_test(NAME redundant_replica_observation COMMAND test_redundant_replica)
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
# ExactVersion is the honest compatibility claim (MD-D1-F3): most of this API is
# static-inline C and header-only C++17 templates, so a rebuilt library never
# proves the installed headers still match the compiled one and no symbol table
# exists to diff for SameMajorVersion. Any header-surface change must bump the
# version; consumers pin 3.0.0 EXACT until that policy changes.
write_basic_package_version_file("${CMAKE_CURRENT_BINARY_DIR}/ZarcNativeConfigVersion.cmake"
  VERSION "${PROJECT_VERSION}" COMPATIBILITY ExactVersion)
install(FILES "${CMAKE_CURRENT_BINARY_DIR}/ZarcNativeConfig.cmake"
  "${CMAKE_CURRENT_BINARY_DIR}/ZarcNativeConfigVersion.cmake"
  DESTINATION "${package_dir}")
# The installed runtime must carry its own licence text. The project is dual-licensed
# (LICENSING.md): LICENSE is the Apache-2.0 default grant, LICENSE-MIT the preserved MIT
# grant for uncleared legacy material, and NOTICE the attribution that states the posture.
# Installing only LICENSE delivered a binary distribution whose MIT-covered files had no
# accompanying grant text.
install(FILES "${CMAKE_CURRENT_SOURCE_DIR}/../../../LICENSE"
  "${CMAKE_CURRENT_SOURCE_DIR}/../../../LICENSE-MIT"
  "${CMAKE_CURRENT_SOURCE_DIR}/../../../NOTICE" package-scope.md
  DESTINATION "${CMAKE_INSTALL_DATADIR}/ZarcNative")
