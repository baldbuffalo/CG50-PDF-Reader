#!/usr/bin/env python3
"""Add focused diagnostics around classic-xref object-offset indexing."""
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve()
document = root / "npdf" / "internal" / "npdf-document.c"
source = document.read_text(encoding="utf-8")
marker = "/* CG50 classic-xref indexing diagnostics. */"
if marker in source:
    print("Classic xref indexing diagnostics already applied")
    raise SystemExit(0)

def replace_once(old: str, new: str, label: str) -> None:
    global source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one match, found {count}")
    source = source.replace(old, new, 1)

replace_once(
    "static void npdf_store_entry(npdf_document *doc, uint32_t object_number,",
    "/* CG50 classic-xref indexing diagnostics. */\n"
    "static unsigned long cg50_xref_entries_checked;\n\n"
    "static void npdf_store_entry(npdf_document *doc, uint32_t object_number,",
    "xref counter declaration",
)

replace_once(
    "  size_t body_offset = 0;\n"
    "  if (npdf_compute_object_body_offset(doc, (size_t)header_offset,\n"
    "                                      object_number, generation,\n"
    "                                      &body_offset)) {\n"
    "    uint64_t key = ((uint64_t)object_number << 32) |\n"
    "                   (uint64_t)generation;\n"
    "    /* xref chain walked newest-first; first offset seen for an object wins. */\n"
    "    if (!npdf_imap_contains(&doc->object_offsets, key)) {\n"
    "      npdf_imap_set(&doc->object_offsets, key, body_offset, 0);\n"
    "    }\n"
    "  }",
    "  size_t body_offset = 0;\n"
    "  unsigned long sequence = ++cg50_xref_entries_checked;\n"
    "  char stage[48];\n"
    "  if (sequence <= 3 || (sequence % 8) == 0) {\n"
    '    snprintf(stage, sizeof(stage), "Xref entry %lu: checking", sequence);\n'
    "    pdf_reader_debug_checkpoint(stage);\n"
    "  }\n"
    "  int offset_ok = npdf_compute_object_body_offset(\n"
    "      doc, (size_t)header_offset, object_number, generation, &body_offset);\n"
    "  if (sequence <= 3 || (sequence % 8) == 0) {\n"
    '    snprintf(stage, sizeof(stage), "Xref entry %lu: checked", sequence);\n'
    "    pdf_reader_debug_checkpoint(stage);\n"
    "  }\n"
    "  if (offset_ok) {\n"
    "    uint64_t key = ((uint64_t)object_number << 32) |\n"
    "                   (uint64_t)generation;\n"
    "    /* xref chain walked newest-first; first offset seen for an object wins. */\n"
    "    snprintf(stage, sizeof(stage), \"Xref entry %lu: map lookup\", sequence);\n"
    "    pdf_reader_debug_checkpoint(stage);\n"
    "    int key_exists = npdf_imap_contains(&doc->object_offsets, key);\n"
    "    snprintf(stage, sizeof(stage), \"Xref entry %lu: map checked\", sequence);\n"
    "    pdf_reader_debug_checkpoint(stage);\n"
    "    if (!key_exists) {\n"
    "      if ((doc->object_offsets.count + 1) * 4 >=\n"
    "          doc->object_offsets.capacity * 3) {\n"
    "        snprintf(stage, sizeof(stage), \"Xref entry %lu: growing map\", sequence);\n"
    "        pdf_reader_debug_checkpoint(stage);\n"
    "      }\n"
    "      snprintf(stage, sizeof(stage), \"Xref entry %lu: inserting\", sequence);\n"
    "      pdf_reader_debug_checkpoint(stage);\n"
    "      int inserted = npdf_imap_set(&doc->object_offsets, key, body_offset, 0);\n"
    "      snprintf(stage, sizeof(stage), \"Xref entry %lu: inserted=%d\", sequence, inserted);\n"
    "      pdf_reader_debug_checkpoint(stage);\n"
    "    }\n"
    "  }",
    "xref entry offset and map checkpoints",
)

replace_once(
    '        if (p + 7 <= data_size && npdf_doc_match(doc, p, "trailer", 7)) {\n'
    "          p += 7;",
    '        if (p + 7 <= data_size && npdf_doc_match(doc, p, "trailer", 7)) {\n'
    '          pdf_reader_debug_checkpoint("Xref entries complete");\n'
    "          p += 7;",
    "classic trailer checkpoint",
)

replace_once(
    "          npdf_value trailer_val;\n"
    "          npdf_value_init(&trailer_val);\n"
    "          npdf_value_set_dict(&trailer_val);\n"
    "          if (!npdf_parse_dictionary(&pp, &trailer_val)) {",
    '          pdf_reader_debug_checkpoint("Parsing xref trailer dictionary");\n'
    "          npdf_value trailer_val;\n"
    "          npdf_value_init(&trailer_val);\n"
    "          npdf_value_set_dict(&trailer_val);\n"
    "          if (!npdf_parse_dictionary(&pp, &trailer_val)) {",
    "trailer dictionary checkpoint",
)

replace_once(
    "          npdf_handle_trailer_offsets(doc, &trailer_val, &worklist);",
    '          pdf_reader_debug_checkpoint("Merging xref trailer");\n'
    "          npdf_handle_trailer_offsets(doc, &trailer_val, &worklist);",
    "trailer merge checkpoint",
)

document.write_text(source, encoding="utf-8")
print("Applied focused classic-xref indexing diagnostics")
