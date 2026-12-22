# SPDX-License-Identifier: Apache-2.0
cmake_minimum_required(VERSION 3.20)
project(zarc_package_consumer LANGUAGES C CXX)

# Consume only the newly installed package, never a source-tree target or an
# unrelated system package. Exercise both exported headers and a linked symbol.
if(NOT IS_DIRECTORY "${ZARC_NATIVE_PREFIX}")
  message(FATAL_ERROR "ZARC_NATIVE_PREFIX must name the installed package prefix")
endif()
find_package(ZarcNative 3.0.0 EXACT REQUIRED CONFIG
  PATHS "${ZARC_NATIVE_PREFIX}" NO_DEFAULT_PATH)

add_executable(zarc_package_consumer main.c)
target_link_libraries(zarc_package_consumer PRIVATE Zarc::native)
set_target_properties(zarc_package_consumer PROPERTIES
  C_STANDARD 11 C_STANDARD_REQUIRED YES C_EXTENSIONS NO)
if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(zarc_package_consumer PRIVATE -Wall -Wextra -Wpedantic -Werror)
endif()

# Same shared consumer unit as the package SDK consumer: reaches the C++
# execution layer through the installed include tree and links Zarc::execution.
add_executable(zarc_package_consumer_execution
  "${CMAKE_CURRENT_SOURCE_DIR}/../../sdk/consumer/execution.cpp")
target_link_libraries(zarc_package_consumer_execution PRIVATE Zarc::execution)
set_target_properties(zarc_package_consumer_execution PROPERTIES
  CXX_STANDARD 17 CXX_STANDARD_REQUIRED YES CXX_EXTENSIONS NO)
if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(zarc_package_consumer_execution PRIVATE -Wall -Wextra -Wpedantic)
endif()

enable_testing()
add_test(NAME installed_package_consumer COMMAND zarc_package_consumer)
set_tests_properties(installed_package_consumer PROPERTIES TIMEOUT 15)
add_test(NAME installed_package_execution COMMAND zarc_package_consumer_execution)
set_tests_properties(installed_package_execution PROPERTIES TIMEOUT 15)
