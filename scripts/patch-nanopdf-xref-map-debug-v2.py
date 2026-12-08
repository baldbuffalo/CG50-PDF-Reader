#!/usr/bin/env python3
"""Ensure classic-xref map-operation diagnostics are present and safe to rerun."""
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve()
document = root / "npdf" / "internal" / "npdf-document.c"
source = document.read_text(encoding="utf-8")

marker = "/* CG50 classic-xref map diagnostics v2. */"
has_lookup = 'Xref entry %lu: map lookup' in source
has_insert = 'Xref entry %lu: inserted=%d' in source

if has_lookup and has_insert:
    if marker not in source:
        source = source.replace(
            "/* CG50 classic-xref indexing diagnostics. */",
            "/* CG50 classic-xref indexing diagnostics. */\n" + marker,
            1,
        )
        document.write_text(source, encoding="utf-8")
    print("Classic xref map-operation diagnostics already present")
    raise SystemExit(0)

# The first xref patch may have been applied before this upgrade. In that
# case the previous labels are stable anchors even if surrounding whitespace
# differs between NanoPDF revisions.
old_lookup = 'pdf_reader_debug_checkpoint("Checking xref map");'
old_insert = 'pdf_reader_debug_checkpoint("Xref map lookup complete");'
if old_lookup in source and old_insert in source:
    start = source.index(old_lookup)
    end_token = '    }\n  }'
    end = source.find(end_token, source.index(old_insert, start))
    if end < 0:
        raise SystemExit("Could not locate end of previous xref map diagnostic block")
    end += len('    }')
    replacement = """snprintf(stage, sizeof(stage), "Xref entry %lu: map lookup", sequence);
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
    source = source[:start] + replacement + source[end:]
    source = source.replace(
        "/* CG50 classic-xref indexing diagnostics. */",
        "/* CG50 classic-xref indexing diagnostics. */\n" + marker,
        1,
    )
    document.write_text(source, encoding="utf-8")
    print("Upgraded classic xref map diagnostics")
    raise SystemExit(0)

raise SystemExit(
    "Could not find known xref map diagnostic anchors. "
    "No dependency source was changed."
)
