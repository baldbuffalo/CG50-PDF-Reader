#!/usr/bin/env sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
DEPS="$ROOT/.deps/nanopdf"
PIN="27a0582456509df1f6995ae5467ccfa52e689446"
URL="https://github.com/lighttransport/nanopdf.git"

if [ ! -d "$DEPS/.git" ]; then
  mkdir -p "$ROOT/.deps"
  git clone --filter=blob:none --no-checkout "$URL" "$DEPS"
fi

git -C "$DEPS" fetch --depth 1 origin "$PIN"
git -C "$DEPS" sparse-checkout init --no-cone
printf '%s\n' \
  '/npdf/' \
  '/ncrypto/' \
  '/src/third_party/miniz.c' \
  '/src/third_party/miniz.h' \
  '/src/third_party/stb_truetype.h' \
  '/src/third_party/stb_image.h' \
  | git -C "$DEPS" sparse-checkout set --no-cone --stdin
git -C "$DEPS" checkout --detach "$PIN"

# Apply the local file-backed input adapter once to the pinned NanoPDF source.
if ! grep -q "npdf_document_open_source" "$DEPS/npdf/internal/npdf-document.h"; then
  python3 "$ROOT/scripts/patch-nanopdf-file-source.py" "$DEPS"
fi

# Avoid walking and caching every page object just to count pages.
python3 "$ROOT/scripts/patch-nanopdf-page-count.py" "$DEPS"
# Keep the document-lifetime object cache small on calculator file sources.
python3 "$ROOT/scripts/patch-nanopdf-file-memory.py" "$DEPS"
# Show which internal document-open phase is active if the calculator traps.
python3 "$ROOT/scripts/patch-nanopdf-open-debug.py" "$DEPS"
# Split classic-xref parsing from object-offset lookup and map insertion.
python3 "$ROOT/scripts/patch-nanopdf-xref-debug.py" "$DEPS"
# Upgrade diagnostics on existing checkouts without deleting the dependency cache.
python3 "$ROOT/scripts/patch-nanopdf-xref-map-debug-v2.py" "$DEPS"
# Reserve the classic-xref map before processing individual records.
python3 "$ROOT/scripts/patch-nanopdf-xref-reserve.py" "$DEPS"
# Identify the exact xref row/map operation if the calculator traps.
python3 "$ROOT/scripts/patch-nanopdf-xref-step-debug.py" "$DEPS"

for file in \
  npdf/npdf.h \
  npdf/internal/npdf-render.c \
  npdf/internal/npdf-document.c \
  ncrypto/src/nc_aes.c \
  ncrypto/src/nc_hash.c \
  src/third_party/miniz.c \
  src/third_party/stb_truetype.h \
  src/third_party/stb_image.h
do
  test -s "$DEPS/$file"
done

echo "Prepared NanoPDF C11 renderer at $PIN"
