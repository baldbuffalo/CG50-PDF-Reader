#!/usr/bin/env python3
"""Patch the pinned NanoPDF C11 core for random-access file-backed input."""
from pathlib import Path
import sys
ROOT = Path(sys.argv[1]).resolve()
INTERNAL = ROOT / "npdf" / "internal"

def replace_once(text, old, new, label):
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one anchor, found {count}: {old[:70]!r}")
    return text.replace(old, new, 1)

def patch(path, replacements):
    text = path.read_text(encoding="utf-8")
    for old, new, label in replacements:
        text = replace_once(text, old, new, label)
    path.write_text(text, encoding="utf-8")

parser_h = INTERNAL / "npdf-parser.h"
patch(parser_h, [
("""typedef struct {
  const uint8_t *data;
  size_t size;
  size_t pos;
  /* Recursion depth guard for nested arrays/dictionaries (DoS defense). */
  unsigned depth;
  /* Stream payloads may borrow `data` when its owner outlives parsed values. */
  int borrow_stream_data;
} npdf_parser;""",
"""typedef int (*npdf_parser_read_at_fn)(void *context, size_t offset,
                                      uint8_t *dst, size_t length);

typedef struct {
  const uint8_t *data;
  size_t size;
  size_t pos;
  unsigned depth;
  int borrow_stream_data;
  npdf_parser_read_at_fn read_at;
  void *read_context;
} npdf_parser;""", "parser struct"),
("""void npdf_parser_init(npdf_parser *p, const uint8_t *data, size_t size);""",
"""void npdf_parser_init(npdf_parser *p, const uint8_t *data, size_t size);
void npdf_parser_init_source(npdf_parser *p, npdf_parser_read_at_fn read_at,
                             void *context, size_t size);""", "parser init api")
])

parser_c = INTERNAL / "npdf-parser.c"
patch(parser_c, [
("""static int npdf_parse_object_impl(npdf_parser *p, npdf_value *out);""",
"""static int npdf_parse_object_impl(npdf_parser *p, npdf_value *out);

/* Read from a contiguous buffer or a caller-owned random-access source. */
static int npdf_parser_read_at(npdf_parser *p, size_t offset,
                               uint8_t *dst, size_t length) {
  if (!p || offset > p->size || length > p->size - offset) return 0;
  if (length == 0) return 1;
  if (p->data) {
    memcpy(dst, p->data + offset, length);
    return 1;
  }
  return p->read_at && p->read_at(p->read_context, offset, dst, length);
}
static int npdf_parser_byte_at(npdf_parser *p, size_t offset, uint8_t *byte) {
  return npdf_parser_read_at(p, offset, byte, 1);
}
static int npdf_parser_match_at(npdf_parser *p, size_t offset,
                                const char *text, size_t length) {
  uint8_t byte;
  if (offset > p->size || length > p->size - offset) return 0;
  for (size_t i = 0; i < length; ++i) {
    if (!npdf_parser_byte_at(p, offset + i, &byte) ||
        byte != (uint8_t)text[i]) return 0;
  }
  return 1;
}""", "parser source helpers"),
("""void npdf_parser_init(npdf_parser *p, const uint8_t *data, size_t size) {
  p->data = data;
  p->size = size;
  p->pos = 0;
  p->depth = 0;
  p->borrow_stream_data = 0;
}""",
"""void npdf_parser_init(npdf_parser *p, const uint8_t *data, size_t size) {
  p->data = data; p->size = size; p->pos = 0; p->depth = 0;
  p->borrow_stream_data = 0; p->read_at = NULL; p->read_context = NULL;
}
void npdf_parser_init_source(npdf_parser *p, npdf_parser_read_at_fn read_at,
                             void *context, size_t size) {
  p->data = NULL; p->size = size; p->pos = 0; p->depth = 0;
  p->borrow_stream_data = 0; p->read_at = read_at; p->read_context = context;
}""", "parser init implementations"),
("""int npdf_parser_read(npdf_parser *p, uint8_t *ch) {
  if (p->pos >= p->size) {
    return 0;
  }
  *ch = p->data[p->pos++];
  return 1;
}

int npdf_parser_peek(npdf_parser *p, uint8_t *ch) {
  if (p->pos >= p->size) {
    return 0;
  }
  *ch = p->data[p->pos];
  return 1;
}""",
"""int npdf_parser_read(npdf_parser *p, uint8_t *ch) {
  if (p->pos >= p->size || !npdf_parser_byte_at(p, p->pos, ch)) return 0;
  p->pos++;
  return 1;
}
int npdf_parser_peek(npdf_parser *p, uint8_t *ch) {
  if (p->pos >= p->size) return 0;
  return npdf_parser_byte_at(p, p->pos, ch);
}""", "parser byte operations"),
("""int npdf_parser_consume_keyword(npdf_parser *p, const char *keyword) {
  for (const char *k = keyword; *k != '\\0'; ++k) {
    if (npdf_parser_eof(p)) {
      return 0;
    }
    if (p->data[p->pos++] != (uint8_t)*k) {
      return 0;
    }
  }
  return 1;
}""",
"""int npdf_parser_consume_keyword(npdf_parser *p, const char *keyword) {
  for (const char *k = keyword; *k != '\\0'; ++k) {
    uint8_t byte;
    if (npdf_parser_eof(p) || !npdf_parser_byte_at(p, p->pos, &byte) ||
        byte != (uint8_t)*k) return 0;
    p->pos++;
  }
  return 1;
}""", "parser keyword")
])

