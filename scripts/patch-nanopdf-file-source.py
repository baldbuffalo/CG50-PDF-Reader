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

print("Applied source-aware NanoPDF parser and document primitives")
