# SPDX-License-Identifier: Apache-2.0
cmake_minimum_required(VERSION 3.20)
project(zarc_time_grant_probe LANGUAGES CXX)
find_package(SilKit CONFIG REQUIRED)
add_executable(zarc-time-grants main.cpp)
target_compile_features(zarc-time-grants PRIVATE cxx_std_17)
target_link_libraries(zarc-time-grants PRIVATE SilKit::SilKit)
