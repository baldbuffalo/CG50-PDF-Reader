cmake_minimum_required(VERSION 3.15)
project(CG50PDFReader C)
include(GenerateG3A)
find_package(Gint 2.9 REQUIRED)
set(TSPDF_DIR "${CMAKE_CURRENT_SOURCE_DIR}/.deps/tspdf/build/amalgamation")
if(NOT EXISTS "${TSPDF_DIR}/tspdf.c" OR NOT EXISTS "${TSPDF_DIR}/tspdf.h")
  message(FATAL_ERROR "PDF engine missing. Run sh scripts/bootstrap-pdf-engine.sh first.")
endif()
add_executable(cg50_pdf_reader
  src/main.c
  src/storage/file_browser.c
  src/pdf/pdf_document.c
  src/pdf/pdf_reader.c
  "${TSPDF_DIR}/tspdf.c"
)
target_include_directories(cg50_pdf_reader PRIVATE "${TSPDF_DIR}")
target_compile_features(cg50_pdf_reader PRIVATE c_std_11)
target_compile_options(cg50_pdf_reader PRIVATE -Wall -Wextra -Os -g -flto)
target_link_libraries(cg50_pdf_reader Gint::Gint m)
generate_g3a(TARGET cg50_pdf_reader OUTPUT "CG50PDF.g3a" NAME "PDF Reader" ICONS assets-cg/icon-uns.png assets-cg/icon-sel.png)
