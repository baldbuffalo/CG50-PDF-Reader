#!/usr/bin/env sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
PDF_TEST="$ROOT/tests/.pdf-document-tests"
STORAGE_TEST="$ROOT/tests/.file-browser-tests"
trap 'rm -f "$PDF_TEST" "$STORAGE_TEST"' EXIT HUP INT TERM

cc -std=c11 -Wall -Wextra -Werror -pedantic \
    "$ROOT/src/pdf/pdf_document.c" \
    "$ROOT/tests/test_pdf_document.c" \
    -o "$PDF_TEST"

cc -std=c11 -Wall -Wextra -Werror -pedantic \
    "$ROOT/src/storage/file_browser.c" \
    "$ROOT/tests/test_file_browser.c" \
    -o "$STORAGE_TEST"

cd "$ROOT"
"$PDF_TEST"
"$STORAGE_TEST"
printf '%s\n' 'Storage tests passed.'
