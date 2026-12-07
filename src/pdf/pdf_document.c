#include "pdf_document.h"

#include <stdio.h>
#include <string.h>

#define PDF_HEADER_PROBE_SIZE 1024

pdf_document_result_t pdf_document_open(const char *path,
    pdf_document_t *document)
{
    if(!path || !document) return PDF_DOCUMENT_IO_ERROR;

    size_t path_length = strlen(path);
    if(path_length >= sizeof document->path)
        return PDF_DOCUMENT_PATH_TOO_LONG;

    FILE *file = fopen(path, "rb");
    if(!file) return PDF_DOCUMENT_OPEN_FAILED;

    if(fseek(file, 0, SEEK_END) != 0)
    {
        fclose(file);
        return PDF_DOCUMENT_IO_ERROR;
    }

    long file_size = ftell(file);
    if(file_size < 0)
    {
        fclose(file);
        return PDF_DOCUMENT_IO_ERROR;
    }
    if(file_size < 8)
    {
        fclose(file);
        return PDF_DOCUMENT_TOO_SMALL;
    }

    if(fseek(file, 0, SEEK_SET) != 0)
    {
        fclose(file);
        return PDF_DOCUMENT_IO_ERROR;
    }

    unsigned char probe[PDF_HEADER_PROBE_SIZE];
    size_t bytes_to_read = file_size < (long)sizeof probe
        ? (size_t)file_size : sizeof probe;
    size_t bytes_read = fread(probe, 1, bytes_to_read, file);
    fclose(file);

    if(bytes_read < 8) return PDF_DOCUMENT_IO_ERROR;

    long header_offset = -1;
    char version[4] = { 0, 0, 0, 0 };

    for(size_t i = 0; i + 7 < bytes_read; i++)
    {
        if(probe[i] != '%' || probe[i + 1] != 'P'
            || probe[i + 2] != 'D' || probe[i + 3] != 'F'
            || probe[i + 4] != '-')
            continue;

        if(probe[i + 5] < '0' || probe[i + 5] > '9'
            || probe[i + 6] != '.'
            || probe[i + 7] < '0' || probe[i + 7] > '9')
            continue;

        version[0] = (char)probe[i + 5];
        version[1] = '.';
        version[2] = (char)probe[i + 7];
        header_offset = (long)i;
        break;
    }

    if(header_offset < 0) return PDF_DOCUMENT_INVALID_HEADER;

    memcpy(document->path, path, path_length + 1);
    memcpy(document->version, version, sizeof version);
    document->file_size = file_size;
    document->header_offset = header_offset;

    return PDF_DOCUMENT_OK;
}

const char *pdf_document_result_message(pdf_document_result_t result)
{
    switch(result)
    {
        case PDF_DOCUMENT_OK:
            return "PDF header verified";
        case PDF_DOCUMENT_OPEN_FAILED:
            return "Could not open this file";
        case PDF_DOCUMENT_TOO_SMALL:
            return "File is too small to be a PDF";
        case PDF_DOCUMENT_INVALID_HEADER:
            return "PDF signature not found";
        case PDF_DOCUMENT_IO_ERROR:
            return "Storage read error";
        case PDF_DOCUMENT_PATH_TOO_LONG:
            return "File path is too long";
        default:
            return "Unknown PDF error";
    }
}
