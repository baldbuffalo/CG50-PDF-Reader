#include <gint/display.h>
#include <gint/image.h>
#include <gint/keyboard.h>
#include <gint/kmalloc.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "pdf/pdf_reader.h"
#include "storage/file_browser.h"

#define PDF_VIEW_X 8
#define PDF_VIEW_Y 32
#define PDF_VIEW_WIDTH (DWIDTH - 16)
#define PDF_VIEW_HEIGHT 160
#define PDF_LIST_ROWS 11

typedef enum { HOME, FILES, READER, JUMP, ERROR_SCREEN } screen_t;

static char root[FB_PATH_MAX];
static char files[FB_MAX_FILES][FB_PATH_MAX];
static int count, selected, scroll, jump_len;
static char jump_text[6], error_text[72];
static pdf_reader_t pdf;

/*
 * The fx-CG50 has 8 MiB of DRAM. Use only the hardware-verified region
 * 0x0C4E0000..0x0C7FFFFF (P1: 0x8C4E0000..0x8C800000).
 *
 * Do not include the lower DRAM range: it contains OS data, the add-in
 * stack/scratch area, and the OS sys_malloc heap. The top 3200 KiB region
 * is documented as untouched by the OS, apps, add-in launch, and boot.
 */
static kmalloc_arena_t pdf_extra_ram;

static int init_pdf_extra_ram(void)
{
    pdf_extra_ram.name = "pdf-extra-ram";
    pdf_extra_ram.start = (void *)(uintptr_t)0x8C4E0000u;
    pdf_extra_ram.end = (void *)(uintptr_t)0x8C800000u;
    pdf_extra_ram.is_default = 0; /* Input PDF bytes use this arena explicitly. */

    kmalloc_init_arena(&pdf_extra_ram, true);
    return kmalloc_add_arena(&pdf_extra_ram);
}
static char bookmark_file[FB_PATH_MAX];

static void header(const char *title)
{
    drect(0, 0, DWIDTH - 1, 27, C_RGB(8, 18, 32));
    dtext(10, 8, C_WHITE, title);
    dline(0, 28, DWIDTH - 1, 28, C_BLUE);
}

static void footer(const char *left, const char *right)
{
    dline(0, 199, DWIDTH - 1, 199, C_BLACK);
    dtext(8, 207, C_BLACK, left);
    if(right) dtext(260, 207, C_BLACK, right);
}

static void home(void)
{
    dclear(C_WHITE);
    header("CG50 PDF READER");
    drect(12, 45, DWIDTH - 13, 132, C_RGB(25, 32, 42));
    dtext(25, 58, C_WHITE, "View original PDF pages");
    dtext(25, 79, C_WHITE, "Text, images and page graphics");
    dtext(25, 101, C_WHITE, "Stay inside the original PDF file");
    dtext(15, 151, C_BLACK, "Searches all accessible calculator storage.");
    dtext(15, 169, C_BLACK, "No dedicated PDF folder is needed.");
    footer("EXE  Scan calculator memory", "EXIT  Quit");
    dupdate();
}

static const char *visible_path(const char *path)
{
    size_t length = strlen(path);
    if(length > 43) return path + length - 43;
    return path;
}

static void list_screen(void)
{
    dclear(C_WHITE);
    header("PDF LIBRARY");

    if(count < 0)
    {
        dtext(12, 78, C_RED, "Calculator storage is unavailable.");
    }
    else if(count == 0)
    {
        dtext(12, 78, C_BLACK, "No PDF files were found.");
        dtext(12, 98, C_BLACK, "Copy PDFs anywhere in calculator memory.");
    }
    else
    {
        char info[48];
        snprintf(info, sizeof info, "%d PDF file(s) found", count);
        dtext(8, 34, C_BLUE, info);
        for(int i = scroll; i < count && i < scroll + PDF_LIST_ROWS; i++)
        {
            int y = 52 + (i - scroll) * 13;
            const char *name = visible_path(files[i]);
            if(i == selected)
            {
                drect(5, y - 2, DWIDTH - 6, y + 10, C_RGB(8, 22, 34));
                dtext(12, y, C_WHITE, ">");
                dtext(25, y, C_WHITE, name);
            }
            else
            {
                dtext(25, y, C_BLACK, name);
            }
        }
        if(count == FB_MAX_FILES)
            dtext(8, 190, C_RED, "Showing first 128 matches.");
    }

    footer("UP/DOWN  Select", "EXE  Open");
    dupdate();
}

