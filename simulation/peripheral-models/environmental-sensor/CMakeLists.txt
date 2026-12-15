# SPDX-License-Identifier: Apache-2.0
cmake_minimum_required(VERSION 3.20)
project(zarc_environmental_candidate LANGUAGES C)
enable_testing()
set(core "${CMAKE_CURRENT_SOURCE_DIR}/../../../src/runtime/core")
add_executable(test_environmental environmental.c test_environmental.c
  "${core}/src/sensor_sample.c" "${core}/src/sample_admission.c")
target_include_directories(test_environmental PRIVATE "${core}/include")
set_target_properties(test_environmental PROPERTIES C_STANDARD 11 C_STANDARD_REQUIRED YES C_EXTENSIONS NO)
if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(test_environmental PRIVATE -Wall -Wextra -Wpedantic -Werror)
endif()
add_test(NAME environmental_candidate COMMAND test_environmental)
