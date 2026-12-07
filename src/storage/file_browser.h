#ifndef CG50PDF_FILE_BROWSER_H
#define CG50PDF_FILE_BROWSER_H

#include <stddef.h>

#define FB_PATH_MAX 256
#define FB_NAME_MAX 80
#define FB_MAX_FILES 48

/*
 * Search the common gint storage mount points for PDF files in the top-level
 * directory. Returns the number of files found, or -1 if no mount could be
 * opened. The caller supplies room for FB_MAX_FILES names.
 */
int file_browser_scan(char root_out[FB_PATH_MAX],
    char files_out[FB_MAX_FILES][FB_NAME_MAX]);

/* Safely join a storage root and a file name into an absolute path. */
int file_browser_make_path(char *out, size_t out_size,
    const char *root, const char *file_name);

#endif
