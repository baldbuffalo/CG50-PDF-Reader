#include "file_browser.h"

#include <dirent.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>

#define FB_MAX_DEPTH 12

static int has_pdf_extension(const char *name)
{
    size_t length = strlen(name);
    if(length < 4) return 0;

    const char *ext = name + length - 4;
    return ext[0] == '.'
        && (ext[1] == 'p' || ext[1] == 'P')
        && (ext[2] == 'd' || ext[2] == 'D')
        && (ext[3] == 'f' || ext[3] == 'F');
}

static void add_file(const char *path,
    char files_out[FB_MAX_FILES][FB_PATH_MAX], int *count)
{
    if(*count >= FB_MAX_FILES) return;

    size_t length = strlen(path);
    if(length == 0 || length >= FB_PATH_MAX) return;

    for(int i = 0; i < *count; i++)
        if(strcmp(files_out[i], path) == 0) return;

    memcpy(files_out[*count], path, length + 1);
    (*count)++;
}

static void scan_directory(const char *path, int depth,
    char files_out[FB_MAX_FILES][FB_PATH_MAX], int *count)
{
    if(depth > FB_MAX_DEPTH || *count >= FB_MAX_FILES) return;

    DIR *dir = opendir(path);
    if(!dir) return;

    struct dirent *entry;
    while(*count < FB_MAX_FILES && (entry = readdir(dir)) != NULL)
    {
        const char *name = entry->d_name;
        if(!name[0] || strcmp(name, ".") == 0 || strcmp(name, "..") == 0)
            continue;

        char child[FB_PATH_MAX];
        int n = snprintf(child, sizeof child, "%s%s%s", path,
            strcmp(path, "/") == 0 ? "" : "/", name);
        if(n < 0 || (size_t)n >= sizeof child) continue;

        struct stat st;
        if(stat(child, &st) != 0) continue;

        if(S_ISDIR(st.st_mode))
        {
            scan_directory(child, depth + 1, files_out, count);
        }
        else if(S_ISREG(st.st_mode) && has_pdf_extension(name))
        {
            add_file(child, files_out, count);
        }
    }

    closedir(dir);
}

static void sort_files(char files_out[FB_MAX_FILES][FB_PATH_MAX], int count)
{
    for(int i = 1; i < count; i++)
    {
        char value[FB_PATH_MAX];
        strcpy(value, files_out[i]);
        int j = i;
        while(j > 0 && strcmp(files_out[j - 1], value) > 0)
        {
            strcpy(files_out[j], files_out[j - 1]);
            j--;
        }
        strcpy(files_out[j], value);
    }
}

int file_browser_scan_root(const char *root,
    char files_out[FB_MAX_FILES][FB_PATH_MAX])
{
    if(!root || !files_out) return -1;

    DIR *probe = opendir(root);
    if(!probe) return -1;
    closedir(probe);

    int count = 0;
    scan_directory(root, 0, files_out, &count);
    sort_files(files_out, count);
    return count;
}

int file_browser_scan(char root_out[FB_PATH_MAX],
    char files_out[FB_MAX_FILES][FB_PATH_MAX])
{
    static const char *const roots[] = { "/storage", "/fls0", "/" };
    if(!root_out || !files_out) return -1;
    root_out[0] = '\0';

    int found_mount = 0;
    int count = 0;

    /*
     * Search every known mount. Some OS configurations expose storage
     * through /storage or /fls0 separately, while others expose it through /.
     * Duplicate absolute paths are ignored when mounts overlap.
     */
    for(size_t i = 0; i < sizeof roots / sizeof roots[0]; i++)
    {
        DIR *probe = opendir(roots[i]);
        if(!probe) continue;
        closedir(probe);

        if(!found_mount)
        {
            strncpy(root_out, roots[i], FB_PATH_MAX - 1);
            root_out[FB_PATH_MAX - 1] = '\0';
            found_mount = 1;
        }

        if(count < FB_MAX_FILES)
            scan_directory(roots[i], 0, files_out, &count);
    }

    if(!found_mount) return -1;
    sort_files(files_out, count);
    return count;
}
