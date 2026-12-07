#include <gint/display.h>
#include <gint/keyboard.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "pdf/pdf_reader.h"
#include "storage/file_browser.h"

typedef enum { HOME, FILES, READER, JUMP, ERROR_SCREEN } screen_t;
static char root[FB_PATH_MAX], files[FB_MAX_FILES][FB_NAME_MAX];
static int count, selected, scroll, text_scroll, jump_len;
static char jump_text[6], error_text[72];
static pdf_reader_t pdf;
static size_t bookmark_page;
static int bookmark_valid;
static char bookmark_file[FB_PATH_MAX];

static void header(const char *s) {
    drect(0,0,DWIDTH-1,27,C_RGB(8,18,32)); dtext(10,8,C_WHITE,s);
    dline(0,28,DWIDTH-1,28,C_BLUE);
}
static void footer(const char *a,const char *b) {
    dline(0,199,DWIDTH-1,199,C_WHITE); dtext(8,207,C_BLACK,a);
    dtext(260,207,C_BLACK,b);
}
static void home(void) {
    dclear(C_WHITE); header("CG50 PDF READER");
    drect(12,45,DWIDTH-13,132,C_RGB(25,32,42));
    dtext(25,58,C_WHITE,"Read PDF files on your fx-CG50");
    dtext(25,79,C_WHITE,"Open original .pdf files from storage.");
    dtext(25,101,C_WHITE,"No page-photo conversion.");
    dtext(15,151,C_BLACK,"Text-based PDF reading with page navigation.");
    dtext(15,169,C_BLACK,"Scans and page graphics are not rendered yet.");
    footer("EXE  Browse PDFs","EXIT  Quit"); dupdate();
}
static void list_screen(void) {
    dclear(C_WHITE); header("PDF FILES");
    dtext(8,36,C_BLACK,root);
    if(count<=0) {
        dtext(12,80,C_BLACK,count<0?"Storage unavailable":"No PDF files found");
        dtext(12,99,C_BLACK,"Copy PDFs to the calculator storage root.");
    } else {
        for(int i=scroll;i<count && i<scroll+11;i++) {
            int y=54+(i-scroll)*13;
            if(i==selected) { drect(5,y-2,DWIDTH-6,y+10,C_RGB(8,22,34)); dtext(12,y,C_WHITE,">"); dtext(25,y,C_WHITE,files[i]); }
            else dtext(25,y,C_BLACK,files[i]);
        }
    }
    footer("UP/DOWN Select","EXE Open"); dupdate();
}
static size_t line_count(const char *s) {
    size_t n=1; if(!s)return n; while(*s) { if(*s++=='\n')n++; } return n;
}
static const char *line_start(const char *s,size_t index) {
    while(s && *s && index) { if(*s++=='\n')index--; } return s?s:"";
}
static void reader_screen(void) {
    dclear(C_WHITE);
    char title[48]; snprintf(title,sizeof title,"PAGE %u / %u",(unsigned)(pdf.page_index+1),(unsigned)pdf.page_count);
    header(title);
    size_t lines=line_count(pdf.page_text);
    size_t max=lines>12?lines-12:0;
    if((size_t)text_scroll>max)text_scroll=(int)max;
    for(int i=0;i<12 && (size_t)(text_scroll+i)<lines;i++) {
        const char *p=line_start(pdf.page_text,(size_t)text_scroll+i);
        char line[51]; size_t j=0;
        while(p[j] && p[j]!='\n' && j<50) { unsigned char c=(unsigned char)p[j]; line[j]=(c>=32 && c<127)?(char)c:'?'; j++; }
        line[j]=0; dtext(7,37+i*13,C_BLACK,line);
    }
    char status[40]; snprintf(status,sizeof status,"Line %d / %u",text_scroll+1,(unsigned)lines);
    dtext(8,185,C_BLUE,status);
    footer("LEFT/RIGHT Page  UP/DOWN Scroll","F1 Jump"); dupdate();
}
static void error_screen(void) {
    dclear(C_WHITE); header("PDF READER ERROR");
    dtext(12,74,C_RED,error_text); dtext(12,98,C_BLACK,"Press EXIT to return.");
    footer("EXIT Back",""); dupdate();
}
static void load_bookmark(const char *name) {
    bookmark_valid=0; bookmark_page=0;
    FILE *f=fopen(bookmark_file,"r"); if(!f)return;
    char saved[FB_NAME_MAX]; unsigned page;
    if(fscanf(f,"%79s %u",saved,&page)==2 && !strcmp(saved,name)) { bookmark_page=page; bookmark_valid=1; }
    fclose(f);
}
static void save_bookmark(void) {
    FILE *f=fopen(bookmark_file,"w"); if(!f)return;
    fprintf(f,"%s %u\n",files[selected],(unsigned)pdf.page_index); fclose(f);
}
static int open_selected(size_t page) {
    char path[PDF_READER_PATH_MAX];
    if(file_browser_make_path(path,sizeof path,root,files[selected])) return PDF_READER_OPEN_FAILED;
    return pdf_reader_open(&pdf,path,page);
}
static int digit(int k) {
    switch(k) {
    case KEY_0:return 0; case KEY_1:return 1; case KEY_2:return 2;
    case KEY_3:return 3; case KEY_4:return 4; case KEY_5:return 5;
    case KEY_6:return 6; case KEY_7:return 7; case KEY_8:return 8;
    case KEY_9:return 9; default:return -1;
    }
}
int main(void) {
    screen_t screen=HOME; memset(&pdf,0,sizeof pdf); home();
    while(1) {
        int key=getkey().key;
        if(screen==HOME) {
            if(key==KEY_EXIT)break;
            if(key==KEY_EXE) {
                count=file_browser_scan(root,files); selected=scroll=0;
                snprintf(bookmark_file,sizeof bookmark_file,"%s/CG50PDF.BMK",root);
                screen=FILES; list_screen();
            }
        } else if(screen==FILES) {
            if(key==KEY_EXIT) {screen=HOME;home();}
            else if(count>0 && key==KEY_UP && selected>0) {selected--;if(selected<scroll)scroll--;list_screen();}
            else if(count>0 && key==KEY_DOWN && selected+1<count) {selected++;if(selected>=scroll+11)scroll++;list_screen();}
            else if(count>0 && key==KEY_EXE) {
                load_bookmark(files[selected]);
                size_t start=bookmark_valid?bookmark_page:0;
                int r=open_selected(start);
                if(r!=PDF_READER_OK && start!=0) r=open_selected(0);
                if(r==PDF_READER_OK) {text_scroll=0;screen=READER;reader_screen();}
                else {snprintf(error_text,sizeof error_text,"%s",pdf_reader_result_message((pdf_reader_result_t)r,pdf.engine_error));screen=ERROR_SCREEN;error_screen();}
            }
        } else if(screen==READER) {
            if(key==KEY_EXIT) {save_bookmark();pdf_reader_close(&pdf);screen=FILES;list_screen();}
            else if(key==KEY_LEFT || key==KEY_RIGHT) {
                size_t next=pdf.page_index;
                if(key==KEY_LEFT && next)next--;
                if(key==KEY_RIGHT && next+1<pdf.page_count)next++;
                if(next!=pdf.page_index) {
                    int r=pdf_reader_goto_page(&pdf,next);
                    if(r==PDF_READER_OK)text_scroll=0;
                    else snprintf(error_text,sizeof error_text,"%s",pdf_reader_result_message((pdf_reader_result_t)r,pdf.engine_error));
                    if(r==PDF_READER_OK)reader_screen();else {screen=ERROR_SCREEN;error_screen();}
                }
            } else if(key==KEY_UP) {if(text_scroll>0)text_scroll--;reader_screen();}
            else if(key==KEY_DOWN) {text_scroll++;reader_screen();}
            else if(key==KEY_F1) {jump_len=0;jump_text[0]=0;screen=JUMP;dclear(C_WHITE);header("GO TO PAGE");dtext(12,70,C_BLACK,"Enter page number:");dtext(12,96,C_BLUE,jump_text);footer("EXE Confirm  EXIT Cancel","");dupdate();}
        } else if(screen==JUMP) {
            if(key==KEY_EXIT) {screen=READER;reader_screen();}
            else if(key==KEY_DEL) {jump_len=0;jump_text[0]=0;}
            else if(key==KEY_EXE && jump_len) {
                unsigned long p=strtoul(jump_text,NULL,10);
                if(p>0 && p<=pdf.page_count) {
                    int r=pdf_reader_goto_page(&pdf,(size_t)(p-1));
                    if(r==PDF_READER_OK) {text_scroll=0;screen=READER;reader_screen();}
                    else {snprintf(error_text,sizeof error_text,"%s",pdf_reader_result_message((pdf_reader_result_t)r,pdf.engine_error));screen=ERROR_SCREEN;error_screen();}
                }
            } else {
                int n=digit(key); if(n>=0 && jump_len<5) {jump_text[jump_len++]=(char)('0'+n);jump_text[jump_len]=0;}
            }
            if(screen==JUMP) {dclear(C_WHITE);header("GO TO PAGE");dtext(12,70,C_BLACK,"Enter page number:");dtext(12,96,C_BLUE,jump_text);footer("EXE Confirm  EXIT Cancel","");dupdate();}
        } else if(screen==ERROR_SCREEN) {
            if(key==KEY_EXIT) {screen=pdf.document?READER:FILES;if(screen==READER)reader_screen();else list_screen();}
        }
    }
    pdf_reader_close(&pdf); return 0;
}
