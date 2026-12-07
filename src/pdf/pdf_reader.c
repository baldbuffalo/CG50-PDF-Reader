#include "pdf_reader.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int read_file(pdf_reader_t *reader, const char *path)
{
    FILE *file = fopen(path, "rb");
    if(!file) return PDF_READER_OPEN_FAILED;

    if(fseek(file, 0, SEEK_END) != 0)
    {
        fclose(file);
        return PDF_READER_OPEN_FAILED;
    }

    long length = ftell(file);
    if(length <= 0)
    {
        fclose(file);
        return PDF_READER_OPEN_FAILED;
    }
    if((unsigned long)length > PDF_READER_MAX_FILE_BYTES)
    {
        fclose(file);
        return PDF_READER_TOO_LARGE;
    }
    if(fseek(file, 0, SEEK_SET) != 0)
    {
        fclose(file);
        return PDF_READER_OPEN_FAILED;
    }

    reader->file_data = (uint8_t *)malloc((size_t)length);
    if(!reader->file_data)
    {
        fclose(file);
        return PDF_READER_OUT_OF_MEMORY;
    }

    if(fread(reader->file_data, 1, (size_t)length, file) != (size_t)length)
    {
        fclose(file);
        free(reader->file_data);
        reader->file_data = NULL;
        return PDF_READER_OPEN_FAILED;
    }

    fclose(file);
    reader->file_size = (size_t)length;
    return PDF_READER_OK;
}

static int get_page_box(const npdf_value *page, double box[4])
{
    const npdf_value *value = npdf_value_dict_get_const(page, "CropBox");
    if(!value) value = npdf_value_dict_get_const(page, "MediaBox");

    if(value && value->kind == NPDF_VALUE_ARRAY
        && npdf_value_array_length(value) >= 4)
    {
        for(size_t i = 0; i < 4; i++)
        {
            const npdf_value *item =
                npdf_value_array_get((npdf_value *)value, i);
            if(!item || item->kind != NPDF_VALUE_NUMBER) return 0;
            box[i] = npdf_value_as_real(item);
        }
    }
    else
    {
        box[0] = 0.0;
        box[1] = 0.0;
        box[2] = 595.0;
        box[3] = 842.0;
    }

    return isfinite(box[0]) && isfinite(box[1])
        && isfinite(box[2]) && isfinite(box[3])
        && box[2] > box[0] && box[3] > box[1];
}

void pdf_reader_close(pdf_reader_t *reader)
{
    if(!reader) return;

    npdf_value_destroy(&reader->page);
    if(reader->document) npdf_document_close(reader->document);
    free(reader->file_data);
    free(reader->render_data);

    memset(reader, 0, sizeof *reader);
}

pdf_reader_result_t pdf_reader_open(pdf_reader_t *reader,
    const char *path, size_t page)
{
    if(!reader || !path) return PDF_READER_OPEN_FAILED;

    pdf_reader_close(reader);
    size_t path_length = strlen(path);
    if(path_length == 0 || path_length >= sizeof reader->path)
        return PDF_READER_OPEN_FAILED;

    memcpy(reader->path, path, path_length + 1);

    pdf_reader_result_t file_result = (pdf_reader_result_t)read_file(reader, path);
    if(file_result != PDF_READER_OK)
    {
        pdf_reader_close(reader);
        return file_result;
    }

    if(!npdf_document_open(reader->file_data, reader->file_size,
            &reader->document))
    {
        pdf_reader_close(reader);
        return PDF_READER_PARSE_FAILED;
    }

    reader->page_count = npdf_document_page_count(reader->document);
    if(reader->page_count == 0)
    {
        pdf_reader_close(reader);
        return PDF_READER_NO_PAGES;
    }

    return pdf_reader_goto_page(reader, page);
}

