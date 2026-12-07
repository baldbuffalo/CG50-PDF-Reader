#include <gint/display.h>
#include <gint/keyboard.h>

#include <stdio.h>
#include <string.h>

#include "pdf/pdf_document.h"
#include "storage/file_browser.h"

typedef enum {
    SCREEN_HOME = 0,
    SCREEN_FILES,
    SCREEN_DOCUMENT,
    SCREEN_ERROR,
} screen_t;

#define COLOR_BACKGROUND C_RGB(30, 30, 29)
#define COLOR_HEADER     C_RGB(2, 12, 23)
#define COLOR_ACCENT     C_RGB(8, 22, 31)
#define COLOR_MUTED      C_RGB(17, 20, 22)

static char storage_root[FB_PATH_MAX];
static char pdf_files[FB_MAX_FILES][FB_NAME_MAX];
static int pdf_file_count = 0;
static int selected_file = 0;
static int file_scroll = 0;
static pdf_document_t opened_document;
static char error_message[64];

static void draw_header(const char *title)
{
    drect(0, 0, DWIDTH - 1, 27, COLOR_HEADER);
    dtext(12, 8, C_WHITE, title);
    dline(0, 28, DWIDTH - 1, 28, C_BLUE);
}

static void draw_footer(const char *left, const char *right)
{
    dline(0, 199, DWIDTH - 1, 199, COLOR_MUTED);
    dtext(10, 207, C_BLACK, left);
    dtext(250, 207, C_BLACK, right);
}

static void draw_home(void)
{
    dclear(C_WHITE);
    draw_header("CG50 PDF READER");

    drect(14, 48, DWIDTH - 15, 137, COLOR_BACKGROUND);
    dtext(28, 62, C_WHITE, "Read PDF files on your calculator");
    dtext(28, 83, C_WHITE, "Documents stay in their original PDF format.");
    drect_border(27, 103, DWIDTH - 28, 128,
        COLOR_ACCENT, 1, C_BLUE);
    dtext(42, 113, C_WHITE, "OPEN A PDF");

    dtext(16, 155, C_BLACK, "Copy PDF files to calculator storage over USB.");
    dtext(16, 172, C_BLACK, "This development build validates PDF files;");
    dtext(16, 185, C_BLACK, "page rendering is the next implementation step.");
    draw_footer("EXE  Open PDF", "EXIT  Quit");
    dupdate();
}

static void draw_file_list(void)
{
    dclear(C_WHITE);
    draw_header("SELECT A PDF");

    char location[48];
    snprintf(location, sizeof location, "Storage: %.38s", storage_root);
    dtext(10, 36, C_BLACK, location);

    if(pdf_file_count < 0)
    {
        dtext(12, 76, C_RED, "Storage could not be opened.");
        dtext(12, 94, C_BLACK, "Reconnect the calculator in USB Flash mode.");
    }
    else if(pdf_file_count == 0)
    {
        dtext(12, 76, C_BLACK, "No PDF files found.");
        dtext(12, 94, C_BLACK, "Copy a .pdf file to storage root and retry.");
    }
    else
    {
        const int row_height = 13;
        const int visible_rows = 11;
        int last = file_scroll + visible_rows;
        if(last > pdf_file_count) last = pdf_file_count;

        for(int i = file_scroll; i < last; i++)
        {
            int row = i - file_scroll;
            int y = 55 + row * row_height;
            if(i == selected_file)
            {
                drect(7, y - 2, DWIDTH - 8, y + 10, COLOR_ACCENT);
                dtext(13, y, C_WHITE, "> ");
                dtext(27, y, C_WHITE, pdf_files[i]);
            }
            else
            {
                dtext(27, y, C_BLACK, pdf_files[i]);
            }
        }
    }

    draw_footer("UP/DOWN  Select", "EXE  Open");
    dupdate();
}

static void draw_document(void)
{
    dclear(C_WHITE);
    draw_header("PDF FILE CHECK");

    drect(10, 42, DWIDTH - 11, 179, COLOR_BACKGROUND);
    dtext(22, 54, C_WHITE, "Document:");
    dtext(22, 72, C_WHITE, opened_document.path);

    char line[64];
    snprintf(line, sizeof line, "PDF version: %s", opened_document.version);
    dtext(22, 102, C_WHITE, line);
    snprintf(line, sizeof line, "File size: %ld bytes", opened_document.file_size);
    dtext(22, 119, C_WHITE, line);
    snprintf(line, sizeof line, "Header offset: %ld", opened_document.header_offset);
    dtext(22, 136, C_WHITE, line);

    dtext(22, 158, C_GREEN, "PDF signature verified.");
    dtext(14, 185, C_BLACK, "The PDF page parser and renderer are not in this build yet.");
    draw_footer("EXIT  Back to files", "");
    dupdate();
}

static void draw_error(void)
{
    dclear(C_WHITE);
    draw_header("CANNOT OPEN PDF");
    dtext(14, 72, C_RED, error_message);
    dtext(14, 95, C_BLACK, "Choose another file or check the storage copy.");
    draw_footer("EXIT  Back to files", "");
    dupdate();
}

int main(void)
{
    screen_t screen = SCREEN_HOME;
    draw_home();

    while(1)
    {
        int key = getkey().key;

        if(screen == SCREEN_HOME)
        {
            if(key == KEY_EXE)
            {
                pdf_file_count = file_browser_scan(storage_root, pdf_files);
                selected_file = 0;
                file_scroll = 0;
                screen = SCREEN_FILES;
                draw_file_list();
            }
            else if(key == KEY_EXIT)
            {
                break;
            }
        }
        else if(screen == SCREEN_FILES)
        {
            if(key == KEY_EXIT)
            {
                screen = SCREEN_HOME;
                draw_home();
            }
            else if(pdf_file_count > 0 && key == KEY_UP)
            {
                if(selected_file > 0) selected_file--;
                if(selected_file < file_scroll) file_scroll = selected_file;
                draw_file_list();
            }
            else if(pdf_file_count > 0 && key == KEY_DOWN)
            {
                if(selected_file + 1 < pdf_file_count) selected_file++;
                if(selected_file >= file_scroll + 11) file_scroll++;
                draw_file_list();
            }
            else if(pdf_file_count > 0 && key == KEY_EXE)
            {
                char path[PDF_DOCUMENT_PATH_MAX];
                pdf_document_result_t result;

                if(file_browser_make_path(path, sizeof path,
                    storage_root, pdf_files[selected_file]) != 0)
                {
                    result = PDF_DOCUMENT_PATH_TOO_LONG;
                }
                else
                {
                    result = pdf_document_open(path, &opened_document);
                }

                if(result == PDF_DOCUMENT_OK)
                {
                    screen = SCREEN_DOCUMENT;
                    draw_document();
                }
                else
                {
                    snprintf(error_message, sizeof error_message, "%s",
                        pdf_document_result_message(result));
                    screen = SCREEN_ERROR;
                    draw_error();
                }
            }
        }
        else if(screen == SCREEN_DOCUMENT || screen == SCREEN_ERROR)
        {
            if(key == KEY_EXIT)
            {
                screen = SCREEN_FILES;
                draw_file_list();
            }
        }
    }

    return 0;
}
