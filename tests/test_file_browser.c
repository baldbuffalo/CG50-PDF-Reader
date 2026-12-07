#define _POSIX_C_SOURCE 200809L
#include "../src/storage/file_browser.h"

#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static void make_file(const char *path)
{
    FILE *file = fopen(path, "wb");
    assert(file != NULL);
    assert(fwrite("%PDF-1.4", 1, 8, file) == 8);
    fclose(file);
}

int main(void)
{
    char root_template[] = "/tmp/cg50pdf-scan-XXXXXX";
    char *root = mkdtemp(root_template);
    assert(root != NULL);

    char sub[FB_PATH_MAX];
    char nested[FB_PATH_MAX];
    char first[FB_PATH_MAX];
    char second[FB_PATH_MAX];
    char ignored[FB_PATH_MAX];

    assert(snprintf(sub, sizeof sub, "%s/notes", root) > 0);
    assert(snprintf(nested, sizeof nested, "%s/notes/archive", root) > 0);
    assert(mkdir(sub, 0700) == 0);
    assert(mkdir(nested, 0700) == 0);

    assert(snprintf(first, sizeof first, "%s/a.pdf", root) > 0);
    assert(snprintf(second, sizeof second, "%s/notes/archive/B.PDF", root) > 0);
    assert(snprintf(ignored, sizeof ignored, "%s/notes/not-a-pdf.txt", root) > 0);
    make_file(first);
    make_file(second);
    make_file(ignored);

    char files[FB_MAX_FILES][FB_PATH_MAX];
    int count = file_browser_scan_root(root, files);
    assert(count == 2);
    assert(strcmp(files[0], first) == 0);
    assert(strcmp(files[1], second) == 0);

    unlink(first);
    unlink(second);
    unlink(ignored);
    rmdir(nested);
    rmdir(sub);
    rmdir(root);

    puts("Recursive file browser tests passed");
    return 0;
}
