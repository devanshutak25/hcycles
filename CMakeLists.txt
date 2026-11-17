cmake_minimum_required(VERSION 3.10)
project(hcycles)

set(HOUDINI_ROOT "" CACHE PATH "Path to Houdini installation")
if (NOT HOUDINI_ROOT OR NOT EXISTS "${HOUDINI_ROOT}")
    message(FATAL_ERROR "Set -DHOUDINI_ROOT=/path/to/houdini (e.g. /opt/hfs21.0)")
endif()

if (CMAKE_INSTALL_PREFIX_INITIALIZED_TO_DEFAULT)
    set(CMAKE_INSTALL_PREFIX "${CMAKE_CURRENT_SOURCE_DIR}/install" CACHE PATH "Installation path" FORCE)
    set(CMAKE_INSTALL_PREFIX_INITIALIZED_TO_DEFAULT FALSE)
endif()

# Fetch the precompiled libraries of Cycles, through its own wrapper: make.bat on Windows,
# where there is no `make`.
if (WIN32)
    set(CYCLES_MAKE_UPDATE "${CMAKE_CURRENT_SOURCE_DIR}/cycles/make.bat" update)
else()
    set(CYCLES_MAKE_UPDATE make update)
endif()
execute_process(
    COMMAND ${CYCLES_MAKE_UPDATE}
    WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/cycles"
    RESULT_VARIABLE MAKE_UPDATE_RESULT
)
if (NOT MAKE_UPDATE_RESULT EQUAL 0)
    message(FATAL_ERROR "Fetching the Cycles libraries failed (${MAKE_UPDATE_RESULT})")
endif()

add_subdirectory(cycles)
add_subdirectory(houdini)