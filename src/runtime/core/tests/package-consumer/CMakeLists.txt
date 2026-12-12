# SPDX-License-Identifier: MIT
cmake_minimum_required(VERSION 3.20)
project(zarc_package_consumer LANGUAGES C)

# Consume only the newly installed package, never a source-tree target or an
# unrelated system package. Exercise both exported headers and a linked symbol.
if(NOT IS_DIRECTORY "${ZARC_NATIVE_PREFIX}")
  message(FATAL_ERROR "ZARC_NATIVE_PREFIX must name the installed package prefix")
endif()
find_package(ZarcNative 5.0.0 EXACT REQUIRED CONFIG
  PATHS "${ZARC_NATIVE_PREFIX}" NO_DEFAULT_PATH)

add_executable(zarc_package_consumer main.c)
target_link_libraries(zarc_package_consumer PRIVATE Zarc::native)
set_target_properties(zarc_package_consumer PROPERTIES
  C_STANDARD 11 C_STANDARD_REQUIRED YES C_EXTENSIONS NO)
if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(zarc_package_consumer PRIVATE -Wall -Wextra -Wpedantic -Werror)
endif()
enable_testing()
add_test(NAME installed_package_consumer COMMAND zarc_package_consumer)
set_tests_properties(installed_package_consumer PROPERTIES TIMEOUT 15)