# Replace the full name parser with source-aware byte reads.
pc = parser_c.read_text(encoding="utf-8")
start = pc.index("int npdf_parse_name(")
end = pc.index("\nint npdf_parse_string(", start)
pc = pc[:start] + r"""int npdf_parse_name(npdf_parser *p, char **out) {
  if (!out) return 0;
  *out = NULL;
  size_t start = p->pos, cursor = start, decoded_len = 0;
  while (cursor < p->size) {
    uint8_t raw;
    if (!npdf_parser_byte_at(p, cursor, &raw)) return 0;
    if (npdf_is_delimiter_char(raw) || npdf_is_whitespace_char(raw)) break;
    if (raw == '#') {
      uint8_t h1, h2;
      if (p->size - cursor < 3 ||
          !npdf_parser_byte_at(p, cursor + 1, &h1) ||
          !npdf_parser_byte_at(p, cursor + 2, &h2) ||
          npdf_hex_value(h1) < 0 || npdf_hex_value(h2) < 0) return 0;
      cursor += 3;
    } else ++cursor;
    if (decoded_len == SIZE_MAX) return 0;
    ++decoded_len;
  }
  if (decoded_len == SIZE_MAX) return 0;
  char *buf = (char *)malloc(decoded_len + 1);
  if (!buf) return 0;
  size_t src = start, dst = 0;
  while (src < cursor) {
    uint8_t raw;
    if (!npdf_parser_byte_at(p, src++, &raw)) { free(buf); return 0; }
    if (raw == '#') {
      uint8_t h1, h2;
      if (!npdf_parser_byte_at(p, src++, &h1) ||
          !npdf_parser_byte_at(p, src++, &h2)) { free(buf); return 0; }
      buf[dst++] = (char)((npdf_hex_value(h1) << 4) | npdf_hex_value(h2));
    } else buf[dst++] = (char)raw;
  }
  buf[dst] = '\0';
  p->pos = cursor;
  *out = buf;
  return 1;
}""" + pc[end:]
parser_c.write_text(pc, encoding="utf-8")

patch(parser_c, [
("""  while (p->pos < p->size) {
    uint8_t raw = p->data[p->pos];
    if (npdf_is_delimiter_char(raw)) {
      break;
    }
    ++p->pos;""",
"""  while (p->pos < p->size) {
    uint8_t raw;
    if (!npdf_parser_byte_at(p, p->pos, &raw)) return 0;
    if (npdf_is_delimiter_char(raw)) break;
    ++p->pos;""", "number parser"),
("""      if (memcmp(p->data + stream_start + i, endstream_kw, endstream_len) == 0) {
        if (i > 0) {
          uint8_t before = p->data[stream_start + i - 1];""",
"""      if (npdf_parser_match_at(p, stream_start + i, endstream_kw, endstream_len)) {
        if (i > 0) {
          uint8_t before;
          if (!npdf_parser_byte_at(p, stream_start + i - 1, &before)) continue;""", "stream scan"),
("""            if (length > 0 &&
                p->data[stream_start + length - 1] == '\\r' && before == '\\n') {
              length--;
            }""",
"""            if (length > 0) {
              uint8_t previous;
              if (npdf_parser_byte_at(p, stream_start + length - 1, &previous) &&
                  previous == '\\r' && before == '\\n') length--;
            }""", "stream newline"),
("""  uint8_t *data;
  if (p->borrow_stream_data) {
    data = (uint8_t *)(p->data + p->pos);
  } else {
    data = (uint8_t *)malloc(length > 0 ? length : 1);
    if (!data) {
      npdf_value_destroy(&dict_val);
      return 0;
    }
    if (length > 0) memcpy(data, p->data + p->pos, length);
  }""",
"""  uint8_t *data;
  if (p->borrow_stream_data && p->data) {
    data = (uint8_t *)(p->data + p->pos);
  } else {
    data = (uint8_t *)malloc(length > 0 ? length : 1);
    if (!data) { npdf_value_destroy(&dict_val); return 0; }
    if (length > 0 && !npdf_parser_read_at(p, p->pos, data, length)) {
      free(data); npdf_value_destroy(&dict_val); return 0;
    }
  }""", "stream materialization"),
("""      if (p->size - stream_pos >= 6) {
        is_stream = memcmp(p->data + stream_pos, "stream", 6) == 0;
      }""",
"""      if (p->size - stream_pos >= 6) {
        is_stream = npdf_parser_match_at(p, stream_pos, "stream", 6);
      }""", "stream token")
])

