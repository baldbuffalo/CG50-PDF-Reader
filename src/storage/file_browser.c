#include "file_browser.h"

#include <dirent.h>
#include <stdio.h>
#include <string.h>

static int has_pdf_extension(const char *name)
{
    size_t length = strlen(name);
    if(length < 4) return 0;

    const char *extension = name + length - 4;
    return extension[0] == '.'
        && (extension[1] == 'p' || extension[1] == 'P')
        && (extension[2] == 'd' || extension[2] == 'D')
        && (extension[3] == 'f' || extension[3] == 'F');
}

static int scan_directory(const char *root,
    char files_out[FB_MAX_FILES][FB_NAME_MAX])
{
    DIR *directory = opendir(root);
    if(!directory) return -1;

    int count = 0;
    struct dirent *entry;

    while(count < FB_MAX_FILES && (entry = readdir(directory)) != NULL)
    {
        const char *name = entry->d_name;
        size_t length = strlen(name);

        if(length == 0 || length >= FB_NAME_MAX || !has_pdf_extension(name))
            continue;

        memcpy(files_out[count], name, length + 1);
        count++;
    }

    closedir(directory);
    return count;
}

int file_browser_scan(char root_out[FB_PATH_MAX],
    char files_out[FB_MAX_FILES][FB_NAME_MAX])
{
    static const char *const roots[] = {
        "/storage",
        "/fls0",
        "/",
    };

    int opened_any = 0;
    root_out[0] = '\0';

    for(size_t i = 0; i < sizeof roots / sizeof roots[0]; i++)
    {
        int count = scan_directory(roots[i], files_out);
        if(count < 0) continue;

        if(!opened_any)
        {
            strncpy(root_out, roots[i], FB_PATH_MAX - 1);
            root_out[FB_PATH_MAX - 1] = '\0';
            opened_any = 1;
        }

        if(count > 0)
        {
            strncpy(root_out, roots[i], FB_PATH_MAX - 1);
            root_out[FB_PATH_MAX - 1] = '\0';
            return count;
        }
    }

    return opened_any ? 0 : -1;
}

int file_browser_make_path(char *out, size_t out_size,
    const char *root, const char *file_name)
{
    if(!out || out_size == 0 || !root || !file_name) return -1;

    int written;
    if(strcmp(root, "/") == 0)
        written = snprintf(out, out_size, "/%s", file_name);
    else
        written = snprintf(out, out_size, "%s/%s", root, file_name);

    if(written < 0 || (size_t)written >= out_size)
    {
        out[0] = '\0';
        return -1;
    }

    return 0;
}