static void error_screen(void)
{
    dclear(C_WHITE);
    header("PDF READER");
    dtext(12, 74, C_RED, error_text);
    dtext(12, 98, C_BLACK, "Press EXIT to return.");
    footer("EXIT  Back", NULL);
    dupdate();
}

static int build_bookmark_path(void)
{
    int written;
    if(strcmp(root, "/") == 0)
        written = snprintf(bookmark_file, sizeof bookmark_file,
            "/CG50PDF.BMK");
    else
        written = snprintf(bookmark_file, sizeof bookmark_file,
            "%s/CG50PDF.BMK", root);
    return written >= 0 && (size_t)written < sizeof bookmark_file ? 0 : -1;
}

static int load_bookmark(const char *path, size_t *page)
{
    FILE *file = fopen(bookmark_file, "r");
    if(!file) return 0;

    char saved_path[FB_PATH_MAX];
    char saved_page[16];
    int valid = 0;

    if(fgets(saved_path, sizeof saved_path, file)
        && fgets(saved_page, sizeof saved_page, file))
    {
        saved_path[strcspn(saved_path, "\r\n")] = '\0';
        char *end = NULL;
        unsigned long value = strtoul(saved_page, &end, 10);
        if(strcmp(saved_path, path) == 0 && end != saved_page)
        {
            *page = (size_t)value;
            valid = 1;
        }
    }

    fclose(file);
    return valid;
}

static void save_bookmark(void)
{
    if(selected < 0 || selected >= count || !pdf.document) return;
    FILE *file = fopen(bookmark_file, "w");
    if(!file) return;
    fprintf(file, "%s\n%u\n", files[selected],
        (unsigned)(pdf.page_index + 1));
    fclose(file);
}

static int open_selected(size_t page)
{
    return pdf_reader_open(&pdf, files[selected], page);
}

static int draw_pdf_page(void)
{
    pdf_reader_result_t result = pdf_reader_render_view(&pdf,
        PDF_VIEW_WIDTH, PDF_VIEW_HEIGHT);
    if(result != PDF_READER_OK)
    {
        snprintf(error_text, sizeof error_text, "%s",
            pdf_reader_result_message(result));
        return -1;
    }

    image_t *image = image_create((int)pdf.render_width,
        (int)pdf.render_height, IMAGE_RGB565);
    if(!image)
    {
        snprintf(error_text, sizeof error_text,
            "Not enough memory for the display image");
        return -1;
    }

    image->data = pdf.render_data;
    image->stride = pdf.render_stride;

    dclear(C_WHITE);
    char title[48];
    snprintf(title, sizeof title, "PAGE %u / %u",
        (unsigned)(pdf.page_index + 1), (unsigned)pdf.page_count);
    header(title);
    dimage(PDF_VIEW_X, PDF_VIEW_Y, image);
    image_free(image);

    footer("LEFT/RIGHT Page", "UP/DOWN Scroll  F1 Jump");
    dupdate();
    return 0;
}

static int digit(int key)
{
    switch(key)
    {
    case KEY_0: return 0;
    case KEY_1: return 1;
    case KEY_2: return 2;
    case KEY_3: return 3;
    case KEY_4: return 4;
    case KEY_5: return 5;
    case KEY_6: return 6;
    case KEY_7: return 7;
    case KEY_8: return 8;
    case KEY_9: return 9;
    default: return -1;
    }
}