document_h = INTERNAL / "npdf-document.h"
patch(document_h, [
("""typedef struct npdf_document npdf_document;""",
"""typedef struct npdf_document npdf_document;
typedef int (*npdf_document_read_at_fn)(void *context, size_t offset,
                                        uint8_t *dst, size_t length);""", "document source callback"),
("""int npdf_document_open(const uint8_t *data, size_t size, npdf_document **out);""",
"""int npdf_document_open(const uint8_t *data, size_t size, npdf_document **out);
int npdf_document_open_source(npdf_document_read_at_fn read_at, void *context,
                              size_t size, npdf_document **out);""", "document source api")
])

doc = INTERNAL / "npdf-document.c"
patch(doc, [
("""  const uint8_t *data; /* borrowed from the caller */
  size_t data_size;""",
"""  const uint8_t *data;
  size_t data_size;
  npdf_document_read_at_fn source_read_at;
  void *source_context;
  size_t source_base;""", "document fields"),
("""};

/* ------------------------------------------------------------------ */
/* small helpers                                                       */
/* ------------------------------------------------------------------ */""",
"""};

static int npdf_is_ws(uint8_t c);

static int npdf_doc_read_at(const npdf_document *doc, size_t offset,
                            void *dst, size_t length) {
  if (!doc || offset > doc->data_size ||
      length > doc->data_size - offset) return 0;
  if (length == 0) return 1;
  if (doc->data) {
    memcpy(dst, doc->data + offset, length);
    return 1;
  }
  if (!doc->source_read_at || offset > SIZE_MAX - doc->source_base) return 0;
  return doc->source_read_at(doc->source_context, doc->source_base + offset,
                             (uint8_t *)dst, length);
}
static int npdf_doc_byte(const npdf_document *doc, size_t offset,
                         uint8_t *byte) {
  return npdf_doc_read_at(doc, offset, byte, 1);
}
static int npdf_doc_match(const npdf_document *doc, size_t offset,
                          const char *text, size_t length) {
  uint8_t bytes[64];
  if (length > sizeof(bytes) ||
      !npdf_doc_read_at(doc, offset, bytes, length)) return 0;
  return memcmp(bytes, text, length) == 0;
}
static int npdf_doc_parser_read_at(void *context, size_t offset,
                                   uint8_t *dst, size_t length) {
  return npdf_doc_read_at((const npdf_document *)context, offset, dst, length);
}
static void npdf_doc_parser_init(npdf_parser *parser,
                                 const npdf_document *doc) {
  if (doc->data) npdf_parser_init(parser, doc->data, doc->data_size);
  else npdf_parser_init_source(parser, npdf_doc_parser_read_at,
                               (void *)doc, doc->data_size);
  parser->borrow_stream_data = doc->data != NULL;
}
static size_t npdf_doc_skip_ws(const npdf_document *doc, size_t pos,
                               size_t end) {
  uint8_t c;
  while (pos < end && npdf_doc_byte(doc, pos, &c) && npdf_is_ws(c)) pos++;
  return pos;
}
static int npdf_doc_parse_digits(const npdf_document *doc, size_t *pos,
                                 size_t end, uint64_t *out) {
  uint64_t value = 0;
  int has = 0;
  uint8_t c;
  while (*pos < end && npdf_doc_byte(doc, *pos, &c) &&
         c >= '0' && c <= '9') {
    unsigned digit = (unsigned)(c - '0');
    if (value > (UINT64_MAX - digit) / 10) return 0;
    value = value * 10 + digit;
    (*pos)++;
    has = 1;
  }
  if (!has) return 0;
  *out = value;
  return 1;
}
static int npdf_doc_parse_uint_ws(const npdf_document *doc, size_t *pos,
                                  size_t end, uint64_t *out) {
  *pos = npdf_doc_skip_ws(doc, *pos, end);
  return npdf_doc_parse_digits(doc, pos, end, out);
}

/* ------------------------------------------------------------------ */
/* small helpers                                                       */
/* ------------------------------------------------------------------ */""", "document helper block"),
("""  if (!doc->data || !body_offset || header_offset >= doc->data_size) {
    return 0;
  }
  npdf_parser p;
  npdf_parser_init(&p, doc->data, doc->data_size);
  p.pos = header_offset;""",
"""  if ((!doc->data && !doc->source_read_at) ||
      !body_offset || header_offset >= doc->data_size) return 0;
  npdf_parser p;
  npdf_doc_parser_init(&p, doc);
  p.pos = header_offset;""", "body offset parser")
])