pdf_reader_result_t pdf_reader_goto_page(pdf_reader_t *reader, size_t page)
{
    if(!reader || !reader->document) return PDF_READER_OPEN_FAILED;
    if(page >= reader->page_count) return PDF_READER_PAGE_RANGE;

    npdf_value_destroy(&reader->page);
    npdf_value_init(&reader->page);

    if(!npdf_document_get_page(reader->document, (uint32_t)page,
            &reader->page))
        return PDF_READER_PAGE_FAILED;

    if(!get_page_box(&reader->page, reader->page_box))
    {
        npdf_value_destroy(&reader->page);
        npdf_value_init(&reader->page);
        return PDF_READER_PAGE_FAILED;
    }

    reader->page_index = page;
    reader->scroll_points = 0.0;
    return PDF_READER_OK;
}

static int set_crop_box(npdf_value *page, double x0, double y0,
    double x1, double y1)
{
    npdf_value crop;
    npdf_value item;
    npdf_value_init(&crop);
    npdf_value_set_array(&crop);

    const double coordinates[4] = { x0, y0, x1, y1 };
    for(size_t i = 0; i < 4; i++)
    {
        npdf_value_init(&item);
        npdf_value_set_real(&item, coordinates[i]);
        if(!npdf_value_array_push(&crop, &item))
        {
            npdf_value_destroy(&item);
            npdf_value_destroy(&crop);
            return 0;
        }
    }

    if(!npdf_value_dict_set(page, "CropBox", &crop))
    {
        npdf_value_destroy(&crop);
        return 0;
    }
    return 1;
}

static double viewport_scale(const pdf_reader_t *reader, int width_px)
{
    double page_width = reader->page_box[2] - reader->page_box[0];
    return (double)width_px / page_width;
}

void pdf_reader_scroll_by_pixels(pdf_reader_t *reader, int delta_pixels,
    int width_px, int height_px)
{
    if(!reader || !reader->document || width_px <= 0 || height_px <= 0)
        return;

    double scale = viewport_scale(reader, width_px);
    if(scale <= 0.0) return;

    double page_height = reader->page_box[3] - reader->page_box[1];
    double viewport_points = (double)height_px / scale;
    double max_scroll = page_height > viewport_points
        ? page_height - viewport_points : 0.0;

    reader->scroll_points += (double)delta_pixels / scale;
    if(reader->scroll_points < 0.0) reader->scroll_points = 0.0;
    if(reader->scroll_points > max_scroll) reader->scroll_points = max_scroll;
}

