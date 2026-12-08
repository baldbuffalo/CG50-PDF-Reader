#!/usr/bin/env python3
"""Avoid loading and caching every page just to obtain the PDF page count."""
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve()
document = root / "npdf" / "internal" / "npdf-document.c"
source = document.read_text(encoding="utf-8")
marker = "/* File-backed page-count optimization: use the page-tree /Count. */"

if marker in source:
    print("NanoPDF page-count optimization already applied")
    raise SystemExit(0)

start = source.index("uint32_t npdf_document_page_count(npdf_document *doc) {")
end = source.index("\nint npdf_document_get_page(", start)

replacement = r"""/* File-backed page-count optimization: use the page-tree /Count.
 * Walking the whole page tree just to count pages loads every page object.
 * The document loader caches non-stream objects, which needlessly retains
 * the entire page tree before the user even opens page 1. /Count is the
 * standard total-page field on the /Pages root. Keep the traversal fallback
 * for PDFs which omit or malform it. */
uint32_t npdf_document_page_count(npdf_document *doc) {
  if (!doc) return 0;

  npdf_value pages;
  if (!npdf_document_get_pages(doc, &pages)) return 0;

  const npdf_value *declared_count =
      npdf_value_dict_get_const(&pages, "Count");
  if (declared_count && declared_count->kind == NPDF_VALUE_NUMBER &&
      declared_count->is_integer) {
    int64_t value = npdf_value_as_integer(declared_count);
    if (value >= 0 && (uint64_t)value <= UINT32_MAX) {
      npdf_value_destroy(&pages);
      return (uint32_t)value;
    }
  }

  npdf_imap visited;
  npdf_imap_init(&visited);
  uint32_t count = 0;
  uint32_t cur = 0;
  npdf_pages_walk(doc, &pages, 0, &cur, NULL, &count, 0, &visited);
  npdf_imap_destroy(&visited);
  npdf_value_destroy(&pages);
  return count;
}"""

document.write_text(source[:start] + replacement + source[end:], encoding="utf-8")
print("Applied NanoPDF page-count optimization")
