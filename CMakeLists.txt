cmake_minimum_required(VERSION 3.10)
project(hcycles)

set(HOUDINI_ROOT "" CACHE PATH "Path to Houdini installation")
if (NOT HOUDINI_ROOT OR NOT EXISTS "${HOUDINI_ROOT}")
    message(FATAL_ERROR "Set -DHOUDINI_ROOT=/path/to/houdini (e.g. C:/Program Files/Side Effects Software/Houdini 22.0.429)")
endif()

if (CMAKE_INSTALL_PREFIX_INITIALIZED_TO_DEFAULT)
    set(CMAKE_INSTALL_PREFIX "${CMAKE_CURRENT_SOURCE_DIR}/install" CACHE PATH "Installation path" FORCE)
    set(CMAKE_INSTALL_PREFIX_INITIALIZED_TO_DEFAULT FALSE)
endif()

# The Cycles libraries are not fetched here: `make update` would also pull the cycles submodule's branch.
# Run `make.bat update` (Windows) or `make update` once in the cycles folder, or link cycles/lib/<platform>.
if (NOT EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/cycles/src")
    message(FATAL_ERROR "The cycles submodule is missing: git submodule update --init cycles")
endif()

# The delegate adds this folder (package, shader nodes, render settings) to its own build.
set(CYCLES_HYDRA_HOUDINI_DIR "${CMAKE_CURRENT_SOURCE_DIR}/houdini")
add_subdirectory(cycles)

# The manual, next to the plugin (also in the shareable zip).
install(DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}/doc/ DESTINATION doc)
# Without DLSS (the shareable zip) the installed manual drops its DLSS parts: its name is an
# NVIDIA mark. The GitHub docs keep them, between <!--dlss--> and <!--/dlss--> markers.
get_directory_property(_cycles_definitions DIRECTORY cycles/src COMPILE_DEFINITIONS)
if(NOT "WITH_DLSS" IN_LIST _cycles_definitions)
  install(SCRIPT ${CMAKE_CURRENT_SOURCE_DIR}/cmake/strip_dlss_docs.cmake)
endif()
unset(_cycles_definitions)
