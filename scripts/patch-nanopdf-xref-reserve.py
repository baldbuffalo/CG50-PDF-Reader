#!/usr/bin/env python3
"""Reserve NanoPDF's classic-xref index in one allocation per xref section."""
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve()
imap_h = root / "npdf" / "internal" / "npdf-imap.h"
imap_c = root / "npdf" / "internal" / "npdf-imap.c"
document = root / "npdf" / "internal" / "npdf-document.c"

header = imap_h.read_text(encoding="utf-8")
imap = imap_c.read_text(encoding="utf-8")
doc = document.read_text(encoding="utf-8")
marker = "/* CG50 xref map up-front reservation. */"

if marker in imap:
    if "npdf_imap_reserve" not in doc or "npdf_imap_reserve" not in header:
        raise SystemExit("Partial xref reservation patch detected; refusing to continue.")
    print("NanoPDF xref map reservation already applied")
    raise SystemExit(0)
if marker in doc or "npdf_imap_reserve" in header:
    raise SystemExit("Partial xref reservation patch detected; refusing to continue.")

def replace_once(source, old, new, label):
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one match, found {count}")
    return source.replace(old, new, 1)

header = replace_once(
    header,
    "void npdf_imap_destroy(npdf_imap *m);",
    "void npdf_imap_destroy(npdf_imap *m);\n"
    "/* Ensure room for this many entries without repeated reallocations. */\n"
    "int npdf_imap_reserve(npdf_imap *m, size_t entries);",
    "imap reserve declaration",
)

grow_start = imap.find("static int npdf_imap_grow(")
grow_end = imap.find("void npdf_imap_init(", grow_start)
if grow_start < 0 or grow_end < 0:
    raise SystemExit("Could not locate the NanoPDF hash-map growth function.")

reserve_impl = """/* CG50 xref map up-front reservation. */
int npdf_imap_reserve(npdf_imap *m, size_t entries) {
  if (!m) return 0;

  size_t new_capacity = m->capacity ? m->capacity : 16;
  /* Preserve the map's 75% maximum load factor. */
  while (entries >= new_capacity - new_capacity / 4) {
    if (new_capacity > SIZE_MAX / 2) return 0;
    new_capacity *= 2;
  }
  if (new_capacity == m->capacity) return 1;
  if (new_capacity > SIZE_MAX / sizeof(npdf_imap_entry)) return 0;

  npdf_imap_entry *new_entries =
      (npdf_imap_entry *)calloc(new_capacity, sizeof(npdf_imap_entry));
  if (!new_entries) return 0;
  unsigned char *new_used = (unsigned char *)calloc(new_capacity, 1);
  if (!new_used) {
    free(new_entries);
    return 0;
  }

  size_t new_mask = new_capacity - 1;
  for (size_t i = 0; i < m->capacity; ++i) {
    if (!m->used[i]) continue;
    const npdf_imap_entry *entry = &m->entries[i];
    size_t slot = (size_t)npdf_imap_hash(entry->key) & new_mask;
    while (new_used[slot]) slot = (slot + 1) & new_mask;
    new_entries[slot] = *entry;
    new_used[slot] = 1;
  }

  free(m->entries);
  free(m->used);
  m->entries = new_entries;
  m->used = new_used;
  m->capacity = new_capacity;
  m->mask = new_mask;
  return 1;
}

"""
imap = imap[:grow_start] + reserve_impl + imap[grow_end:]

set_start = imap.find("int npdf_imap_set(")
set_end = imap.find("const npdf_imap_entry *npdf_imap_get(", set_start)
if set_start < 0 or set_end < 0:
    raise SystemExit("Could not locate npdf_imap_set().")
set_impl = """int npdf_imap_set(npdf_imap *m, uint64_t key, uint64_t v0, uint64_t v1) {
  if (!m || m->count == SIZE_MAX ||
      !npdf_imap_reserve(m, m->count + 1)) return 0;

  size_t slot = (size_t)npdf_imap_hash(key) & m->mask;
  while (m->used[slot] && m->entries[slot].key != key) {
    slot = (slot + 1) & m->mask;
  }
  if (!m->used[slot]) {
    m->used[slot] = 1;
    m->entries[slot].key = key;
    m->count++;
  }
  m->entries[slot].v0 = v0;
  m->entries[slot].v1 = v1;
  return 1;
}

"""
imap = imap[:set_start] + set_impl + imap[set_end:]

xref_anchor = """        p = npdf_doc_skip_ws(doc, p, data_size);

        for (uint64_t i = 0; i < count; ++i) {"""
xref_replacement = """        p = npdf_doc_skip_ws(doc, p, data_size);

        /* Reserve once for the entire subsection. This avoids a sequence of
         * allocate-copy-free operations while the calculator heap is under
         * pressure. */
        if (count > 0) {
          size_t existing = npdf_imap_count(&doc->object_offsets);
          pdf_reader_debug_checkpoint("Reserving xref object map");
          if (count > (uint64_t)(SIZE_MAX - existing) ||
              !npdf_imap_reserve(&doc->object_offsets,
                                 existing + (size_t)count)) {
            pdf_reader_debug_checkpoint("Xref map reservation failed");
            npdf_set_error(doc, NPDF_ERROR_MALFORMED,
                           "not enough memory for xref object index");
            npdf_q64_destroy(&worklist);
            npdf_imap_destroy(&visited_offsets);
            return 0;
          }
          pdf_reader_debug_checkpoint("Xref object map reserved");
        }

        for (uint64_t i = 0; i < count; ++i) {"""
doc = replace_once(doc, xref_anchor, xref_replacement, "classic xref map reservation")

# Replace the five-per-entry flashing diagnostics with one checkpoint every
# 64 entries; preserve explicit failures so the last visible stage is useful.
helper_start = doc.find("static unsigned long cg50_xref_entries_checked;")
helper_end = doc.find("static int npdf_build_object_offset_cache(", helper_start)
if helper_start < 0 or helper_end < 0:
    raise SystemExit("Could not locate the currently installed xref map diagnostics.")
quiet_helper = """static unsigned long cg50_xref_entries_checked;

static void npdf_store_entry(npdf_document *doc, uint32_t object_number,
                             uint16_t generation, uint64_t header_offset) {
  unsigned long sequence = ++cg50_xref_entries_checked;
  size_t body_offset = 0;
  if (header_offset >= doc->data_size) return;

  int offset_ok = npdf_compute_object_body_offset(
      doc, (size_t)header_offset, object_number, generation, &body_offset);
  if (!offset_ok) {
    pdf_reader_debug_checkpoint("Xref object offset rejected");
    return;
  }

  uint64_t key = ((uint64_t)object_number << 32) | (uint64_t)generation;
  if (!npdf_imap_contains(&doc->object_offsets, key) &&
      !npdf_imap_set(&doc->object_offsets, key, body_offset, 0)) {
    pdf_reader_debug_checkpoint("Xref map insertion failed");
    return;
  }

  if (sequence == 1 || (sequence % 64) == 0) {
    char stage[48];
    snprintf(stage, sizeof(stage), "Indexed xref entry %lu", sequence);
    pdf_reader_debug_checkpoint(stage);
  }
}

"""
doc = doc[:helper_start] + quiet_helper + doc[helper_end:]

imap_h.write_text(header, encoding="utf-8")
imap_c.write_text(imap, encoding="utf-8")
document.write_text(doc, encoding="utf-8")
print("Applied one-shot xref map reservation and quieter checkpoints")
