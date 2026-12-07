#include "pdf_reader.h"
#include <stdio.h>
#include <string.h>
static long get_size(const char *path) {
    FILE *f=fopen(path,"rb"); if(!f) return -1;
    if(fseek(f,0,SEEK_END)!=0) { fclose(f); return -1; }
    long n=ftell(f); fclose(f); return n;
}
void pdf_reader_close(pdf_reader_t *r) {
    if(!r) return;
    if(r->document) tspdf_reader_destroy(r->document);
    r->document=NULL; r->page_text=NULL; r->path[0]='\0';
    r->page_count=0; r->page_index=0;
}
pdf_reader_result_t pdf_reader_open(pdf_reader_t *r,const char *path,size_t page) {
    if(!r||!path) return PDF_READER_OPEN_FAILED;
    pdf_reader_close(r);
    size_t n=strlen(path); if(n>=sizeof r->path) return PDF_READER_OPEN_FAILED;
    long size=get_size(path); if(size<0) return PDF_READER_OPEN_FAILED;
    if(size>PDF_READER_MAX_FILE_BYTES) return PDF_READER_TOO_LARGE;
    memcpy(r->path,path,n+1); r->engine_error=TSPDF_OK;
    r->document=tspdf_reader_open_file(path,&r->engine_error);
    if(!r->document) return PDF_READER_PARSE_FAILED;
    r->page_count=tspdf_reader_page_count(r->document);
    if(!r->page_count) { pdf_reader_close(r); return PDF_READER_NO_PAGES; }
    return pdf_reader_goto_page(r,page);
}
pdf_reader_result_t pdf_reader_goto_page(pdf_reader_t *r,size_t page) {
    if(!r||!r->path[0]) return PDF_READER_OPEN_FAILED;
    if(page>=r->page_count) return PDF_READER_PAGE_RANGE;
    if(r->document) tspdf_reader_destroy(r->document);
    r->document=NULL; r->page_text=NULL; r->engine_error=TSPDF_OK;
    r->document=tspdf_reader_open_file(r->path,&r->engine_error);
    if(!r->document) return PDF_READER_PARSE_FAILED;
    const char *text=tspdf_reader_page_text_layout(r->document,page,&r->engine_error);
    if(!text) { tspdf_reader_destroy(r->document); r->document=NULL; return PDF_READER_PAGE_FAILED; }
    r->page_index=page; r->page_text=text; return PDF_READER_OK;
}
const char *pdf_reader_result_message(pdf_reader_result_t r,TspdfError e) {
    switch(r) {
    case PDF_READER_OK:return "Ready";
    case PDF_READER_OPEN_FAILED:return "Could not open the PDF";
    case PDF_READER_TOO_LARGE:return "PDF exceeds the 2 MB limit";
    case PDF_READER_PARSE_FAILED: case PDF_READER_PAGE_FAILED:return tspdf_error_string(e);
    case PDF_READER_NO_PAGES:return "No pages found";
    case PDF_READER_PAGE_RANGE:return "Page number is out of range";
    default:return "Unknown PDF error";
    }
}
