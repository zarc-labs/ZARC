# SPDX-License-Identifier: Apache-2.0
cmake_minimum_required(VERSION 3.20)
project(zarc_sdk_consumer LANGUAGES C CXX)
find_package(ZarcNative 3.0.0 EXACT CONFIG REQUIRED)

# Consume the installed package only: no source-tree path, no core target.
add_executable(zarc_sdk_consumer main.c)
target_link_libraries(zarc_sdk_consumer PRIVATE Zarc::native)
set_target_properties(zarc_sdk_consumer PROPERTIES C_STANDARD 11 C_STANDARD_REQUIRED YES C_EXTENSIONS NO)

# The C++ execution layer delivered by Zarc::execution. Linking is required here,
# so a header that installs without a linkable implementation fails this target.
add_executable(zarc_sdk_consumer_execution execution.cpp)
target_link_libraries(zarc_sdk_consumer_execution PRIVATE Zarc::execution)
set_target_properties(zarc_sdk_consumer_execution PROPERTIES
  CXX_STANDARD 17 CXX_STANDARD_REQUIRED YES CXX_EXTENSIONS NO)
if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(zarc_sdk_consumer_execution PRIVATE -Wall -Wextra -Wpedantic)
endif()

# Compile every header the installed tree actually carries, in its own language.
# This is generated from the prefix, never from the source list, so it cannot
# agree with a broken install rule. An empty glob means the package delivered no
# headers and is fatal.
get_target_property(ZARC_INSTALLED_INCLUDE_DIR Zarc::native INTERFACE_INCLUDE_DIRECTORIES)
if(NOT ZARC_INSTALLED_INCLUDE_DIR)
  message(FATAL_ERROR "Zarc::native exports no include directory")
endif()
set(zarc_installed_header_dir "${ZARC_INSTALLED_INCLUDE_DIR}/zarc")
file(GLOB zarc_installed_c_headers RELATIVE "${zarc_installed_header_dir}"
  "${zarc_installed_header_dir}/*.h")
file(GLOB zarc_installed_cpp_headers RELATIVE "${zarc_installed_header_dir}"
  "${zarc_installed_header_dir}/*.hpp")
# Headers the C++ execution layer and a basic portable consumer must be able to
# include. Assert on these names rather than a header count, so the consumer
# cannot pass against a partially populated prefix.
set(zarc_required_headers
  execution.hpp execution_wire.hpp link_session.hpp request_link.hpp
  execution_c.h native_profile.h rt_campaign.h rt_memory_map.h
  core.h native_app.h native_records.h)
set(zarc_installed_headers ${zarc_installed_c_headers} ${zarc_installed_cpp_headers})
foreach(expected IN LISTS zarc_required_headers)
  if(NOT "${expected}" IN_LIST zarc_installed_headers)
    message(FATAL_ERROR
      "installed package is missing header ${expected} under ${zarc_installed_header_dir}")
  endif()
endforeach()
list(LENGTH zarc_installed_c_headers zarc_c_header_count)
list(LENGTH zarc_installed_cpp_headers zarc_cpp_header_count)
message(STATUS "install-surface consumer compiles ${zarc_c_header_count} C and ${zarc_cpp_header_count} C++ headers from ${zarc_installed_header_dir}")

# Per-header self-containment check: every header the installed tree delivers is
# compiled as its own translation unit from the installed include path only.
#
# One header per TU is deliberate because it proves self-containment. It is not
# a comment on combinability: the enumerator-identifier collisions this check
# originally tolerated (host_adapter.h vs lifecycle_ownership.h on ZARC_PHASE_*,
# portfolio_evidence.h vs vehicle_mode.h on ZARC_MODE_NORMAL, zephyr_health.h vs
# service_descriptor.h on ZARC_HEALTH_UNAVAILABLE) were fixed by renaming the
# qualified enumerator families (MD-D1-F2); the underlying values are unchanged
# and pinned by _Static_assert in each header. Combined-TU coexistence of the
# installed contract headers is asserted by tests/test_header_coexistence.c in
# the native host test project.
set(zarc_generated_dir "${CMAKE_CURRENT_BINARY_DIR}/installed-headers")
file(MAKE_DIRECTORY "${zarc_generated_dir}")
set(zarc_generated_units "")
foreach(header IN LISTS zarc_installed_c_headers)
  string(REGEX REPLACE "[^A-Za-z0-9_]" "_" stem "${header}")
  set(unit "${zarc_generated_dir}/c_${stem}.c")
  file(WRITE "${unit}" "/* Generated: installed header self-containment. */\n#include \"zarc/${header}\"\n")
  list(APPEND zarc_generated_units "${unit}")
endforeach()
foreach(header IN LISTS zarc_installed_cpp_headers)
  string(REGEX REPLACE "[^A-Za-z0-9_]" "_" stem "${header}")
  set(unit "${zarc_generated_dir}/cpp_${stem}.cpp")
  file(WRITE "${unit}" "// Generated: installed header self-containment.\n#include \"zarc/${header}\"\n")
  list(APPEND zarc_generated_units "${unit}")
endforeach()
list(LENGTH zarc_generated_units zarc_unit_count)

add_library(zarc_sdk_installed_headers STATIC ${zarc_generated_units})
target_link_libraries(zarc_sdk_installed_headers PRIVATE Zarc::native Zarc::execution)
set_target_properties(zarc_sdk_installed_headers PROPERTIES
  C_STANDARD 11 C_STANDARD_REQUIRED YES C_EXTENSIONS NO
  CXX_STANDARD 17 CXX_STANDARD_REQUIRED YES CXX_EXTENSIONS NO)
message(STATUS "install-surface consumer compiles ${zarc_unit_count} installed headers standalone from ${zarc_installed_header_dir}")

# A combined C++ TU additionally proves the four C++ headers coexist and the
# execution layer links into an executable.
set(zarc_cpp_includes "")
foreach(header IN LISTS zarc_installed_cpp_headers)
  string(APPEND zarc_cpp_includes "#include \"zarc/${header}\"\n")
endforeach()
file(WRITE "${CMAKE_CURRENT_BINARY_DIR}/installed_cpp_headers.cpp"
  "// Generated: every C++ header the installed package delivers, in one TU.\n${zarc_cpp_includes}\nint main(){return 0;}\n")
add_executable(zarc_sdk_installed_cpp_headers "${CMAKE_CURRENT_BINARY_DIR}/installed_cpp_headers.cpp")
target_link_libraries(zarc_sdk_installed_cpp_headers PRIVATE Zarc::execution)
set_target_properties(zarc_sdk_installed_cpp_headers PROPERTIES
  CXX_STANDARD 17 CXX_STANDARD_REQUIRED YES CXX_EXTENSIONS NO)

enable_testing()
add_test(NAME sdk_selected_request_codec COMMAND zarc_sdk_consumer)
add_test(NAME sdk_execution_layer COMMAND zarc_sdk_consumer_execution)
add_test(NAME sdk_installed_cpp_headers COMMAND zarc_sdk_installed_cpp_headers)
