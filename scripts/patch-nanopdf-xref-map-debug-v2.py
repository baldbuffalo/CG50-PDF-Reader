#!/usr/bin/env python3
"""Upgrade classic-xref diagnostics to identify the exact map operation."""
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve()
document = root / "npdf" / "internal" / "npdf-document.c"
source = document.read_text(encoding="utf-8")
marker = "/* CG50 classic-xref map diagnostics v2. */"

if marker in source:
    print("Classic xref map diagnostics v2 already applied")
    raise SystemExit(0)

old = """    pdf_reader_debug_checkpoint("Checking xref map");
    int key_exists = npdf_imap_contains(&doc->object_offsets, key);
    pdf_reader_debug_checkpoint("Xref map lookup complete");
    if (!key_exists) {
      if ((doc->object_offsets.count + 1) * 4 >=
          doc->object_offsets.capacity * 3)
        pdf_reader_debug_checkpoint("Growing xref offset map");
      pdf_reader_debug_checkpoint("Inserting xref map entry");
      int inserted = npdf_imap_set(&doc->object_offsets, key, body_offset, 0);
      pdf_reader_debug_checkpoint(inserted ? "Xref map insert complete" : "Xref map insert failed");
    }"""

new = """    snprintf(stage, sizeof(stage), "Xref entry %lu: map lookup", sequence);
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
    }"""

current = """    snprintf(stage, sizeof(stage), "Xref entry %lu: map lookup", sequence);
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
    }"""

if source.count(old) == 1:
    source = source.replace(old, new, 1)
elif source.count(current) == 1:
    # A clean bootstrap already generates the v2 map-operation block.
    pass
else:
    raise SystemExit(
        "Expected the old or current xref map diagnostic block exactly once; "
        "the dependency may be unpatched or modified."
    )

source = source.replace(
    "/* CG50 classic-xref indexing diagnostics. */",
    "/* CG50 classic-xref indexing diagnostics. */\n"
    + marker,
    1,
)
document.write_text(source, encoding="utf-8")
print("Upgraded classic xref map diagnostics to v2")
