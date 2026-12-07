#ifndef CG50PDF_PDF_READER_H
#define CG50PDF_PDF_READER_H
#include <stddef.h>
#include "tspdf.h"
#define PDF_READER_PATH_MAX 256
#define PDF_READER_MAX_FILE_BYTES (2L * 1024L * 1024L)
typedef enum { PDF_READER_OK=0, PDF_READER_OPEN_FAILED, PDF_READER_TOO_LARGE, PDF_READER_PARSE_FAILED, PDF_READER_NO_PAGES, PDF_READER_PAGE_FAILED, PDF_READER_PAGE_RANGE } pdf_reader_result_t;
typedef struct {
    TspdfReader *document;
    char path[PDF_READER_PATH_MAX];
    size_t page_count, page_index;
    const char *page_text;
    TspdfError engine_error;
} pdf_reader_t;
pdf_reader_result_t pdf_reader_open(pdf_reader_t *, const char *, size_t);
pdf_reader_result_t pdf_reader_goto_page(pdf_reader_t *, size_t);
void pdf_reader_close(pdf_reader_t *);
const char *pdf_reader_result_message(pdf_reader_result_t, TspdfError);
#endif
