#include "../src/pdf/pdf_reader.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void)
{
    pdf_reader_t reader;
    memset(&reader, 0, sizeof reader);

    assert(pdf_reader_open(&reader, "tests/fixtures/minimal.pdf", 0)
        == PDF_READER_OK);
    assert(reader.document != NULL);
    assert(reader.page_count == 1);
    assert(reader.page_index == 0);
    assert(reader.page.kind == NPDF_VALUE_DICT);

    assert(pdf_reader_render_view(&reader, 380, 160) == PDF_READER_OK);
    assert(reader.render_width > 0 && reader.render_width <= 380);
    assert(reader.render_height > 0 && reader.render_height <= 160);
    assert(reader.render_stride >= (int)(reader.render_width * 2));
    assert((reader.render_stride & 3) == 0);
    assert(reader.render_data != NULL);

    pdf_reader_scroll_by_pixels(&reader, 120, 380, 160);
    assert(pdf_reader_render_view(&reader, 380, 160) == PDF_READER_OK);

    assert(pdf_reader_goto_page(&reader, 1) == PDF_READER_PAGE_RANGE);
    pdf_reader_close(&reader);
    assert(reader.document == NULL);
    assert(reader.file_data == NULL);
    assert(reader.render_data == NULL);

    assert(pdf_reader_open(&reader, "tests/fixtures/not-found.pdf", 0)
        == PDF_READER_OPEN_FAILED);
    pdf_reader_close(&reader);

    puts("PDF raster reader tests passed");
    return 0;
}
