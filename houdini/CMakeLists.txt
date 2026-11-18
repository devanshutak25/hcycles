if(WIN32)
    set(HYTHON_EXECUTABLE "${HOUDINI_ROOT}/bin/hython.exe")
    set(_sep ";")
else()
    set(HYTHON_EXECUTABLE "${HOUDINI_ROOT}/bin/hython")
    set(_sep ":")
endif()

install(FILES "${CMAKE_CURRENT_SOURCE_DIR}/UsdRenderers.json" DESTINATION "houdini")
install(FILES "${CMAKE_CURRENT_SOURCE_DIR}/MainMenuCommon.xml" DESTINATION "houdini")

install(DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/icons/" DESTINATION "houdini/icons")
install(DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/toolbar/" DESTINATION "houdini/toolbar")

set(_cycles_version_h "${CMAKE_SOURCE_DIR}/cycles/src/util/version.h")
file(STRINGS "${_cycles_version_h}" _ver_major_line REGEX "^#define CYCLES_VERSION_MAJOR[ \t]+[0-9]+")
file(STRINGS "${_cycles_version_h}" _ver_minor_line REGEX "^#define CYCLES_VERSION_MINOR[ \t]+[0-9]+")
string(REGEX REPLACE ".*CYCLES_VERSION_MAJOR[ \t]+([0-9]+).*" "\\1" CYCLES_VERSION_MAJOR "${_ver_major_line}")
string(REGEX REPLACE ".*CYCLES_VERSION_MINOR[ \t]+([0-9]+).*" "\\1" CYCLES_VERSION_MINOR "${_ver_minor_line}")

file(WRITE "${CMAKE_CURRENT_BINARY_DIR}/_version.py"
    "CYCLES_VERSION = \"${CYCLES_VERSION_MAJOR}.${CYCLES_VERSION_MINOR}\"\n"
)
  
install(DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/scripts/python/cycles/" DESTINATION "houdini/scripts/python/cycles"
    PATTERN "__pycache__" EXCLUDE
    PATTERN "*.pyc" EXCLUDE
)
install(FILES "${CMAKE_CURRENT_BINARY_DIR}/_version.py" DESTINATION "houdini/scripts/python/cycles")

install(CODE "
    set(ENV{HOUDINI_PATH} \"\${CMAKE_INSTALL_PREFIX}/houdini${_sep}&\")

    file(MAKE_DIRECTORY \"\${CMAKE_INSTALL_PREFIX}/houdini/otls\")

    foreach(script lop_cycles_rendersettings lop_cycles_standardrendervars lop_cycles_renderproducts lop_cycles_cryptomatte)
        execute_process(
            COMMAND \"${HYTHON_EXECUTABLE}\"
                    \"${CMAKE_CURRENT_SOURCE_DIR}/scripts/python/cycles/nodes/\${script}.py\"
                    \"\${CMAKE_INSTALL_PREFIX}/houdini/otls\"
            RESULT_VARIABLE result
        )

        if(NOT result EQUAL 0)
            message(FATAL_ERROR \"\${script}.py failed during install\")
        endif()
    endforeach()
")