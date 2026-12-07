#ifndef CG50PDF_PDF_DOCUMENT_H
#define CG50PDF_PDF_DOCUMENT_H

#define PDF_DOCUMENT_PATH_MAX 256

typedef enum {
    PDF_DOCUMENT_OK = 0,
    PDF_DOCUMENT_OPEN_FAILED,
    PDF_DOCUMENT_TOO_SMALL,
    PDF_DOCUMENT_INVALID_HEADER,
    PDF_DOCUMENT_IO_ERROR,
    PDF_DOCUMENT_PATH_TOO_LONG,
} pdf_document_result_t;

typedef struct {
    char path[PDF_DOCUMENT_PATH_MAX];
    char version[4];
    long file_size;
    long header_offset;
} pdf_document_t;

/* Open a PDF and validate its header without loading the document into RAM. */
pdf_document_result_t pdf_document_open(const char *path,
    pdf_document_t *document);

const char *pdf_document_result_message(pdf_document_result_t result);

#endif
