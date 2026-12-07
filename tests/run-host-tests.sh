#!/usr/bin/env sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
DEPS="$ROOT/.deps/nanopdf"
PDF_TEST="$ROOT/tests/.pdf-document-tests"
STORAGE_TEST="$ROOT/tests/.file-browser-tests"
READER_TEST="$ROOT/tests/.pdf-reader-tests"
trap 'rm -f "$PDF_TEST" "$STORAGE_TEST" "$READER_TEST"' EXIT HUP INT TERM

[ -s "$DEPS/npdf/npdf.h" ] || sh "$ROOT/scripts/bootstrap-pdf-engine.sh"

INCLUDES="-I$DEPS/npdf -I$DEPS/npdf/internal -I$DEPS/ncrypto/include -I$DEPS/src/third_party"
SOURCES="
$DEPS/npdf/internal/npdf-log.c
$DEPS/npdf/internal/npdf-stream.c
$DEPS/npdf/internal/npdf-imap.c
$DEPS/npdf/internal/npdf-object.c
$DEPS/npdf/internal/npdf-parser.c
$DEPS/npdf/internal/npdf-content.c
$DEPS/npdf/internal/npdf-filter.c
$DEPS/npdf/internal/npdf-flate.c
$DEPS/npdf/internal/npdf-ccitt.c
$DEPS/npdf/internal/npdf-cff.c
$DEPS/npdf/internal/npdf-dct.c
$DEPS/npdf/internal/npdf-image.c
$DEPS/npdf/internal/npdf-render.c
$DEPS/npdf/internal/npdf-color.c
$DEPS/npdf/internal/npdf-function.c
$DEPS/npdf/internal/npdf-type1.c
$DEPS/npdf/internal/npdf-security.c
$DEPS/npdf/internal/npdf-truetype.c
$DEPS/npdf/internal/npdf-writer.c
$DEPS/npdf/internal/npdf-text.c
$DEPS/npdf/internal/npdf-document.c
$DEPS/ncrypto/src/nc_aes.c
$DEPS/ncrypto/src/nc_hash.c
$DEPS/src/third_party/miniz.c
"

cc -D_DEFAULT_SOURCE -std=c11 -Wall -Wextra -Werror -pedantic \
  "$ROOT/src/pdf/pdf_document.c" "$ROOT/tests/test_pdf_document.c" \
  -o "$PDF_TEST"
cc -D_DEFAULT_SOURCE -std=c11 -Wall -Wextra -Werror -pedantic \
  "$ROOT/src/storage/file_browser.c" "$ROOT/tests/test_file_browser.c" \
  -o "$STORAGE_TEST"

# Vendor sources are built without -Werror because strict warning policies can
# vary across compilers; the app adapter and test remain warning-clean.
# shellcheck disable=SC2086
cc -D_DEFAULT_SOURCE -std=c11 -O2 $INCLUDES $SOURCES \
  "$ROOT/src/pdf/pdf_reader.c" "$ROOT/tests/test_pdf_reader.c" \
  -lm -o "$READER_TEST"

cd "$ROOT"
"$PDF_TEST"
"$STORAGE_TEST"
"$READER_TEST"
