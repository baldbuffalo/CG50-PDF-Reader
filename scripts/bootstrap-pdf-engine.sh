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
mkdir -p "$DEPS/build/amalgamation"
# Generate the single-file source directly. The upstream make target also
# compiles its optional demo with stricter host flags, which are unrelated to
# the fx-CG cross-build and can fail on newer C compilers.
sh "$DEPS/scripts/amalgamate.sh" "$DEPS/build/amalgamation"
test -s "$DEPS/build/amalgamation/tspdf.c"
test -s "$DEPS/build/amalgamation/tspdf.h"
echo "Prepared tspdf $VERSION"
