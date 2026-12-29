# SPDX-FileCopyrightText: 2026 Christopher Hosken
# SPDX-FileCopyrightText: 2026 Devanshu Tak
#
# SPDX-License-Identifier: Apache-2.0

#####################################################################
# Houdini integration: package, renderer registration and shader nodes
#####################################################################

# Package file that adds the Cycles installation to the Houdini path.
configure_file(
  ${CMAKE_CURRENT_SOURCE_DIR}/packages/cycles.json.in
  ${CMAKE_CURRENT_BINARY_DIR}/packages/cycles.json
  @ONLY
)
delayed_install("${CMAKE_CURRENT_BINARY_DIR}/packages" "cycles.json" "${CMAKE_INSTALL_PREFIX}/houdini/packages")

# Register the delegate with Houdini, so it is listed in Solaris and husk.
delayed_install("${CMAKE_CURRENT_SOURCE_DIR}" "UsdRenderers.json" "${CMAKE_INSTALL_PREFIX}/houdini")

install(DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}/icons/ DESTINATION houdini/icons)
install(DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}/toolbar/ DESTINATION houdini/toolbar)
# Light Mixer and Classic pane tabs share the package's HOUDINI_PATH.
install(DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}/python_panels/ DESTINATION houdini/python_panels)
# External application extractors live in separate feature directories.
install(DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/scripts/" DESTINATION houdini/scripts OPTIONAL
        PATTERN "__pycache__" EXCLUDE PATTERN "*.pyc" EXCLUDE)
# Python modules of the shelf tools and node menu entries (Houdini adds pythonX.Ylibs to sys.path).
install(DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}/python3.13libs/ DESTINATION houdini/python3.13libs
        PATTERN "__pycache__" EXCLUDE)
install(FILES ${CMAKE_CURRENT_SOURCE_DIR}/OPmenu.xml
              ${CMAKE_CURRENT_SOURCE_DIR}/MainMenuCommon.xml
        DESTINATION houdini)
# Preset packs of the Cycles Render Settings LOP's Extra Render Vars (python3.13libs/cycles_lpe.py).
install(DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}/lpe_presets/ DESTINATION houdini/lpe_presets)
# Shader translator for the Cycles shader nodes, found through the package's HOUDINI_PATH.
install(DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}/husdplugins/ DESTINATION houdini/husdplugins)
# Export script of the .blend import. It runs inside Blender, not in Houdini, and reads the node
# table that shader2hda.py writes next to it.
install(DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}/blender/ DESTINATION houdini/blender)
# Blender's studio HDRIs (CC0, see their license.txt) for the viewport's Dome Light Only. The
# delegate finds them next to shader_defaults.json, in its resource root.
install(DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}/studiolights/ DESTINATION studiolights)

# The Cycles Script node compiles OSL shaders with oslc to read their parameters.
if(WITH_CYCLES_OSL AND OSL_COMPILER)
  install(PROGRAMS ${OSL_COMPILER} DESTINATION houdini/bin)
endif()

#####################################################################
# Shader node registry dump, used to generate a VOP HDA per Cycles shader node
#####################################################################

set(LIB
  cycles_session
  cycles_scene
  cycles_device
  cycles_kernel
  cycles_bvh
  cycles_subd
  cycles_integrator
  cycles_graph
  cycles_util
)
if(WITH_CYCLES_OSL)
  list(APPEND LIB cycles_kernel_osl)
endif()
cycles_external_libraries_append(LIB)

# With the delegate's own shader nodes, expanded into Cycles nodes by the translator.
add_executable(shaders_node_dump src/shaders.cpp
  ${CYCLES_HYDRA_SOURCE_DIR}/dome_texture.cpp ${CYCLES_HYDRA_SOURCE_DIR}/outline.cpp
  ${CYCLES_HYDRA_SOURCE_DIR}/parallax_occlusion.cpp)
target_include_directories(shaders_node_dump PRIVATE ${CYCLES_HYDRA_SOURCE_DIR}/..)
target_link_libraries(shaders_node_dump PRIVATE ${LIB})
target_compile_definitions(shaders_node_dump PRIVATE $<$<CXX_COMPILER_ID:MSVC>:NOMINMAX=1>)

# Run the tool against Houdini's shared libraries, which it links against.
if(WIN32)
  list(JOIN PLATFORM_BUNDLED_LIBRARY_DIRS ";" _bundled_dirs)
  if(WITH_CYCLES_DEVICE_ONEAPI)
    # The tool links the oneAPI kernel DLL, which stays in its build folder until install.
    string(APPEND _bundled_dirs ";${Cycles_BINARY_DIR}/src/kernel/device/oneapi")
  endif()
  set(_shaders_node_dump_env "PATH=${HOUDINI_ROOT}/bin;${_bundled_dirs}")
  unset(_bundled_dirs)
elseif(APPLE)
  set(_shaders_node_dump_env "DYLD_LIBRARY_PATH=${HOUDINI_ROOT}/Frameworks/Houdini.framework/Libraries")
