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

execute_process(
    COMMAND make update
    WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/cycles"
    RESULT_VARIABLE MAKE_UPDATE_RESULT
)

add_subdirectory(cycles)
add_subdirectory(houdini)