# Pointer-free object fallback scanner.
dc = doc.read_text(encoding="utf-8")
start = dc.index("static int npdf_find_indirect_object_body_offset(")
end = dc.index("\n/* ------------------------------------------------------------------ */\n/* trailer merge", start)
dc = dc[:start] + r"""static int npdf_find_indirect_object_body_offset(const npdf_document *doc,
                                                 uint32_t obj_num,
                                                 uint16_t gen_num,
                                                 size_t *offset) {
  if (!doc || doc->data_size == 0 || !offset) return 0;
  char token[64];
  int n = snprintf(token, sizeof(token), "%u %u obj", obj_num, gen_num);
  if (n <= 0 || (size_t)n >= sizeof(token)) return 0;
  size_t token_len = (size_t)n;
  uint8_t before, after;
  for (size_t pos = 0; pos + token_len <= doc->data_size; ++pos) {
    if (!npdf_doc_match(doc, pos, token, token_len)) continue;
    if (pos > 0 && npdf_doc_byte(doc, pos - 1, &before) &&
        !npdf_is_ws(before) && before != '(' && before != ')' &&
        before != '<' && before != '>' && before != '[' && before != ']' &&
        before != '{' && before != '}' && before != '/' && before != '%') continue;
    size_t after_pos = pos + token_len;
    if (after_pos < doc->data_size &&
        npdf_doc_byte(doc, after_pos, &after) &&
        !npdf_is_ws(after) && after != '(' && after != ')' &&
        after != '<' && after != '>' && after != '[' && after != ']' &&
        after != '{' && after != '}' && after != '/' && after != '%') continue;
    if (npdf_compute_object_body_offset(doc, pos, obj_num, gen_num, offset))
      return 1;
  }
  return 0;
}""" + dc[end:]
doc.write_text(dc, encoding="utf-8")


