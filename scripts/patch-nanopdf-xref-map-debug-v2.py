#!/usr/bin/env python3
"""Install robust, idempotent diagnostics around classic-xref map indexing."""
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve()
document = root / "npdf" / "internal" / "npdf-document.c"
source = document.read_text(encoding="utf-8")

marker = "/* CG50 classic-xref map diagnostics v3. */"
if marker in source:
    print("Classic xref map-operation diagnostics already applied")
    raise SystemExit(0)

# Replace the complete helper by stable function-name boundaries. This avoids
# whitespace-sensitive matching against older diagnostic variants.
source = source.replace("static unsigned long cg50_xref_entries_checked;\\n", "", 1)\n\nstart_token = "static void npdf_store_entry("
end_token = "static int npdf_build_object_offset_cache("
start = source.find(start_token)
end = source.find(end_token, start + len(start_token)) if start >= 0 else -1
if start < 0 or end < 0:
    raise SystemExit(
        "Could not locate npdf_store_entry() for map diagnostics. "
        "The dependency source was left unchanged."
    )

replacement = """static unsigned long cg50_xref_entries_checked;

static void npdf_store_entry(npdf_document *doc, uint32_t object_number,
                             uint16_t generation, uint64_t header_offset) {
  unsigned long sequence = ++cg50_xref_entries_checked;
  char stage[48];
  size_t body_offset = 0;
  snprintf(stage, sizeof(stage), "Xref entry %lu: checking", sequence);
  pdf_reader_debug_checkpoint(stage);

  if (header_offset >= doc->data_size) {
    snprintf(stage, sizeof(stage), "Xref entry %lu: bad header", sequence);
    pdf_reader_debug_checkpoint(stage);
    return;
  }

  int offset_ok = npdf_compute_object_body_offset(
      doc, (size_t)header_offset, object_number, generation, &body_offset);
  snprintf(stage, sizeof(stage), "Xref entry %lu: checked", sequence);
  pdf_reader_debug_checkpoint(stage);
  if (!offset_ok) {
    snprintf(stage, sizeof(stage), "Xref entry %lu: offset rejected", sequence);
    pdf_reader_debug_checkpoint(stage);
    return;
  }

  uint64_t key = ((uint64_t)object_number << 32) | (uint64_t)generation;
  /* Xref chain is walked newest-first; first offset seen for an object wins. */
  snprintf(stage, sizeof(stage), "Xref entry %lu: map lookup", sequence);
  pdf_reader_debug_checkpoint(stage);
  int key_exists = npdf_imap_contains(&doc->object_offsets, key);
  snprintf(stage, sizeof(stage), "Xref entry %lu: map checked", sequence);
  pdf_reader_debug_checkpoint(stage);
  if (!key_exists) {
    if ((doc->object_offsets.count + 1) * 4 >=
        doc->object_offsets.capacity * 3) {
      snprintf(stage, sizeof(stage), "Xref entry %lu: growing map", sequence);
      pdf_reader_debug_checkpoint(stage);
    }
    snprintf(stage, sizeof(stage), "Xref entry %lu: inserting", sequence);
    pdf_reader_debug_checkpoint(stage);
    int inserted = npdf_imap_set(&doc->object_offsets, key, body_offset, 0);
    snprintf(stage, sizeof(stage), "Xref entry %lu: inserted=%d",
             sequence, inserted);
    pdf_reader_debug_checkpoint(stage);
  }
}

"""
source = source[:start] + replacement + source[end:]

anchor = "/* CG50 classic-xref indexing diagnostics. */"
if anchor in source:
    source = source.replace(anchor, anchor + "\n" + marker, 1)
else:
    source = marker + "\n" + source

document.write_text(source, encoding="utf-8")
print("Installed classic xref map-operation diagnostics")
