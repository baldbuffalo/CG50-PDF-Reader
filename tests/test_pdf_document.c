#include "../src/pdf/pdf_document.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static void test_valid_pdf(void)
{
    pdf_document_t document;
    pdf_document_result_t result = pdf_document_open(
        "tests/fixtures/minimal.pdf", &document);

    assert(result == PDF_DOCUMENT_OK);
    assert(strcmp(document.version, "1.4") == 0);
    assert(document.file_size > 100);
    assert(document.header_offset == 0);
    assert(strcmp(document.path, "tests/fixtures/minimal.pdf") == 0);
}

static void test_header_after_preamble(void)
{
    pdf_document_t document;
    pdf_document_result_t result = pdf_document_open(
        "tests/fixtures/preamble.pdf", &document);

    assert(result == PDF_DOCUMENT_OK);
    assert(strcmp(document.version, "1.7") == 0);
    assert(document.header_offset == 18);
}

static void test_invalid_file(void)
{
    pdf_document_t document;
    pdf_document_result_t result = pdf_document_open(
        "tests/fixtures/not-a-pdf.txt", &document);
    assert(result == PDF_DOCUMENT_INVALID_HEADER);
}

static void test_missing_file(void)
{
    pdf_document_t document;
    pdf_document_result_t result = pdf_document_open(
        "tests/fixtures/does-not-exist.pdf", &document);
    assert(result == PDF_DOCUMENT_OPEN_FAILED);
}

static void test_long_path(void)
{
    pdf_document_t document;
    char path[PDF_DOCUMENT_PATH_MAX + 16];
    memset(path, 'a', sizeof path);
    path[sizeof path - 1] = '\0';
    assert(pdf_document_open(path, &document) == PDF_DOCUMENT_PATH_TOO_LONG);
}

int main(void)
{
    test_valid_pdf();
    test_header_after_preamble();
    test_invalid_file();
    test_missing_file();
    test_long_path();
    puts("PDF document tests passed.");
    return 0;
}
