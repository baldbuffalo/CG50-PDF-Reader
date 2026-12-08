#include "pdf_reader.h"

#include <math.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define PDF_SOURCE_CACHE_SIZE 4096

extern void pdf_reader_debug_checkpoint(const char *stage);

/* Random-access reader for a PDF held in calculator storage. Only one 4 KiB
 * block is resident at a time; NanoPDF requests the offsets it needs. */
static int pdf_source_read_at(void *context, size_t offset,
                              uint8_t *dst, size_t length)
{
    pdf_reader_t *reader = (pdf_reader_t *)context;
    if(!reader || !reader->source_handle ||
       offset > reader->file_size || length > reader->file_size - offset)
        return 0;
    FILE *file = (FILE *)reader->source_handle;

    while(length > 0)
    {
        if(offset < reader->source_cache_offset ||
           offset >= reader->source_cache_offset + reader->source_cache_size)
        {
            size_t block_offset =
                offset - (offset % sizeof reader->source_cache);
            if(block_offset > (size_t)LONG_MAX ||
               fseek(file, (long)block_offset, SEEK_SET) != 0)
                return 0;
            size_t fetched = fread(reader->source_cache, 1,
                sizeof reader->source_cache, file);
            if(fetched == 0) return 0;
            reader->source_cache_offset = block_offset;
            reader->source_cache_size = fetched;
        }

        size_t in_cache = offset - reader->source_cache_offset;
        size_t available = reader->source_cache_size - in_cache;
        size_t amount = length < available ? length : available;
        memcpy(dst, reader->source_cache + in_cache, amount);
        dst += amount;
        offset += amount;
        length -= amount;
    }
    return 1;
}

static int open_file_source(pdf_reader_t *reader, const char *path)
{
    FILE *file = fopen(path, "rb");
    if(!file) return PDF_READER_OPEN_FAILED;
    if(fseek(file, 0, SEEK_END) != 0)
    {
        fclose(file);
        return PDF_READER_OPEN_FAILED;
    }
    long length = ftell(file);
    if(length <= 0 || fseek(file, 0, SEEK_SET) != 0)
    {
        fclose(file);
        return PDF_READER_OPEN_FAILED;
    }
    reader->source_handle = file;
    reader->file_size = (size_t)length;
    reader->source_cache_offset = 0;
    reader->source_cache_size = 0;
    return PDF_READER_OK;
}

static int get_page_box(const npdf_value *page, double box[4])
{
    const npdf_value *value = npdf_value_dict_get_const(page, "CropBox");
    if(!value) value = npdf_value_dict_get_const(page, "MediaBox");
    if(value && value->kind == NPDF_VALUE_ARRAY &&
       npdf_value_array_length(value) >= 4)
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
        box[0] = 0.0; box[1] = 0.0; box[2] = 595.0; box[3] = 842.0;
    }
    return isfinite(box[0]) && isfinite(box[1]) &&
        isfinite(box[2]) && isfinite(box[3]) &&
        box[2] > box[0] && box[3] > box[1];
}

static int inherit_page_attributes(pdf_reader_t *reader)
{
    static const char *const keys[] = {
        "MediaBox", "CropBox", "Resources", "Rotate"
    };
    uint32_t visited[32];
    size_t visited_count = 0;

    const npdf_value *parent =
        npdf_value_dict_get_const(&reader->page, "Parent");
    while(parent && parent->kind == NPDF_VALUE_REFERENCE
        && visited_count < sizeof visited / sizeof visited[0])
    {
        uint32_t object_number = parent->as.ref.object_number;
        uint16_t generation = parent->as.ref.generation;
        int already_seen = 0;
        for(size_t i = 0; i < visited_count; i++)
        {
            if(visited[i] == object_number)
            {
                already_seen = 1;
                break;
            }
        }
        if(already_seen) break;
        visited[visited_count++] = object_number;

        npdf_resolved_object resolved =
            npdf_document_load_object(reader->document, object_number,
                generation);
        if(!resolved.success || resolved.value.kind != NPDF_VALUE_DICT)
        {
            npdf_resolved_object_destroy(&resolved);
            break;
        }

        for(size_t i = 0; i < sizeof keys / sizeof keys[0]; i++)
        {
            if(npdf_value_dict_get_const(&reader->page, keys[i])) continue;

            const npdf_value *inherited =
                npdf_value_dict_get_const(&resolved.value, keys[i]);
            if(!inherited) continue;

            npdf_value copy;
            npdf_value_init(&copy);
            if(!npdf_value_copy(&copy, inherited)
                || !npdf_value_dict_set(&reader->page, keys[i], &copy))
            {
                npdf_value_destroy(&copy);
                npdf_resolved_object_destroy(&resolved);
                return 0;
            }
        }

        const npdf_value *next =
            npdf_value_dict_get_const(&resolved.value, "Parent");
        uint32_t next_object = 0;
        uint16_t next_generation = 0;
        if(next && next->kind == NPDF_VALUE_REFERENCE)
        {
            next_object = next->as.ref.object_number;
            next_generation = next->as.ref.generation;
        }

        npdf_resolved_object_destroy(&resolved);
        if(next_object == 0) break;

        /* Load the next parent on the following iteration without retaining
         * a pointer into the object that was just destroyed. */
        npdf_value parent_copy;
        npdf_value_init(&parent_copy);
        npdf_value_set_reference(&parent_copy, next_object, next_generation);
        if(!npdf_value_dict_set(&reader->page, "Parent", &parent_copy))
        {
            npdf_value_destroy(&parent_copy);
            return 0;
        }
        parent = npdf_value_dict_get_const(&reader->page, "Parent");
    }

    return 1;
}