else()
  set(_shaders_node_dump_env "LD_LIBRARY_PATH=${HOUDINI_ROOT}/dsolib:$ENV{LD_LIBRARY_PATH}")
endif()

add_custom_command(
  OUTPUT ${CMAKE_CURRENT_BINARY_DIR}/shader_nodes.json
         ${CMAKE_CURRENT_BINARY_DIR}/render_settings.json
  COMMAND ${CMAKE_COMMAND} -E env "${_shaders_node_dump_env}" $<TARGET_FILE:shaders_node_dump>
  DEPENDS shaders_node_dump
  WORKING_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}
  COMMENT "Dumping Cycles shader nodes and render settings"
  VERBATIM
)
add_custom_target(shaders_node_dump_json ALL DEPENDS
  ${CMAKE_CURRENT_BINARY_DIR}/shader_nodes.json
  ${CMAKE_CURRENT_BINARY_DIR}/render_settings.json
)
unset(_shaders_node_dump_env)

# Generate the HDAs and render settings UI with hython at install time, as this requires a
# Houdini license.
if(WIN32)
  set(HYTHON_EXECUTABLE "${HOUDINI_ROOT}/bin/hython.exe")
elseif(APPLE)
  set(HYTHON_EXECUTABLE "${HOUDINI_ROOT}/Frameworks/Houdini.framework/Resources/bin/hython")
else()
  set(HYTHON_EXECUTABLE "${HOUDINI_ROOT}/bin/hython")
endif()

