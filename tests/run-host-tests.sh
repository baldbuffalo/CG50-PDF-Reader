#!/usr/bin/env sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
PDF_TEST="$ROOT/tests/.pdf-document-tests"
STORAGE_TEST="$ROOT/tests/.file-browser-tests"
READER_TEST="$ROOT/tests/.pdf-reader-tests"
trap 'rm -f "$PDF_TEST" "$STORAGE_TEST" "$READER_TEST"' EXIT HUP INT TERM
[ -s "$ROOT/.deps/tspdf/build/amalgamation/tspdf.c" ] || sh "$ROOT/scripts/bootstrap-pdf-engine.sh"
INC="$ROOT/.deps/tspdf/build/amalgamation"
cc -std=c11 -Wall -Wextra -Werror -pedantic "$ROOT/src/pdf/pdf_document.c" "$ROOT/tests/test_pdf_document.c" -o "$PDF_TEST"
cc -std=c11 -Wall -Wextra -Werror -pedantic "$ROOT/src/storage/file_browser.c" "$ROOT/tests/test_file_browser.c" -o "$STORAGE_TEST"
cc -std=c11 -Wall -Wextra -Werror -pedantic -O2 -I"$INC" "$INC/tspdf.c" "$ROOT/src/pdf/pdf_reader.c" "$ROOT/tests/test_pdf_reader.c" -lm -o "$READER_TEST"
cd "$ROOT"
"$PDF_TEST"; "$STORAGE_TEST"; "$READER_TEST"
