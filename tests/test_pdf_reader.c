#include "../src/pdf/pdf_reader.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static int create_large_pdf(void)
{
    FILE *source = fopen("tests/fixtures/minimal.pdf", "rb");
    FILE *large = fopen("tests/.large-pdf.pdf", "wb");
    if(!source || !large)
    {
        if(source) fclose(source);
        if(large) fclose(large);
        return 0;
    }

    unsigned char buffer[4096];
    size_t total = 0;
    size_t count;
    while((count = fread(buffer, 1, sizeof buffer, source)) > 0)
    {
        if(fwrite(buffer, 1, count, large) != count)
        {
            fclose(source);
            fclose(large);
            return 0;
        }
        total += count;
    }
    if(ferror(source))
    {
        fclose(source);
        fclose(large);
        return 0;
    }
    fclose(source);

    memset(buffer, ' ', sizeof buffer);
    const size_t target_size = 2u * 1024u * 1024u + 4096u;
    while(total < target_size)
    {
        size_t amount = target_size - total;
        if(amount > sizeof buffer) amount = sizeof buffer;
        if(fwrite(buffer, 1, amount, large) != amount)
        {
            fclose(large);
            return 0;
        }
        total += amount;
    }

    return fclose(large) == 0;
}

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
    assert(reader.source_handle == NULL);
    assert(reader.render_data == NULL);

    assert(pdf_reader_open(&reader, "tests/fixtures/not-found.pdf", 0)
        == PDF_READER_OPEN_FAILED);
    pdf_reader_close(&reader);

    assert(create_large_pdf());
    assert(pdf_reader_open(&reader, "tests/.large-pdf.pdf", 0)
        == PDF_READER_OK);
    assert(reader.file_size > 2u * 1024u * 1024u);
    assert(reader.source_handle != NULL);
    assert(reader.source_cache_size > 0);
    assert(reader.source_cache_size <= sizeof reader.source_cache);
    assert(reader.source_cache_size < reader.file_size);
    assert(pdf_reader_render_view(&reader, 380, 160) == PDF_READER_OK);
    pdf_reader_close(&reader);
    assert(remove("tests/.large-pdf.pdf") == 0);

    puts("PDF raster reader tests passed");
    return 0;
}