pdf_reader_result_t pdf_reader_render_view(pdf_reader_t *reader,
    int width_px, int height_px)
{
    if(!reader || !reader->document || reader->page.kind != NPDF_VALUE_DICT
        || width_px <= 0 || height_px <= 0)
        return PDF_READER_RENDER_FAILED;

    double x0 = reader->page_box[0];
    double y0 = reader->page_box[1];
    double x1 = reader->page_box[2];
    double y1 = reader->page_box[3];
    double scale = viewport_scale(reader, width_px);
    if(!isfinite(scale) || scale <= 0.0) return PDF_READER_RENDER_FAILED;

    double page_height = y1 - y0;
    double viewport_points = (double)height_px / scale;
    double max_scroll = page_height > viewport_points
        ? page_height - viewport_points : 0.0;
    if(reader->scroll_points < 0.0) reader->scroll_points = 0.0;
    if(reader->scroll_points > max_scroll) reader->scroll_points = max_scroll;

    double crop_top = y1 - reader->scroll_points;
    double crop_bottom = crop_top - viewport_points;
    if(crop_bottom < y0) crop_bottom = y0;
    if(crop_top > y1) crop_top = y1;
    if(crop_top <= crop_bottom) return PDF_READER_RENDER_FAILED;

    double expected_width = ceil((x1 - x0) * scale);
    double expected_height = ceil((crop_top - crop_bottom) * scale);
    if(!isfinite(expected_width) || !isfinite(expected_height)
        || expected_width < 1.0 || expected_height < 1.0
        || expected_width > width_px + 1.0
        || expected_height > height_px + 1.0)
        return PDF_READER_RENDER_FAILED;

    size_t required_width = (size_t)expected_width;
    size_t required_height = (size_t)expected_height;
    if(required_width > SIZE_MAX / required_height
        || required_width * required_height > SIZE_MAX / 3u)
        return PDF_READER_OUT_OF_MEMORY;
    size_t required = required_width * required_height * 3u;

    if(required > reader->render_capacity)
    {
        uint8_t *replacement = (uint8_t *)realloc(reader->render_data, required);
        if(!replacement) return PDF_READER_OUT_OF_MEMORY;
        reader->render_data = replacement;
        reader->render_capacity = required;
    }

    npdf_value view_page;
    npdf_value_init(&view_page);
    if(!npdf_value_copy(&view_page, &reader->page))
        return PDF_READER_OUT_OF_MEMORY;

    if(!set_crop_box(&view_page, x0, crop_bottom, x1, crop_top))
    {
        npdf_value_destroy(&view_page);
        return PDF_READER_OUT_OF_MEMORY;
    }

    uint8_t *output = NULL;
    uint32_t output_width = 0;
    uint32_t output_height = 0;
    size_t output_size = 0;
    int rendered = npdf_page_render_into_ex(reader->document, &view_page,
        scale, NPDF_PIXEL_FORMAT_RGB, reader->render_data,
        reader->render_capacity, &output, &output_width, &output_height,
        &output_size);
    npdf_value_destroy(&view_page);

    if(!rendered || output != reader->render_data || output_width == 0
        || output_height == 0
        || output_size != (size_t)output_width * output_height * 3u)
        return PDF_READER_RENDER_FAILED;

    size_t stride = ((size_t)output_width * 2u + 3u) & ~(size_t)3u;
    if(stride > (size_t)INT32_MAX
        || output_height > SIZE_MAX / stride)
        return PDF_READER_RENDER_FAILED;

    uint8_t *row = (uint8_t *)malloc((size_t)output_width * 3u);
    if(!row) return PDF_READER_OUT_OF_MEMORY;

    for(uint32_t y = 0; y < output_height; y++)
    {
        memcpy(row, reader->render_data
            + (size_t)y * output_width * 3u, (size_t)output_width * 3u);

        uint16_t *destination =
            (uint16_t *)(void *)(reader->render_data + (size_t)y * stride);
        for(uint32_t x = 0; x < output_width; x++)
        {
            uint8_t red = row[(size_t)x * 3u + 0u];
            uint8_t green = row[(size_t)x * 3u + 1u];
            uint8_t blue = row[(size_t)x * 3u + 2u];
            destination[x] = (uint16_t)(((uint16_t)(red >> 3) << 11)
                | ((uint16_t)(green >> 2) << 5) | (uint16_t)(blue >> 3));
        }
        if(stride > (size_t)output_width * 2u)
            memset(reader->render_data + (size_t)y * stride
                + (size_t)output_width * 2u, 0,
                stride - (size_t)output_width * 2u);
    }

    free(row);
    reader->render_width = output_width;
    reader->render_height = output_height;
    reader->render_stride = (int)stride;
    reader->render_scale = scale;
    return PDF_READER_OK;
}

const char *pdf_reader_result_message(pdf_reader_result_t result)
{
    switch(result)
    {
    case PDF_READER_OK: return "Ready";
    case PDF_READER_OPEN_FAILED: return "Could not read this PDF from storage";
    case PDF_READER_TOO_LARGE: return "PDF is larger than the 2 MB limit";
    case PDF_READER_OUT_OF_MEMORY: return "Not enough calculator memory for this PDF";
    case PDF_READER_PARSE_FAILED: return "This PDF could not be parsed";
    case PDF_READER_NO_PAGES: return "No pages were found in this PDF";
    case PDF_READER_PAGE_FAILED: return "Could not load this PDF page";
    case PDF_READER_PAGE_RANGE: return "Page number is out of range";
    case PDF_READER_RENDER_FAILED: return "Could not render this PDF page";
    default: return "Unknown PDF reader error";
    }
}
