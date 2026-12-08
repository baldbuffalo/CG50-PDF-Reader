#ifndef CG50PDF_PDF_READER_H
#define CG50PDF_PDF_READER_H

#include <stddef.h>
#include <stdint.h>
#include "npdf.h"

#define PDF_READER_PATH_MAX 256

typedef enum {
    PDF_READER_OK = 0,
    PDF_READER_OPEN_FAILED,
    PDF_READER_OUT_OF_MEMORY,
    PDF_READER_PARSE_FAILED,
    PDF_READER_NO_PAGES,
    PDF_READER_PAGE_FAILED,
    PDF_READER_PAGE_RANGE,
    PDF_READER_RENDER_FAILED
} pdf_reader_result_t;

typedef struct {
    npdf_document *document;
    npdf_value page;
    size_t file_size;
    void *source_handle;
    size_t source_cache_offset;
    size_t source_cache_size;
    uint8_t source_cache[4096];
    char path[PDF_READER_PATH_MAX];
    size_t page_count;
    size_t page_index;
    double page_box[4];
    double scroll_points;
    double render_scale;
    uint8_t *render_data;
    size_t render_capacity;
    uint32_t render_width;
    uint32_t render_height;
    int render_stride;
} pdf_reader_t;

/* The caller must zero-initialize the reader before its first open. */
pdf_reader_result_t pdf_reader_open(pdf_reader_t *reader,
    const char *path, size_t page);
pdf_reader_result_t pdf_reader_goto_page(pdf_reader_t *reader, size_t page);
pdf_reader_result_t pdf_reader_render_view(pdf_reader_t *reader,
    int width_px, int height_px);
void pdf_reader_scroll_by_pixels(pdf_reader_t *reader, int delta_pixels,
    int width_px, int height_px);
void pdf_reader_close(pdf_reader_t *reader);
const char *pdf_reader_result_message(pdf_reader_result_t result);

#endif
