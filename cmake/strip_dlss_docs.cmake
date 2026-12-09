# SPDX-FileCopyrightText: 2026 Devanshu Tak
#
# SPDX-License-Identifier: Apache-2.0

# Install script of builds without DLSS: remove the DLSS parts of the installed manual, marked
# <!--dlss-->...<!--/dlss--> in doc/*.md. Markers on lines of their own wrap whole lines; inline
# markers wrap a part of a line, or start at the end of a line (a table row or list item ends
# before them), so <!--dlss--> at the end of a row and <!--/dlss--> at the end of the next one
# remove that row without breaking the table on GitHub.
#   cmake -DCMAKE_INSTALL_PREFIX=<install> -P strip_dlss_docs.cmake

# CMake regular expressions have no lazy match: the end marker becomes a character the docs lack.
string(ASCII 30 _end)
file(GLOB _docs "${CMAKE_INSTALL_PREFIX}/doc/*.md")
foreach(_doc ${_docs})
  file(READ "${_doc}" _text)
  # A line break in front, so a block at the start of the file starts after one too.
  string(REPLACE "<!--/dlss-->" "${_end}" _text "\n${_text}")
  string(REGEX REPLACE "\n<!--dlss-->\r?\n[^${_end}]*${_end}\r?\n" "\n" _text "${_text}")
  string(REGEX REPLACE "<!--dlss-->[^${_end}]*${_end}" "" _text "${_text}")
  string(SUBSTRING "${_text}" 1 -1 _text)
  if(_text MATCHES "<!--/?dlss-->|${_end}")
    message(FATAL_ERROR "Unbalanced <!--dlss--> markers in ${_doc}")
  endif()
  file(WRITE "${_doc}" "${_text}")
endforeach()
