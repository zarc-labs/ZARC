# SPDX-License-Identifier: MIT
cmake_minimum_required(VERSION 3.20)
project(zarc_sdk_consumer LANGUAGES C)
find_package(ZarcNative 5.0.0 EXACT CONFIG REQUIRED)
add_executable(zarc_sdk_consumer main.c)
target_link_libraries(zarc_sdk_consumer PRIVATE Zarc::native)
set_target_properties(zarc_sdk_consumer PROPERTIES C_STANDARD 11 C_STANDARD_REQUIRED YES C_EXTENSIONS NO)
enable_testing()
add_test(NAME sdk_selected_request_codec COMMAND zarc_sdk_consumer)