int main(void)
{
    if(!init_pdf_extra_ram())
    {
        dclear(C_WHITE);
        header("PDF READER");
        dtext(12, 74, C_RED, "Could not register the PDF memory arena.");
        dtext(12, 98, C_BLACK, "Restart the calculator and try again.");
        dupdate();
        getkey();
        return 1;
    }

    screen_t screen = HOME;
    memset(&pdf, 0, sizeof pdf);
    home();

    while(1)
    {
        int key = getkey().key;

        if(screen == HOME)
        {
            if(key == KEY_EXIT) break;
            if(key == KEY_EXE)
            {
                count = file_browser_scan(root, files);
                selected = scroll = 0;
                if(count >= 0) build_bookmark_path();
                screen = FILES;
                list_screen();
            }
        }
        else if(screen == FILES)
        {
            if(key == KEY_EXIT)
            {
                screen = HOME;
                home();
            }
            else if(count > 0 && key == KEY_UP && selected > 0)
            {
                selected--;
                if(selected < scroll) scroll--;
                list_screen();
            }
            else if(count > 0 && key == KEY_DOWN && selected + 1 < count)
            {
                selected++;
                if(selected >= scroll + PDF_LIST_ROWS) scroll++;
                list_screen();
            }
            else if(count > 0 && key == KEY_EXE)
            {
                size_t start_page = 0;
                if(!load_bookmark(files[selected], &start_page) ||
                    start_page == 0 || start_page > 1000000)
                    start_page = 0;
                else
                    start_page--;

                int result = open_selected(start_page);
                if(result != PDF_READER_OK && start_page != 0)
                    result = open_selected(0);

                if(result == PDF_READER_OK)
                {
                    screen = READER;
                    if(draw_pdf_page() != 0)
                    {
                        screen = ERROR_SCREEN;
                        error_screen();
                    }
                }
                else
                {
                    snprintf(error_text, sizeof error_text, "%s",
                        pdf_reader_result_message((pdf_reader_result_t)result));
                    screen = ERROR_SCREEN;
                    error_screen();
                }
            }
        }
        else if(screen == READER)
        {
            if(key == KEY_EXIT)
            {
                save_bookmark();
                pdf_reader_close(&pdf);
                screen = FILES;
                list_screen();
            }
            else if(key == KEY_LEFT || key == KEY_RIGHT)
            {
                size_t next = pdf.page_index;
                if(key == KEY_LEFT && next > 0) next--;
                if(key == KEY_RIGHT && next + 1 < pdf.page_count) next++;

                if(next != pdf.page_index)
                {
                    pdf_reader_result_t result =
                        pdf_reader_goto_page(&pdf, next);
                    if(result == PDF_READER_OK && draw_pdf_page() == 0)
                    {
                        /* Page rendered. */
                    }
                    else
                    {
                        if(result != PDF_READER_OK)
                            snprintf(error_text, sizeof error_text, "%s",
                                pdf_reader_result_message(result));
                        screen = ERROR_SCREEN;
                        error_screen();
                    }
                }
            }
            else if(key == KEY_UP || key == KEY_DOWN)
            {
                int delta = key == KEY_DOWN ? 118 : -118;
                pdf_reader_scroll_by_pixels(&pdf, delta,
                    PDF_VIEW_WIDTH, PDF_VIEW_HEIGHT);
                if(draw_pdf_page() != 0)
                {
                    screen = ERROR_SCREEN;
                    error_screen();
                }
            }
            else if(key == KEY_F1)
            {
                jump_len = 0;
                jump_text[0] = '\0';
                screen = JUMP;
            }
        }
        else if(screen == JUMP)
        {
            if(key == KEY_EXIT)
            {
                screen = READER;
                draw_pdf_page();
            }
            else if(key == KEY_DEL)
            {
                jump_len = 0;
                jump_text[0] = '\0';
            }
            else if(key == KEY_EXE && jump_len > 0)
            {
                unsigned long page = strtoul(jump_text, NULL, 10);
                if(page > 0 && page <= pdf.page_count)
                {
                    pdf_reader_result_t result =
                        pdf_reader_goto_page(&pdf, (size_t)(page - 1));
                    if(result == PDF_READER_OK && draw_pdf_page() == 0)
                        screen = READER;
                    else
                    {
                        snprintf(error_text, sizeof error_text, "%s",
                            pdf_reader_result_message(result));
                        screen = ERROR_SCREEN;
                        error_screen();
                    }
                }
                else
                {
                    snprintf(error_text, sizeof error_text,
                        "Enter a page from 1 to %u", (unsigned)pdf.page_count);
                    screen = ERROR_SCREEN;
                    error_screen();
                }
            }
            else
            {
                int number = digit(key);
                if(number >= 0 && jump_len < 5)
                {
                    jump_text[jump_len++] = (char)('0' + number);
                    jump_text[jump_len] = '\0';
                }
            }

            if(screen == JUMP)
            {
                dclear(C_WHITE);
                header("GO TO PAGE");
                dtext(12, 70, C_BLACK, "Enter page number:");
                dtext(12, 96, C_BLUE, jump_text);
                footer("EXE  Confirm", "EXIT  Cancel");
                dupdate();
            }
        }
        else if(screen == ERROR_SCREEN)
        {
            if(key == KEY_EXIT)
            {
                screen = pdf.document ? READER : FILES;
                if(screen == READER)
                {
                    if(draw_pdf_page() != 0)
                    {
                        screen = ERROR_SCREEN;
                        error_screen();
                    }
                }
                else
                {
                    list_screen();
                }
            }
        }
    }

    pdf_reader_close(&pdf);
    return 0;
}
