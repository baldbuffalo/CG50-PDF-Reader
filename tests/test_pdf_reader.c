#include "../src/pdf/pdf_reader.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
int main(void) {
    pdf_reader_t r; memset(&r,0,sizeof r);
    assert(pdf_reader_open(&r,"tests/fixtures/minimal.pdf",0)==PDF_READER_OK);
    assert(r.page_count==1 && r.page_index==0 && r.page_text);
    assert(strstr(r.page_text,"Hello CG50")!=NULL);
    assert(pdf_reader_goto_page(&r,1)==PDF_READER_PAGE_RANGE);
    pdf_reader_close(&r); assert(!r.document && !r.page_text);
    assert(pdf_reader_open(&r,"tests/fixtures/not-found.pdf",0)==PDF_READER_OPEN_FAILED);
    puts("PDF reader tests passed"); return 0;
}
