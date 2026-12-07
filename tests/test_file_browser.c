#include "../src/storage/file_browser.h"

#include <assert.h>
#include <string.h>

int main(void)
{
    char path[FB_PATH_MAX];

    assert(file_browser_make_path(path, sizeof path, "/", "notes.pdf") == 0);
    assert(strcmp(path, "/notes.pdf") == 0);

    assert(file_browser_make_path(path, sizeof path, "/storage", "notes.pdf") == 0);
    assert(strcmp(path, "/storage/notes.pdf") == 0);

    assert(file_browser_make_path(path, 8, "/storage", "notes.pdf") == -1);
    assert(path[0] == '\0');
    assert(file_browser_make_path(NULL, sizeof path, "/", "notes.pdf") == -1);

    return 0;
}
