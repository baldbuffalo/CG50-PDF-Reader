cmake_minimum_required(VERSION 3.15)
project(CG50PDFReader C)

include(GenerateG3A)
find_package(Gint 2.9 REQUIRED)

set(NANOPDF_DIR "${CMAKE_CURRENT_SOURCE_DIR}/.deps/nanopdf")
set(NANOPDF_FILE_SOURCE_PATCHED FALSE)
if(EXISTS "${NANOPDF_DIR}/npdf/internal/npdf-document.h")
  file(STRINGS "${NANOPDF_DIR}/npdf/internal/npdf-document.h"
    NANOPDF_FILE_SOURCE_MARKER REGEX "npdf_document_open_source")
  if(NANOPDF_FILE_SOURCE_MARKER)
    set(NANOPDF_FILE_SOURCE_PATCHED TRUE)
  endif()
endif()
if(NOT EXISTS "${NANOPDF_DIR}/npdf/npdf.h" OR NOT NANOPDF_FILE_SOURCE_PATCHED)
  message(STATUS "PDF renderer not found; downloading the pinned NanoPDF source...")
  execute_process(
    COMMAND sh "${CMAKE_CURRENT_SOURCE_DIR}/scripts/bootstrap-pdf-engine.sh"
    WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
    RESULT_VARIABLE PDF_ENGINE_BOOTSTRAP_RESULT
  )
  if(NOT PDF_ENGINE_BOOTSTRAP_RESULT EQUAL 0)
    message(FATAL_ERROR
      "Automatic PDF renderer setup failed (exit code ${PDF_ENGINE_BOOTSTRAP_RESULT}). "
      "Check that Git and network access are available, then rerun CMake."
    )
  endif()
endif()

if(NOT EXISTS "${NANOPDF_DIR}/npdf/npdf.h")
  message(FATAL_ERROR "PDF renderer setup completed but npdf/npdf.h is still missing.")
endif()

execute_process(
  COMMAND python3 "${CMAKE_CURRENT_SOURCE_DIR}/scripts/patch-nanopdf-page-count.py" "${NANOPDF_DIR}"
  WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
  RESULT_VARIABLE PDF_PAGE_COUNT_PATCH_RESULT
)
if(NOT PDF_PAGE_COUNT_PATCH_RESULT EQUAL 0)
  message(FATAL_ERROR "Could not apply the NanoPDF page-count memory optimization.")
endif()

execute_process(
  COMMAND python3 "${CMAKE_CURRENT_SOURCE_DIR}/scripts/patch-nanopdf-file-memory.py" "${NANOPDF_DIR}"
  WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
  RESULT_VARIABLE PDF_FILE_MEMORY_PATCH_RESULT
)
if(NOT PDF_FILE_MEMORY_PATCH_RESULT EQUAL 0)
  message(FATAL_ERROR "Could not apply the NanoPDF file-source memory optimization.")
endif()

# The patch supplies a weak no-op hook for host tests; the calculator UI
# overrides it with a screen-visible checkpoint implementation.
execute_process(
  COMMAND python3 "${CMAKE_CURRENT_SOURCE_DIR}/scripts/patch-nanopdf-open-debug.py" "${NANOPDF_DIR}"
  WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
  RESULT_VARIABLE PDF_OPEN_DEBUG_PATCH_RESULT
)
if(NOT PDF_OPEN_DEBUG_PATCH_RESULT EQUAL 0)
  message(FATAL_ERROR "Could not apply NanoPDF open-stage diagnostics.")
endif()

execute_process(
  COMMAND python3 "${CMAKE_CURRENT_SOURCE_DIR}/scripts/patch-nanopdf-xref-debug.py" "${NANOPDF_DIR}"
  WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
  RESULT_VARIABLE PDF_XREF_DEBUG_PATCH_RESULT
)
if(NOT PDF_XREF_DEBUG_PATCH_RESULT EQUAL 0)
  message(FATAL_ERROR "Could not apply classic-xref diagnostics.")
endif()

execute_process(
  COMMAND python3 "${CMAKE_CURRENT_SOURCE_DIR}/scripts/patch-nanopdf-xref-map-debug-v2.py" "${NANOPDF_DIR}"
  WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
  RESULT_VARIABLE PDF_XREF_MAP_DEBUG_PATCH_RESULT
)
if(NOT PDF_XREF_MAP_DEBUG_PATCH_RESULT EQUAL 0)
  message(FATAL_ERROR "Could not upgrade classic-xref map diagnostics.")
endif()


