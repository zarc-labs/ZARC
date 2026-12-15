# SPDX-License-Identifier: Apache-2.0
cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(zarc_rt_002)
find_package(Python3 REQUIRED COMPONENTS Interpreter)
set(ZARC_SOURCE ${CMAKE_CURRENT_SOURCE_DIR}/allocations.json)
set(ZARC_GENERATOR ${CMAKE_CURRENT_SOURCE_DIR}/../../../../engineering/platform/generate_runnable_allocations.py)
set(ZARC_HEADER ${CMAKE_CURRENT_BINARY_DIR}/generated/zarc_runnable_allocations.h)
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
  ${ZARC_SOURCE} ${ZARC_GENERATOR}
  ${CMAKE_CURRENT_SOURCE_DIR}/../../../../engineering/platform/runnable_allocations.py)
execute_process(COMMAND ${Python3_EXECUTABLE} ${ZARC_GENERATOR}
  --source ${ZARC_SOURCE} --header ${ZARC_HEADER}
  COMMAND_ERROR_IS_FATAL ANY)
target_include_directories(app PRIVATE ../../include ${CMAKE_CURRENT_BINARY_DIR}/generated)
target_sources(app PRIVATE src/main.c)
