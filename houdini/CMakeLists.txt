
set(HYTHON_EXECUTABLE "${HOUDINI_ROOT}/bin/hython")

if(WIN32)
  set(HYTHON_EXECUTABLE "${HOUDINI_ROOT}/bin/hython.exe")
endif()

install(FILES "${CMAKE_CURRENT_SOURCE_DIR}/UsdRenderers.json" DESTINATION "houdini")
install(FILES "${CMAKE_CURRENT_SOURCE_DIR}/MainMenuCommon.xml" DESTINATION "houdini")

install(DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/icons/" DESTINATION "houdini/icons")
install(DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/toolbar/" DESTINATION "houdini/toolbar")
install(DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/scripts/python/cycles/" DESTINATION "houdini/scripts/python/cycles")

install(CODE "
  set(ENV{HOUDINI_PACKAGE_DIR}
      \"\${CMAKE_INSTALL_PREFIX}/houdini/packages;&ENV{HOUDINI_PATH}\"
  )

  file(MAKE_DIRECTORY \"\${CMAKE_INSTALL_PREFIX}/houdini/otls\")

  execute_process(
      COMMAND \"${HYTHON_EXECUTABLE}\"
              \"${CMAKE_CURRENT_SOURCE_DIR}/scripts/rendersettings.py\"
              \"\${CMAKE_INSTALL_PREFIX}/houdini/otls\"
      RESULT_VARIABLE result
  )

  if(NOT result EQUAL 0)
      message(FATAL_ERROR
          \"rendersettings.py failed during install\"
      )
  endif()
")