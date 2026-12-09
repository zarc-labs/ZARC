# SPDX-License-Identifier: MIT
cmake_minimum_required(VERSION 3.20)
project(zarc_package_consumer LANGUAGES C)

# A downstream consumer of the installed package: it uses only the exported
# target and the installed headers, never the source tree.
find_package(ZarcNative 5.0.0 EXACT REQUIRED CONFIG)

add_executable(zarc_package_consumer main.c)
target_link_libraries(zarc_package_consumer PRIVATE Zarc::native)
set_target_properties(zarc_package_consumer PROPERTIES
  C_STANDARD 11 C_STANDARD_REQUIRED YES C_EXTENSIONS NO)