# The worker launches an external renderer via HCYCLES_STANDALONE or the ROP's
# executable parameter. Keep its libraries off Houdini's search path.
option(WITH_HOUDINI_CLASSIC_ROP "Generate the Cycles Classic output driver" ON)
if(WITH_HOUDINI_CLASSIC_ROP AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/classic_rop.py")
  install(CODE "
    message(STATUS \"Generating Cycles Classic ROP\")
    execute_process(
      COMMAND \"${HYTHON_EXECUTABLE}\"
              \"${CMAKE_CURRENT_SOURCE_DIR}/src/classic_rop.py\"
              --hda-install-dir \"\${CMAKE_INSTALL_PREFIX}/houdini/otls\"
      RESULT_VARIABLE _classic_result
    )
    if(NOT _classic_result STREQUAL \"0\")
      message(WARNING \"classic_rop.py failed: \${_classic_result}\")
    endif()
  ")
endif()

# Builds without DLSS (the shareable zip) show no DLSS in the UI: its name is an NVIDIA mark.
if(NOT (WITH_DLSS AND DLSS_FOUND))
  set(_no_dlss --no-dlss)
endif()

install(CODE "
  message(STATUS \"Generating Cycles shader HDAs\")
  execute_process(
    COMMAND \"${HYTHON_EXECUTABLE}\"
            \"${CMAKE_CURRENT_SOURCE_DIR}/src/shader2hda.py\"
            --json \"${CMAKE_CURRENT_BINARY_DIR}/shader_nodes.json\"
            --hda-install-dir \"\${CMAKE_INSTALL_PREFIX}/houdini/otls\"
            --layouts \"${CMAKE_CURRENT_SOURCE_DIR}/blender_node_layouts.json\"
            --defaults-out \"\${CMAKE_INSTALL_PREFIX}/shader_defaults.json\"
            --blender-table-out \"\${CMAKE_INSTALL_PREFIX}/houdini/blender/blender_nodes.json\"
    RESULT_VARIABLE _hda_result
  )
  if(NOT _hda_result EQUAL 0)
    message(WARNING \"shader2hda.py failed with exit code \${_hda_result}\")
  endif()

  message(STATUS \"Generating Cycles render settings UI\")
  execute_process(
    COMMAND \"${HYTHON_EXECUTABLE}\"
            \"${CMAKE_CURRENT_SOURCE_DIR}/src/rendersettings2ds.py\"
            --json \"${CMAKE_CURRENT_BINARY_DIR}/render_settings.json\"
            --ds-install-dir \"\${CMAKE_INSTALL_PREFIX}/houdini/soho/parameters\"
            ${_no_dlss}
    RESULT_VARIABLE _ds_result
  )
  if(NOT _ds_result EQUAL 0)
    message(WARNING \"rendersettings2ds.py failed with exit code \${_ds_result}\")
  endif()

  message(STATUS \"Generating Cycles Render Settings LOP\")
  execute_process(
    COMMAND \"${HYTHON_EXECUTABLE}\"
            \"${CMAKE_CURRENT_SOURCE_DIR}/src/cyclesrendersettings2hda.py\"
            --json \"${CMAKE_CURRENT_BINARY_DIR}/render_settings.json\"
            --ds-dir \"\${CMAKE_INSTALL_PREFIX}/houdini/soho/parameters\"
            --hda-install-dir \"\${CMAKE_INSTALL_PREFIX}/houdini/otls\"
            ${_no_dlss}
    RESULT_VARIABLE _lop_result
  )
  if(NOT _lop_result EQUAL 0)
    message(WARNING \"cyclesrendersettings2hda.py failed with exit code \${_lop_result}\")
  endif()

  message(STATUS \"Generating Cycles Script node\")
  execute_process(
    COMMAND \"${HYTHON_EXECUTABLE}\"
            \"${CMAKE_CURRENT_SOURCE_DIR}/src/script2hda.py\"
            --hda-install-dir \"\${CMAKE_INSTALL_PREFIX}/houdini/otls\"
    RESULT_VARIABLE _script_result
  )
  if(NOT _script_result EQUAL 0)
    message(WARNING \"script2hda.py failed with exit code \${_script_result}\")
  endif()

  message(STATUS \"Generating Cycles Sun & Sky LOP\")
  execute_process(
    COMMAND \"${HYTHON_EXECUTABLE}\"
            \"${CMAKE_CURRENT_SOURCE_DIR}/src/cyclessky2hda.py\"
            --hda-install-dir \"\${CMAKE_INSTALL_PREFIX}/houdini/otls\"
    RESULT_VARIABLE _sky_result
  )
  if(NOT _sky_result EQUAL 0)
    message(WARNING \"cyclessky2hda.py failed with exit code \${_sky_result}\")
  endif()

  message(STATUS \"Generating Cycles World LOP\")
  execute_process(
    COMMAND \"${HYTHON_EXECUTABLE}\"
            \"${CMAKE_CURRENT_SOURCE_DIR}/src/cyclesworld2hda.py\"
            --hda-install-dir \"\${CMAKE_INSTALL_PREFIX}/houdini/otls\"
    RESULT_VARIABLE _world_result
  )
  if(NOT _world_result EQUAL 0)
    message(WARNING \"cyclesworld2hda.py failed with exit code \${_world_result}\")
  endif()

  message(STATUS \"Generating Cycles Brushed Metal LOP\")
  execute_process(
    COMMAND \"${HYTHON_EXECUTABLE}\"
            \"${CMAKE_CURRENT_SOURCE_DIR}/src/cyclesbrushedmetal2hda.py\"
            --hda-install-dir \"\${CMAKE_INSTALL_PREFIX}/houdini/otls\"
    RESULT_VARIABLE _brushed_result
  )
  if(NOT _brushed_result EQUAL 0)
    message(WARNING \"cyclesbrushedmetal2hda.py failed with exit code \${_brushed_result}\")
  endif()

  message(STATUS \"Generating Cycles Camera Glass LOP\")
  execute_process(
    COMMAND \"${HYTHON_EXECUTABLE}\"
            \"${CMAKE_CURRENT_SOURCE_DIR}/src/cyclescameraglass2hda.py\"
            --hda-install-dir \"\${CMAKE_INSTALL_PREFIX}/houdini/otls\"
    RESULT_VARIABLE _glass_result
  )
  if(NOT _glass_result EQUAL 0)
    message(WARNING \"cyclescameraglass2hda.py failed with exit code \${_glass_result}\")
  endif()

  message(STATUS \"Generating Cycles Water LOP\")
  execute_process(
    COMMAND \"${HYTHON_EXECUTABLE}\"
            \"${CMAKE_CURRENT_SOURCE_DIR}/src/cycleswater2hda.py\"
            --hda-install-dir \"\${CMAKE_INSTALL_PREFIX}/houdini/otls\"
    RESULT_VARIABLE _water_result
  )
  if(NOT _water_result EQUAL 0)
    message(WARNING \"cycleswater2hda.py failed with exit code \${_water_result}\")
  endif()

  message(STATUS \"Generating Cycles Decal LOP\")
  execute_process(
    COMMAND \"${HYTHON_EXECUTABLE}\"
            \"${CMAKE_CURRENT_SOURCE_DIR}/src/cyclesdecal2hda.py\"
            --hda-install-dir \"\${CMAKE_INSTALL_PREFIX}/houdini/otls\"
    RESULT_VARIABLE _decal_result
  )
  if(NOT _decal_result EQUAL 0)
    message(WARNING \"cyclesdecal2hda.py failed with exit code \${_decal_result}\")
  endif()

  message(STATUS \"Generating Cycles Cryptomatte Properties COP\")
  execute_process(
    COMMAND \"${HYTHON_EXECUTABLE}\"
            \"${CMAKE_CURRENT_SOURCE_DIR}/src/cyclescryptomatte2hda.py\"
            --hda-install-dir \"\${CMAKE_INSTALL_PREFIX}/houdini/otls\"
    RESULT_VARIABLE _crypto_result
  )
  if(NOT _crypto_result EQUAL 0)
    message(WARNING \"cyclescryptomatte2hda.py failed with exit code \${_crypto_result}\")
  endif()

  # Houdini backs up an HDA file on every edit of its definition; the generators make hundreds.
  file(REMOVE_RECURSE \"\${CMAKE_INSTALL_PREFIX}/houdini/otls/backup\")
")
unset(_no_dlss)
