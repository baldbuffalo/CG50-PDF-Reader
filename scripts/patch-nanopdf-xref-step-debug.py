#!/usr/bin/env python3
"""Trace individual classic-xref rows and map operations near the last crash."""
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve()
document = root / "npdf" / "internal" / "npdf-document.c"
source = document.read_text(encoding="utf-8")
marker = "/* CG50 xref row-step diagnostics. */"

if marker in source:
    print("Classic xref row-step diagnostics already applied")
    raise SystemExit(0)

def replace_once(old: str, new: str, label: str) -> None:
    global source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one match, found {count}")
    source = source.replace(old, new, 1)

# Trace the body-offset and map operations for stored xref objects 1145-1160.
start = source.find("static void npdf_store_entry(")
end = source.find("static int npdf_build_object_offset_cache(", start)
if start < 0 or end < 0:
    raise SystemExit("Could not locate npdf_store_entry()")

helper = r"""/* CG50 xref row-step diagnostics. */
static unsigned long cg50_xref_entries_checked;

static void npdf_store_entry(npdf_document *doc, uint32_t object_number,
                             uint16_t generation, uint64_t header_offset) {
  unsigned long sequence = ++cg50_xref_entries_checked;
  int trace = sequence >= 1145 && sequence <= 1160;
  char stage[48];
  size_t body_offset = 0;

  if (header_offset >= doc->data_size) {
    if (trace) {
      snprintf(stage, sizeof(stage), "Xref item %lu: bad header", sequence);
      pdf_reader_debug_checkpoint(stage);
    }
    return;
  }

  if (trace) {
    snprintf(stage, sizeof(stage), "Xref item %lu: offset begin", sequence);
    pdf_reader_debug_checkpoint(stage);
  }
  int offset_ok = npdf_compute_object_body_offset(
      doc, (size_t)header_offset, object_number, generation, &body_offset);
  if (trace) {
    snprintf(stage, sizeof(stage), "Xref item %lu: offset done", sequence);
    pdf_reader_debug_checkpoint(stage);
  }
  if (!offset_ok) {
    if (trace) {
      snprintf(stage, sizeof(stage), "Xref item %lu: offset reject", sequence);
      pdf_reader_debug_checkpoint(stage);
    }
    return;
  }

  uint64_t key = ((uint64_t)object_number << 32) | (uint64_t)generation;
  if (trace) {
    snprintf(stage, sizeof(stage), "Xref item %lu: lookup begin", sequence);
    pdf_reader_debug_checkpoint(stage);
  }
  int exists = npdf_imap_contains(&doc->object_offsets, key);
  if (trace) {
    snprintf(stage, sizeof(stage), "Xref item %lu: lookup done", sequence);
    pdf_reader_debug_checkpoint(stage);
  }

  if (!exists) {
    if (trace) {
      snprintf(stage, sizeof(stage), "Xref item %lu: insert begin", sequence);
      pdf_reader_debug_checkpoint(stage);
    }
    int inserted = npdf_imap_set(&doc->object_offsets, key, body_offset, 0);
    if (trace) {
      snprintf(stage, sizeof(stage), "Xref item %lu: insert %s",
               sequence, inserted ? "done" : "failed");
      pdf_reader_debug_checkpoint(stage);
    }
    if (!inserted) {
      pdf_reader_debug_checkpoint("Xref map insertion failed");
      return;
    }
  }

  if (sequence == 1 || (sequence % 64) == 0) {
    snprintf(stage, sizeof(stage), "Indexed xref entry %lu", sequence);
    pdf_reader_debug_checkpoint(stage);
  }
}

"""
source = source[:start] + helper + source[end:]

# Trace raw classic-xref rows too, including free rows that do not reach
# npdf_store_entry(). Restrict the extra screen updates to rows 1145-1161.
replace_once(
    """        for (uint64_t i = 0; i < count; ++i) {
          uint64_t entry_offset = 0, entry_gen = 0;""",
    """        for (uint64_t i = 0; i < count; ++i) {
          int trace_row = i >= 1144 && i <= 1160;
          char row_stage[48];
          if (trace_row) {
            snprintf(row_stage, sizeof(row_stage), "Xref row %lu: begin",
                     (unsigned long)(i + 1));
            pdf_reader_debug_checkpoint(row_stage);
          }
          uint64_t entry_offset = 0, entry_gen = 0;""",
    "xref row start",
)

replace_once(
    """          ++p;
          if (!npdf_doc_parse_digits(doc, &p, data_size, &entry_gen) ||""",
    """          ++p;
          if (trace_row) {
            snprintf(row_stage, sizeof(row_stage), "Xref row %lu: offset OK",
                     (unsigned long)(i + 1));
            pdf_reader_debug_checkpoint(row_stage);
          }
          if (!npdf_doc_parse_digits(doc, &p, data_size, &entry_gen) ||""",
    "xref row offset checkpoint",
)

replace_once(
    """          ++p;
          if (p >= data_size || !npdf_doc_byte(doc, p, &c)) {""",
    """          ++p;
          if (trace_row) {
            snprintf(row_stage, sizeof(row_stage), "Xref row %lu: gen OK",
                     (unsigned long)(i + 1));
            pdf_reader_debug_checkpoint(row_stage);
          }
          if (p >= data_size || !npdf_doc_byte(doc, p, &c)) {""",
    "xref row generation checkpoint",
)

replace_once(
    """          if (p < data_size && npdf_doc_byte(doc, p, &c) && c == '\\n') ++p;
          if (entry_type == 'n') {
            npdf_store_entry(doc, (uint32_t)(first_obj + i),
                             (uint16_t)entry_gen, entry_offset);
            any_entries = 1;
          }""",
    """          if (p < data_size && npdf_doc_byte(doc, p, &c) && c == '\\n') ++p;
          if (trace_row) {
            snprintf(row_stage, sizeof(row_stage), "Xref row %lu: type OK",
                     (unsigned long)(i + 1));
            pdf_reader_debug_checkpoint(row_stage);
          }
          if (entry_type == 'n') {
            npdf_store_entry(doc, (uint32_t)(first_obj + i),
                             (uint16_t)entry_gen, entry_offset);
            any_entries = 1;
            if (trace_row) {
              snprintf(row_stage, sizeof(row_stage), "Xref row %lu: stored",
                       (unsigned long)(i + 1));
              pdf_reader_debug_checkpoint(row_stage);
            }
          } else if (trace_row) {
            snprintf(row_stage, sizeof(row_stage), "Xref row %lu: free",
                     (unsigned long)(i + 1));
            pdf_reader_debug_checkpoint(row_stage);
          }""",
    "xref row completion checkpoint",
)

document.write_text(source, encoding="utf-8")
print("Applied focused xref row and map-operation diagnostics")
