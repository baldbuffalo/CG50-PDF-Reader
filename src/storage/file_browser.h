#ifndef CG50PDF_FILE_BROWSER_H
#define CG50PDF_FILE_BROWSER_H

#define FB_PATH_MAX 256
#define FB_MAX_FILES 128

/*
 * Scan the first accessible calculator storage mount recursively.
 * Absolute paths are returned so PDFs in subdirectories can be opened
 * without moving them. The result is capped at FB_MAX_FILES.
 */
int file_browser_scan(char root_out[FB_PATH_MAX],
    char files_out[FB_MAX_FILES][FB_PATH_MAX]);

/* Exposed for deterministic host tests and alternate storage mounts. */
int file_browser_scan_root(const char *root,
    char files_out[FB_MAX_FILES][FB_PATH_MAX]);

#endif
