#!/usr/bin/env python3
"""Keep NanoPDF's retained object memory bounded for calculator file sources."""
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve()
document = root / "npdf" / "internal" / "npdf-document.c"
source = document.read_text(encoding="utf-8")
marker = "/* CG50 file-source low-memory cache profile. */"

if marker in source:
    print("NanoPDF file-source low-memory profile already applied")
    raise SystemExit(0)

def replace_once(old: str, new: str, label: str) -> None:
    global source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one match, found {count}")
    source = source.replace(old, new, 1)

replace_once(
    "#define NPDF_OBJECT_STREAM_CACHE_CAPACITY 4",
    "#define NPDF_OBJECT_STREAM_CACHE_CAPACITY 1",
    "object-stream cache capacity",
)

replace_once(
    """if (npdf_should_cache_resolved_object(&from_stream)) {
          npdf_cache_object(doc, key, &from_stream);
        }""",
    """/* File-backed calculator documents reparse objects on demand instead
         * of retaining a second copy of every dictionary/array. */
        if (!doc->source_read_at &&
            npdf_should_cache_resolved_object(&from_stream)) {
          npdf_cache_object(doc, key, &from_stream);
        }""",
    "object-stream result cache",
)

replace_once(
    """if (npdf_should_cache_resolved_object(&result.value)) {
    npdf_cache_object(doc, key, &result.value);
  }""",
    """/* Avoid an unbounded document-lifetime copy of parsed objects when the
   * source itself is already file-backed. */
  if (!doc->source_read_at &&
      npdf_should_cache_resolved_object(&result.value)) {
    npdf_cache_object(doc, key, &result.value);
  }""",
    "regular object result cache",
)

source = source.replace(
    "#define NPDF_OBJECT_STREAM_CACHE_CAPACITY 1",
    "#define NPDF_OBJECT_STREAM_CACHE_CAPACITY 1\n" + marker,
    1,
)
document.write_text(source, encoding="utf-8")
print("Applied NanoPDF file-source low-memory cache profile")
