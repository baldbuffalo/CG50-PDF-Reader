#!/usr/bin/env sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
DEPS="$ROOT/.deps/tspdf"
VERSION="v0.5.1"
mkdir -p "$ROOT/.deps"
if [ ! -d "$DEPS/.git" ]; then
  rm -rf "$DEPS"
  git clone --depth 1 --branch "$VERSION" https://github.com/be-lang/tspdf.git "$DEPS"
fi
make -C "$DEPS" amalgamation
test -s "$DEPS/build/amalgamation/tspdf.c"
test -s "$DEPS/build/amalgamation/tspdf.h"
echo "Prepared tspdf $VERSION"
