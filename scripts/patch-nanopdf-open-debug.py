#!/usr/bin/env python3
"""Add calculator-visible checkpoints inside NanoPDF document opening."""
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve()
document = root / "npdf" / "internal" / "npdf-document.c"
source = document.read_text(encoding="utf-8")
marker = "/* CG50 open-stage diagnostics. */"

if marker in source:
    print("NanoPDF open-stage diagnostics already applied")
    raise SystemExit(0)

def replace_once(old: str, new: str, label: str) -> None:
    global source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one match, found {count}")
    source = source.replace(old, new, 1)

replace_once(
    '#include "npdf-security.h"',
    '#include "npdf-security.h"\n\n'
    '/* CG50 open-stage diagnostics. */\n'
    '#if defined(__GNUC__)\n'
    '__attribute__((weak))\n'
    '#endif\n'
    'void pdf_reader_debug_checkpoint(const char *stage) { (void)stage; }',
    "diagnostic declaration",
)

replace_once(
    "static int npdf_open_parse_header(npdf_document *doc) {",
    'static int npdf_open_parse_header(npdf_document *doc) {\n'
    '  pdf_reader_debug_checkpoint("Checking PDF header");',
    "header checkpoint",
)

replace_once(
    "static int npdf_build_object_offset_cache(npdf_document *doc) {",
    'static int npdf_build_object_offset_cache(npdf_document *doc) {\n'
    '  pdf_reader_debug_checkpoint("Starting xref index");',
    "xref entry checkpoint",
)

replace_once(
    "  size_t startxref_pos = SIZE_MAX;",
    '  pdf_reader_debug_checkpoint("Searching for startxref");\n'
    "  size_t startxref_pos = SIZE_MAX;",
    "startxref checkpoint",
)

replace_once(
    "  npdf_q64 worklist;\n  npdf_q64_init(&worklist);",
    '  pdf_reader_debug_checkpoint("Preparing xref worklist");\n'
    "  npdf_q64 worklist;\n  npdf_q64_init(&worklist);",
    "worklist checkpoint",
)

replace_once(
    "  while (!npdf_q64_empty(&worklist)) {\n"
    "    uint64_t current_offset = npdf_q64_pop(&worklist);",
    '  while (!npdf_q64_empty(&worklist)) {\n'
    '    pdf_reader_debug_checkpoint("Reading PDF xref section");\n'
    "    uint64_t current_offset = npdf_q64_pop(&worklist);",
    "xref loop checkpoint",
)

replace_once(
    '    if (current_offset + 4 <= data_size &&\n'
    '        npdf_doc_match(doc, (size_t)current_offset, "xref", 4)) {',
    '    if (current_offset + 4 <= data_size &&\n'
    '        npdf_doc_match(doc, (size_t)current_offset, "xref", 4)) {\n'
    '      pdf_reader_debug_checkpoint("Parsing classic xref table");',
    "classic xref checkpoint",
)

replace_once(
    "    } else {\n      npdf_parser pp;\n      npdf_doc_parser_init(&pp, doc);",
    '    } else {\n'
    '      pdf_reader_debug_checkpoint("Parsing xref stream");\n'
    "      npdf_parser pp;\n      npdf_doc_parser_init(&pp, doc);",
    "xref stream checkpoint",
)

replace_once(
    "      npdf_decoded_stream decoded =\n"
    "          npdf_document_decode_stream(doc, &xref_obj, 0, 0);",
    '      pdf_reader_debug_checkpoint("Decoding xref stream");\n'
    "      npdf_decoded_stream decoded =\n"
    "          npdf_document_decode_stream(doc, &xref_obj, 0, 0);",
    "xref decode checkpoint",
)

replace_once(
    "  npdf_q64_destroy(&worklist);\n  npdf_imap_destroy(&visited_offsets);",
    '  pdf_reader_debug_checkpoint("Finalizing xref index");\n'
    "  npdf_q64_destroy(&worklist);\n  npdf_imap_destroy(&visited_offsets);",
    "xref finalization checkpoint",
)

replace_once(
    "static int npdf_document_finish_open(npdf_document *doc,\n"
    "                                     npdf_document **out) {\n"
    "  if (!npdf_open_parse_header(doc) ||\n"
    "      !npdf_build_object_offset_cache(doc)) {\n"
    "    npdf_document_close(doc);\n"
    "    return 0;\n"
    "  }\n"
    "  doc->xref_built = 1;\n"
    "  npdf_security_init(&doc->security, doc);\n"
    "  *out = doc;\n"
    "  return 1;\n"
    "}",
    "static int npdf_document_finish_open(npdf_document *doc,\n"
    "                                     npdf_document **out) {\n"
    '  pdf_reader_debug_checkpoint("Reading PDF header");\n'
    "  if (!npdf_open_parse_header(doc)) {\n"
    "    npdf_document_close(doc);\n"
    "    return 0;\n"
    "  }\n"
    '  pdf_reader_debug_checkpoint("Building PDF xref index");\n'
    "  if (!npdf_build_object_offset_cache(doc)) {\n"
    "    npdf_document_close(doc);\n"
    "    return 0;\n"
    "  }\n"
    "  doc->xref_built = 1;\n"
    '  pdf_reader_debug_checkpoint("Initializing PDF security");\n'
    "  npdf_security_init(&doc->security, doc);\n"
    '  pdf_reader_debug_checkpoint("PDF structure ready");\n'
    "  *out = doc;\n"
    "  return 1;\n"
    "}",
    "document open-stage checkpoints",
)

replace_once(
    "  npdf_document *doc = npdf_document_create();\n"
    "  if (!doc) return 0;\n"
    "  doc->source_read_at = read_at;",
    '  pdf_reader_debug_checkpoint("Allocating PDF document");\n'
    "  npdf_document *doc = npdf_document_create();\n"
    "  if (!doc) return 0;\n"
    '  pdf_reader_debug_checkpoint("PDF document allocated");\n'
    "  doc->source_read_at = read_at;",
    "document allocation checkpoint",
)

document.write_text(source, encoding="utf-8")
print("Applied NanoPDF open-stage diagnostics")