# Replace the whole xref builder with position-based reads. This still builds
# the small object-offset index, but never materializes the PDF source itself.
doc = INTERNAL / "npdf-document.c"
dc = doc.read_text(encoding="utf-8")
start = dc.index("static int npdf_build_object_offset_cache(")
end = dc.index("\n/* ------------------------------------------------------------------ */\n/* decode params extraction", start)
new_function = r"""static int npdf_build_object_offset_cache(npdf_document *doc) {
  const size_t data_size = doc->data_size;
  const char keyword[] = "startxref";
  const size_t keyword_len = sizeof(keyword) - 1;
  if (data_size == 0) {
    npdf_set_error(doc, NPDF_ERROR_MALFORMED, "no data for xref offset cache");
    return 0;
  }
  if (data_size < keyword_len) {
    npdf_set_error(doc, NPDF_ERROR_MALFORMED, "PDF data too small for xref");
    return 0;
  }

  size_t startxref_pos = SIZE_MAX;
  for (size_t pos = data_size - keyword_len;; --pos) {
    if (npdf_doc_match(doc, pos, keyword, keyword_len)) {
      startxref_pos = pos;
      break;
    }
    if (pos == 0) break;
  }
  if (startxref_pos == SIZE_MAX) {
    npdf_set_error(doc, NPDF_ERROR_MALFORMED, "startxref keyword not found");
    return 0;
  }

  size_t cursor = npdf_doc_skip_ws(doc, startxref_pos + keyword_len, data_size);
  uint64_t initial_xref = 0;
  if (!npdf_doc_parse_digits(doc, &cursor, data_size, &initial_xref) ||
      initial_xref >= data_size) {
    npdf_set_error(doc, NPDF_ERROR_MALFORMED, "startxref offset beyond file size");
    return 0;
  }

  /* Recover the xref-stream object for a linearized/truncated file whose
   * trailing startxref value is zero. */
  if (initial_xref == 0) {
    size_t scan_limit = data_size < 65536 ? data_size : 65536;
    int is_linearized = 0;
    for (size_t i = 0; i + 12 < scan_limit; ++i) {
      if (npdf_doc_match(doc, i, "/Linearized", 11)) {
        is_linearized = 1;
        break;
      }
    }
    if (is_linearized) {
      for (size_t i = 0; i + 10 < scan_limit; ++i) {
        if (!npdf_doc_match(doc, i, "/Type", 5)) continue;
        size_t j = npdf_doc_skip_ws(doc, i + 5, scan_limit);
        if (!npdf_doc_match(doc, j, "/XRef", 5)) continue;
        for (size_t k = i; k > 0; --k) {
          if (!npdf_doc_match(doc, k, "obj", 3)) continue;
          size_t obj_start = k;
          uint8_t c;
          while (obj_start > 0 &&
                 npdf_doc_byte(doc, obj_start - 1, &c) && npdf_is_ws(c))
            --obj_start;
          while (obj_start > 0 &&
                 npdf_doc_byte(doc, obj_start - 1, &c) &&
                 c >= '0' && c <= '9') --obj_start;
          while (obj_start > 0 &&
                 npdf_doc_byte(doc, obj_start - 1, &c) && npdf_is_ws(c))
            --obj_start;
          while (obj_start > 0 &&
                 npdf_doc_byte(doc, obj_start - 1, &c) &&
                 c >= '0' && c <= '9') --obj_start;
          initial_xref = obj_start;
          break;
        }
        break;
      }
    }
  }

  npdf_q64 worklist;
  npdf_q64_init(&worklist);
  npdf_imap visited_offsets;
  npdf_imap_init(&visited_offsets);
  if (!npdf_q64_push(&worklist, initial_xref)) {
    npdf_q64_destroy(&worklist);
    npdf_imap_destroy(&visited_offsets);
    return 0;
  }

  int any_entries = 0;
  while (!npdf_q64_empty(&worklist)) {
    uint64_t current_offset = npdf_q64_pop(&worklist);
    if (current_offset >= data_size) continue;
    if (npdf_imap_contains(&visited_offsets, current_offset)) continue;
    npdf_imap_set(&visited_offsets, current_offset, 1, 0);

    if (current_offset + 4 <= data_size &&
        npdf_doc_match(doc, (size_t)current_offset, "xref", 4)) {
      size_t p = (size_t)current_offset + 4;
      p = npdf_doc_skip_ws(doc, p, data_size);
      while (p < data_size) {
        uint8_t c;
        if (!npdf_doc_byte(doc, p, &c)) break;
        if (c == '%') {
          while (p < data_size && npdf_doc_byte(doc, p, &c) &&
                 c != '\n' && c != '\r') ++p;
          p = npdf_doc_skip_ws(doc, p, data_size);
          continue;
        }
        if (p + 7 <= data_size && npdf_doc_match(doc, p, "trailer", 7)) {
          p += 7;
          p = npdf_doc_skip_ws(doc, p, data_size);
          npdf_parser pp;
          npdf_doc_parser_init(&pp, doc);
          pp.pos = p;
          uint8_t ch1, ch2;
          if (!npdf_parser_read(&pp, &ch1) ||
              !npdf_parser_read(&pp, &ch2) || ch1 != '<' || ch2 != '<') {
            npdf_q64_destroy(&worklist);
            npdf_imap_destroy(&visited_offsets);
            return 0;
          }
          npdf_value trailer_val;
          npdf_value_init(&trailer_val);
          npdf_value_set_dict(&trailer_val);
          if (!npdf_parse_dictionary(&pp, &trailer_val)) {
            npdf_value_destroy(&trailer_val);
            npdf_q64_destroy(&worklist);
            npdf_imap_destroy(&visited_offsets);
            return 0;
          }
          npdf_handle_trailer_offsets(doc, &trailer_val, &worklist);
          npdf_value_destroy(&trailer_val);
          break;
        }

        uint64_t first_obj = 0, count = 0;
        if (!npdf_doc_parse_uint_ws(doc, &p, data_size, &first_obj)) break;
        if (!npdf_doc_parse_uint_ws(doc, &p, data_size, &count) ||
            count > 10000000ULL) {
          npdf_q64_destroy(&worklist);
          npdf_imap_destroy(&visited_offsets);
          return 0;
        }
        p = npdf_doc_skip_ws(doc, p, data_size);

        for (uint64_t i = 0; i < count; ++i) {
          uint64_t entry_offset = 0, entry_gen = 0;
          if (p >= data_size ||
              !npdf_doc_parse_digits(doc, &p, data_size, &entry_offset) ||
              entry_offset >= data_size ||
              p >= data_size || !npdf_doc_byte(doc, p, &c) || c != ' ') {
            npdf_q64_destroy(&worklist);
            npdf_imap_destroy(&visited_offsets);
            return 0;
          }
          ++p;
          if (!npdf_doc_parse_digits(doc, &p, data_size, &entry_gen) ||
              p >= data_size || !npdf_doc_byte(doc, p, &c) || c != ' ') {
            npdf_q64_destroy(&worklist);
            npdf_imap_destroy(&visited_offsets);
            return 0;
          }
          ++p;
          if (p >= data_size || !npdf_doc_byte(doc, p, &c)) {
            npdf_q64_destroy(&worklist);
            npdf_imap_destroy(&visited_offsets);
            return 0;
          }
          char entry_type = (char)c;
          ++p;
          while (p < data_size && npdf_doc_byte(doc, p, &c) &&
                 (c == ' ' || c == '\t')) ++p;
          if (p < data_size && npdf_doc_byte(doc, p, &c) && c == '\r') ++p;
          if (p < data_size && npdf_doc_byte(doc, p, &c) && c == '\n') ++p;
          if (entry_type == 'n') {
            npdf_store_entry(doc, (uint32_t)(first_obj + i),
                             (uint16_t)entry_gen, entry_offset);
            any_entries = 1;
          }
        }
        p = npdf_doc_skip_ws(doc, p, data_size);
      }
    } else {
      npdf_parser pp;
      npdf_doc_parser_init(&pp, doc);
      pp.pos = (size_t)current_offset;
      npdf_value xref_obj;
      npdf_value_init(&xref_obj);
      if (!npdf_parse_indirect_object(&pp, &xref_obj)) {
        npdf_value_destroy(&xref_obj);
        continue;
      }
      if (xref_obj.kind != NPDF_VALUE_STREAM) {
        npdf_value_destroy(&xref_obj);
        continue;
      }

      npdf_value *dict = npdf_value_stream_dict(&xref_obj);
      const npdf_value *type_v = npdf_value_dict_get_const(dict, "Type");
      if (type_v && (type_v->kind != NPDF_VALUE_NAME ||
                     strcmp(npdf_value_name(type_v), "XRef") != 0)) {
        npdf_value_destroy(&xref_obj);
        continue;
      }
      const npdf_value *w_v = npdf_value_dict_get_const(dict, "W");
      const npdf_value *size_v = npdf_value_dict_get_const(dict, "Size");
      if (!w_v || w_v->kind != NPDF_VALUE_ARRAY ||
          npdf_value_array_length(w_v) != 3 ||
          !size_v || size_v->kind != NPDF_VALUE_NUMBER) {
        npdf_value_destroy(&xref_obj);
        continue;
      }
      int w[3] = {0, 0, 0}, w_ok = 1;
      for (size_t i = 0; i < 3; ++i) {
        const npdf_value *item = npdf_value_array_get((npdf_value *)w_v, i);
        if (!item || item->kind != NPDF_VALUE_NUMBER) {
          w_ok = 0;
          break;
        }
        int width = (int)npdf_value_as_integer(item);
        if (width < 0 || width > 8) {
          w_ok = 0;
          break;
        }
        w[i] = width;
      }
      if (!w_ok) {
        npdf_value_destroy(&xref_obj);
        continue;
      }

      uint64_t doc_size = (uint64_t)npdf_value_as_integer(size_v);
      uint64_t index_pairs[256];
      size_t index_count = 0;
      const npdf_value *index_v = npdf_value_dict_get_const(dict, "Index");
      if (index_v && index_v->kind == NPDF_VALUE_ARRAY) {
        size_t arr_len = npdf_value_array_length(index_v);
        if (arr_len % 2 != 0 || arr_len > 256) {
          npdf_value_destroy(&xref_obj);
          continue;
        }
        for (size_t i = 0; i < arr_len; ++i) {
          const npdf_value *item = npdf_value_array_get((npdf_value *)index_v, i);
          if (!item || item->kind != NPDF_VALUE_NUMBER) {
            index_count = 0;
            break;
          }
          index_pairs[index_count++] = (uint64_t)npdf_value_as_integer(item);
        }
      } else {
        index_pairs[0] = 0;
        index_pairs[1] = doc_size;
        index_count = 2;
      }

      npdf_decoded_stream decoded =
          npdf_document_decode_stream(doc, &xref_obj, 0, 0);
      if (!decoded.success) {
        npdf_decoded_stream_destroy(&decoded);
        npdf_value_destroy(&xref_obj);
        continue;
      }
      size_t pos = 0;
      const uint8_t *bytes = decoded.data;
      size_t bytes_len = decoded.size;
      for (size_t i = 0; i + 1 < index_count; i += 2) {
        uint64_t obj = index_pairs[i], count = index_pairs[i + 1];
        if (count > doc_size) continue;
        for (uint64_t j = 0; j < count; ++j, ++obj) {
          if (pos > bytes_len) break;
          uint64_t type_field = 1, field2 = 0, field3 = 0;
          if (w[0]) {
            if (pos + (size_t)w[0] > bytes_len) break;
            type_field = 0;
            for (int b = 0; b < w[0]; ++b)
              type_field = (type_field << 8) | bytes[pos++];
          }
          if (w[1]) {
            if (pos + (size_t)w[1] > bytes_len) break;
            for (int b = 0; b < w[1]; ++b)
              field2 = (field2 << 8) | bytes[pos++];
          }
          if (w[2]) {
            if (pos + (size_t)w[2] > bytes_len) break;
            for (int b = 0; b < w[2]; ++b)
              field3 = (field3 << 8) | bytes[pos++];
          }
          if (type_field == 1) {
            npdf_store_entry(doc, (uint32_t)obj, (uint16_t)field3, field2);
            any_entries = 1;
          } else if (type_field == 2) {
            uint64_t key = (uint64_t)obj << 32;
            npdf_imap_set(&doc->object_stream_entries, key,
                          (uint32_t)field2, (uint32_t)field3);
            any_entries = 1;
          }
        }
      }
      npdf_decoded_stream_destroy(&decoded);
      npdf_handle_trailer_offsets(doc, dict, &worklist);
      npdf_value_destroy(&xref_obj);
    }
  }

  npdf_q64_destroy(&worklist);
  npdf_imap_destroy(&visited_offsets);

  if (!any_entries && npdf_imap_count(&doc->object_offsets) == 0 &&
      npdf_imap_count(&doc->object_stream_entries) == 0) {
    const char trailer_kw[] = "trailer";
    const size_t trailer_len = sizeof(trailer_kw) - 1;
    if (data_size >= trailer_len) {
      for (size_t pos = data_size - trailer_len;; --pos) {
        if (npdf_doc_match(doc, pos, trailer_kw, trailer_len)) {
          size_t dict_offset = npdf_doc_skip_ws(doc, pos + trailer_len, data_size);
          npdf_parser pp;
          npdf_doc_parser_init(&pp, doc);
          pp.pos = dict_offset;
          uint8_t ch1, ch2;
          if (npdf_parser_read(&pp, &ch1) && npdf_parser_read(&pp, &ch2) &&
              ch1 == '<' && ch2 == '<') {
            npdf_value trailer_val;
            npdf_value_init(&trailer_val);
            npdf_value_set_dict(&trailer_val);
            if (npdf_parse_dictionary(&pp, &trailer_val))
              npdf_update_trailer(doc, &trailer_val);
            npdf_value_destroy(&trailer_val);
          }
          break;
        }
        if (pos == 0) break;
      }
    }
  }

  if (doc->root == 0 && npdf_imap_count(&doc->object_offsets) > 0) {
    size_t slot = 0;
    if (npdf_imap_first(&doc->object_offsets, &slot)) {
      size_t guard = 0;
      do {
        const npdf_imap_entry *e = npdf_imap_entry_at(&doc->object_offsets, slot);
        uint32_t obj_num = (uint32_t)(e->key >> 32);
        size_t body_offset = (size_t)e->v0;
        if (body_offset < data_size) {
          size_t remaining = data_size - body_offset;
          size_t sample_len = remaining < 256 ? remaining : 256;
          for (size_t i = 0; i + 14 <= sample_len; ++i) {
            if (npdf_doc_match(doc, body_offset + i, "/Type /Catalog", 14)) {
              doc->root = obj_num;
              break;
            }
          }
        }
        if (doc->root != 0 || ++guard > npdf_imap_count(&doc->object_offsets))
          break;
      } while (npdf_imap_next(&doc->object_offsets, &slot));
    }
  }
  if (doc->size == 0) {
    uint32_t max_obj = 0;
    size_t slot = 0;
    if (npdf_imap_first(&doc->object_offsets, &slot)) {
      do {
        const npdf_imap_entry *entry =
            npdf_imap_entry_at(&doc->object_offsets, slot);
        uint32_t obj_num = (uint32_t)(entry->key >> 32);
        if (obj_num > max_obj) max_obj = obj_num;
      } while (npdf_imap_next(&doc->object_offsets, &slot));
    }
    if (max_obj > 0) doc->size = max_obj + 1;
  }
  return any_entries &&
         (npdf_imap_count(&doc->object_offsets) > 0 ||
          npdf_imap_count(&doc->object_stream_entries) > 0);
}"""
dc = dc[:start] + new_function + dc[end:]
# Fix any parser entry points that still assumed the complete in-memory buffer.
dc = dc.replace(
    "  npdf_parser_init(&p, doc->data, doc->data_size);\n  p.borrow_stream_data = 1;",
    "  npdf_doc_parser_init(&p, doc);")
