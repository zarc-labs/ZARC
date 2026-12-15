# SPDX-License-Identifier: Apache-2.0
cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(zarc_native_application)
find_package(Python3 REQUIRED COMPONENTS Interpreter)
get_filename_component(ZARC_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../../../.." ABSOLUTE)
set(ZARC_MANIFEST "${CMAKE_CURRENT_SOURCE_DIR}/native_configuration.json")
set(ZARC_GENERATED "${CMAKE_CURRENT_BINARY_DIR}/zarc_native_configuration.h")
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
  "${ZARC_MANIFEST}" "${ZARC_ROOT}/src/engineering/services/native_configuration.py"
  "${ZARC_ROOT}/src/engineering/services/composition.py")
execute_process(COMMAND ${CMAKE_COMMAND} -E env "PYTHONPATH=${ZARC_ROOT}/src"
  "${Python3_EXECUTABLE}" -m engineering.services.native_configuration
  "${ZARC_MANIFEST}" "${ZARC_GENERATED}" RESULT_VARIABLE ZARC_CONFIGURATION_RESULT)
if(NOT ZARC_CONFIGURATION_RESULT EQUAL 0)
  message(FATAL_ERROR "Native configuration admission failed")
endif()
target_include_directories(app PRIVATE ../../include "${CMAKE_CURRENT_BINARY_DIR}")
target_sources(app PRIVATE src/main.c ../../src/core.c ../../src/native_app.c ../../src/native_observation.c ../../src/native_queue.c
    ../../src/redundant_observation.c ../../src/replica_observation.c)
