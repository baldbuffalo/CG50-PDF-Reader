# Architecture notes

## Runtime layers

- **UI** (src/main.c): screen state, key handling, and display drawing. It should not parse PDF syntax.
- **Storage** (src/storage/): locate the calculator's storage mount and enumerate candidate PDF paths.
- **PDF document** (src/pdf/): open a document, validate its signature, and expose document metadata.
- **PDF parser (planned)**: resolve indirect objects and cross-reference data, read the page tree, and decode page content streams.
- **Renderer (planned)**: turn one page's PDF drawing instructions into calculator pixels and text.

## Memory constraints

The fx-CG50 has a much smaller memory and display than a computer. The reader must not load an entire PDF into RAM. The intended design is to keep a small document index, read the objects needed for the active page, decode one content stream at a time, and release temporary buffers after rendering.

The parser should reject unsupported or malformed input cleanly rather than reading beyond a buffer or silently displaying corrupted content.

## Initial PDF validation

The current implementation searches the first 1024 bytes for a PDF header of the form %PDF-x.y. This accommodates files that contain a short preamble before the header. It records the file size and header offset. This is only file identification; it does not yet parse the PDF object graph or render a page.

## Planned parser stages

1. Bounded random-access reader and checked integer parsing.
2. Trailer and cross-reference lookup, with a fallback object scan for files that need it.
3. Catalog and Pages tree traversal to determine page order and count.
4. Stream length handling and common FlateDecode support.
5. Text operators and simple graphics for an explicitly documented PDF subset.