doc.write_text(dc, encoding="utf-8")


# The document header is read through the source callback too. Keep the source
# handle owned by the caller and leave it open until npdf_document_close.
doc = INTERNAL / "npdf-document.c"
dc = doc.read_text(encoding="utf-8")
start = dc.index("static int npdf_open_parse_header(")
end = dc.index("\nvoid npdf_document_close(", start)
new_open = r"""static int npdf_open_parse_header(npdf_document *doc) {
  uint8_t header[8];
  if (doc->data_size < sizeof(header) ||
      !npdf_doc_read_at(doc, 0, header, sizeof(header))) {
    npdf_set_error(doc, NPDF_ERROR_MALFORMED, "data too small");
    return 0;
  }
  size_t pdf_offset = 0;
  if (!(header[0] == '%' && header[1] == 'P' && header[2] == 'D' &&
        header[3] == 'F' && header[4] == '-' && header[6] == '.')) {
    size_t scan_limit = doc->data_size < 4096 ? doc->data_size : 4096;
    int found = 0;
    for (size_t i = 1; i + 7 < scan_limit; ++i) {
      uint8_t candidate[7];
      if (!npdf_doc_read_at(doc, i, candidate, sizeof(candidate))) break;
      if (candidate[0] == '%' && candidate[1] == 'P' &&
          candidate[2] == 'D' && candidate[3] == 'F' &&
          candidate[4] == '-' && candidate[6] == '.') {
        pdf_offset = i;
        found = 1;
        break;
      }
    }
    if (!found) {
      npdf_set_error(doc, NPDF_ERROR_MALFORMED, "PDF header not found");
      return 0;
    }
  }
  if (doc->data) doc->data += pdf_offset;
  else doc->source_base += pdf_offset;
  doc->data_size -= pdf_offset;
  if (!npdf_doc_read_at(doc, 0, header, sizeof(header))) return 0;
  doc->version_major = (int)(header[5] - '0');
  doc->version_minor = (int)(header[7] - '0');
  return 1;
}

static npdf_document *npdf_document_create(void) {
  npdf_document *doc = (npdf_document *)calloc(1, sizeof(npdf_document));
  if (!doc) return NULL;
  doc->last_error_kind = NPDF_ERROR_NONE;
  doc->flate_context = npdf_flate_context_create();
  doc->osc_capacity = NPDF_OBJECT_STREAM_CACHE_CAPACITY;
  npdf_imap_init(&doc->object_offsets);
  npdf_imap_init(&doc->object_stream_entries);
  npdf_imap_init(&doc->object_cache);
  npdf_imap_init(&doc->object_stream_cache);
  npdf_value_init(&doc->trailer);
  doc->osc_data = (uint8_t **)calloc(doc->osc_capacity, sizeof(uint8_t *));
  doc->osc_size = (size_t *)calloc(doc->osc_capacity, sizeof(size_t));
  doc->osc_stream_num = (uint32_t *)calloc(doc->osc_capacity, sizeof(uint32_t));
  doc->osc_order = (size_t *)calloc(doc->osc_capacity, sizeof(size_t));
  if (!doc->osc_data || !doc->osc_size || !doc->osc_stream_num ||
      !doc->osc_order) {
    npdf_document_close(doc);
    return NULL;
  }
  return doc;
}

static int npdf_document_finish_open(npdf_document *doc,
                                     npdf_document **out) {
  if (!npdf_open_parse_header(doc) ||
      !npdf_build_object_offset_cache(doc)) {
    npdf_document_close(doc);
    return 0;
  }
  doc->xref_built = 1;
  npdf_security_init(&doc->security, doc);
  *out = doc;
  return 1;
}

int npdf_document_open(const uint8_t *data, size_t size, npdf_document **out) {
  if (!out || !data) return 0;
  *out = NULL;
  npdf_document *doc = npdf_document_create();
  if (!doc) return 0;
  doc->data = data;
  doc->data_size = size;
  return npdf_document_finish_open(doc, out);
}

int npdf_document_open_source(npdf_document_read_at_fn read_at, void *context,
                              size_t size, npdf_document **out) {
  if (!out || !read_at || size == 0) return 0;
  *out = NULL;
  npdf_document *doc = npdf_document_create();
  if (!doc) return 0;
  doc->source_read_at = read_at;
  doc->source_context = context;
  doc->source_base = 0;
  doc->data_size = size;
  return npdf_document_finish_open(doc, out);
}"""
dc = dc[:start] + new_open + dc[end:]
# Replace the remaining direct parser initialization on the full source.
dc = dc.replace(
    "  npdf_parser p;\n  npdf_parser_init(&p, doc->data, doc->data_size);\n  p.borrow_stream_data = 1;\n  p.pos = body_offset;",
    "  npdf_parser p;\n  npdf_doc_parser_init(&p, doc);\n  p.pos = body_offset;")
doc.write_text(dc, encoding="utf-8")

print("Applied source-aware NanoPDF parser and document primitives")
