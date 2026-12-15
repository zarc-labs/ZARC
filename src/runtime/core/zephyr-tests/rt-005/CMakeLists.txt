# SPDX-License-Identifier: Apache-2.0
cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(zarc_rt_005)
find_package(Python3 REQUIRED COMPONENTS Interpreter)
target_include_directories(app PRIVATE ../../include)
target_sources(app PRIVATE src/main.c)
add_custom_target(zarc_rt005_audit ALL
  COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/audit_allocations.py
  --archive $<TARGET_FILE:app> --nm ${CMAKE_NM}
  --config ${CMAKE_BINARY_DIR}/zephyr/.config
  --report ${CMAKE_CURRENT_BINARY_DIR}/rt005-allocation-audit.json
  DEPENDS app
  VERBATIM)
