# SPDX-License-Identifier: Apache-2.0
cmake_minimum_required(VERSION 3.20)
project(zarc_flexray_event_probe LANGUAGES CXX)
find_package(SilKit CONFIG REQUIRED)
add_executable(zarc-flexray-event-probe main.cpp)
target_compile_features(zarc-flexray-event-probe PRIVATE cxx_std_17)
target_include_directories(zarc-flexray-event-probe PRIVATE
    "${CMAKE_CURRENT_SOURCE_DIR}/../../../src/runtime/core/bindings/flexray")
target_link_libraries(zarc-flexray-event-probe PRIVATE SilKit::SilKit)