execute_process(
  COMMAND python3 "${CMAKE_CURRENT_SOURCE_DIR}/scripts/patch-nanopdf-xref-reserve.py" "${NANOPDF_DIR}"
  WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
  RESULT_VARIABLE PDF_XREF_RESERVE_PATCH_RESULT
)
if(NOT PDF_XREF_RESERVE_PATCH_RESULT EQUAL 0)
  message(FATAL_ERROR "Could not apply the NanoPDF xref map reservation.")
endif()

execute_process(
  COMMAND python3 "${CMAKE_CURRENT_SOURCE_DIR}/scripts/patch-nanopdf-xref-step-debug.py" "${NANOPDF_DIR}"
  WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
  RESULT_VARIABLE PDF_XREF_STEP_DEBUG_PATCH_RESULT
)
if(NOT PDF_XREF_STEP_DEBUG_PATCH_RESULT EQUAL 0)
  message(FATAL_ERROR "Could not apply focused NanoPDF xref row diagnostics.")
endif()
message(STATUS "NanoPDF calculator crash-stage diagnostics enabled.")

set(NANOPDF_C11_SOURCES
  "${NANOPDF_DIR}/npdf/internal/npdf-log.c"
  "${NANOPDF_DIR}/npdf/internal/npdf-stream.c"
  "${NANOPDF_DIR}/npdf/internal/npdf-imap.c"
  "${NANOPDF_DIR}/npdf/internal/npdf-object.c"
  "${NANOPDF_DIR}/npdf/internal/npdf-parser.c"
  "${NANOPDF_DIR}/npdf/internal/npdf-content.c"
  "${NANOPDF_DIR}/npdf/internal/npdf-filter.c"
  "${NANOPDF_DIR}/npdf/internal/npdf-flate.c"
  "${NANOPDF_DIR}/npdf/internal/npdf-ccitt.c"
  "${NANOPDF_DIR}/npdf/internal/npdf-cff.c"
  "${NANOPDF_DIR}/npdf/internal/npdf-dct.c"
  "${NANOPDF_DIR}/npdf/internal/npdf-image.c"
  "${NANOPDF_DIR}/npdf/internal/npdf-render.c"
  "${NANOPDF_DIR}/npdf/internal/npdf-color.c"
  "${NANOPDF_DIR}/npdf/internal/npdf-function.c"
  "${NANOPDF_DIR}/npdf/internal/npdf-type1.c"
  "${NANOPDF_DIR}/npdf/internal/npdf-security.c"
  "${NANOPDF_DIR}/npdf/internal/npdf-truetype.c"
  "${NANOPDF_DIR}/npdf/internal/npdf-writer.c"
  "${NANOPDF_DIR}/npdf/internal/npdf-text.c"
  "${NANOPDF_DIR}/npdf/internal/npdf-document.c"
  "${NANOPDF_DIR}/ncrypto/src/nc_aes.c"
  "${NANOPDF_DIR}/ncrypto/src/nc_hash.c"
  "${NANOPDF_DIR}/src/third_party/miniz.c"
)

add_library(nanopdf-c STATIC ${NANOPDF_C11_SOURCES})
target_include_directories(nanopdf-c
  PUBLIC "${NANOPDF_DIR}/npdf"
  PRIVATE
    "${NANOPDF_DIR}/npdf/internal"
    "${NANOPDF_DIR}/ncrypto/include"
    "${NANOPDF_DIR}/src/third_party"
)
target_compile_features(nanopdf-c PUBLIC c_std_11)
target_compile_definitions(nanopdf-c PRIVATE MINIZ_NO_TIME MINIZ_NO_STDIO MINIZ_NO_ARCHIVE_APIS MINIZ_NO_DEFLATE_APIS)
target_compile_options(nanopdf-c PRIVATE -Os -ffunction-sections -fdata-sections)
target_link_libraries(nanopdf-c PUBLIC m)

add_executable(cg50_pdf_reader
  src/main.c
  src/storage/file_browser.c
  src/pdf/pdf_reader.c
)
target_include_directories(cg50_pdf_reader PRIVATE
  "${NANOPDF_DIR}/npdf"
  "${NANOPDF_DIR}/npdf/internal"
  "${NANOPDF_DIR}/src/third_party"
)
target_compile_features(cg50_pdf_reader PRIVATE c_std_11)
target_compile_definitions(cg50_pdf_reader PRIVATE _DEFAULT_SOURCE)
target_compile_options(cg50_pdf_reader PRIVATE -Wall -Wextra -Os -g -flto -ffunction-sections -fdata-sections)
target_link_libraries(cg50_pdf_reader PRIVATE nanopdf-c Gint::Gint m)
generate_g3a(TARGET cg50_pdf_reader OUTPUT "CG50PDF.g3a" NAME "PDF Reader" ICONS assets-cg/icon-uns.png assets-cg/icon-sel.png)