void pdf_reader_close(pdf_reader_t *reader)
{
    if(!reader) return;

    npdf_value_destroy(&reader->page);
    if(reader->document) npdf_document_close(reader->document);
    if(reader->source_handle) fclose((FILE *)reader->source_handle);
    free(reader->render_data);

    memset(reader, 0, sizeof *reader);
}

pdf_reader_result_t pdf_reader_open(pdf_reader_t *reader,
    const char *path, size_t page)
{
    if(!reader || !path) return PDF_READER_OPEN_FAILED;

    pdf_reader_debug_checkpoint("Closing previous PDF");
    pdf_reader_close(reader);
    pdf_reader_debug_checkpoint("Opening PDF file");
    size_t path_length = strlen(path);
    if(path_length == 0 || path_length >= sizeof reader->path)
        return PDF_READER_OPEN_FAILED;

    memcpy(reader->path, path, path_length + 1);

    pdf_reader_result_t file_result = (pdf_reader_result_t)open_file_source(reader, path);
    if(file_result != PDF_READER_OK)
    {
        pdf_reader_close(reader);
        return file_result;
    }

    pdf_reader_debug_checkpoint("Parsing PDF structure");
    if(!npdf_document_open_source(pdf_source_read_at, reader,
            reader->file_size, &reader->document))
    {
        pdf_reader_close(reader);
        return PDF_READER_PARSE_FAILED;
    }

    pdf_reader_debug_checkpoint("Counting PDF pages");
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

    pdf_reader_debug_checkpoint("Loading selected page");
    npdf_value_destroy(&reader->page);
    npdf_value_init(&reader->page);

    pdf_reader_debug_checkpoint("Resolving page tree");
    if(!npdf_document_get_page(reader->document, (uint32_t)page,
            &reader->page))
        return PDF_READER_PAGE_FAILED;

    pdf_reader_debug_checkpoint("Resolving inherited page data");
    if(!inherit_page_attributes(reader))
    {
        npdf_value_destroy(&reader->page);
        npdf_value_init(&reader->page);
        return PDF_READER_OUT_OF_MEMORY;
    }

    pdf_reader_debug_checkpoint("Reading page dimensions");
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

    pdf_reader_debug_checkpoint("Allocating render buffer");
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
    pdf_reader_debug_checkpoint("Rasterizing PDF page");
    int rendered = npdf_page_render_into_ex(reader->document, &view_page,
        scale, NPDF_PIXEL_FORMAT_RGB, reader->render_data,
        reader->render_capacity, &output, &output_width, &output_height,
        &output_size);
    npdf_value_destroy(&view_page);

    if(!rendered || output != reader->render_data || output_width == 0
        || output_height == 0
        || output_size != (size_t)output_width * output_height * 3u)
        return PDF_READER_RENDER_FAILED;

    pdf_reader_debug_checkpoint("Converting page to display format");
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
    case PDF_READER_OUT_OF_MEMORY: return "Not enough calculator memory for this PDF";
    case PDF_READER_PARSE_FAILED: return "This PDF could not be parsed";
    case PDF_READER_NO_PAGES: return "No pages were found in this PDF";
    case PDF_READER_PAGE_FAILED: return "Could not load this PDF page";
    case PDF_READER_PAGE_RANGE: return "Page number is out of range";
    case PDF_READER_RENDER_FAILED: return "Could not render this PDF page";
    default: return "Unknown PDF reader error";
    }
}
