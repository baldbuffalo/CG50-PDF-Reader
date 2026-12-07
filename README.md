# CG50 PDF Reader

A native PDF text reader for the Casio fx-CG50. It opens the original PDF file from calculator storage; it does not convert pages into images.

## Implemented in this build

- Native fx-CG50 add-in UI using fxSDK and gint.
- PDF file browser for calculator storage.
- Real PDF parsing through the pinned tspdf v0.5.1 C library.
- Page tree and page count parsing.
- Layout-preserving text extraction from PDF pages.
- Previous/next page navigation and vertical scrolling.
- Jump to a page number.
- Save the last reading position in CG50PDF.BMK.
- One page/document context is kept active at a time to reduce memory use.
- A 2 MiB input limit is enforced as a conservative initial memory safeguard.

## Current limitation — text reader, not a full graphical renderer

The app displays extracted PDF text. It does not yet rasterize full page artwork. Scanned/image-only pages, embedded photos, charts, vector illustrations, annotations, and complex typography will not appear in this version. For those documents, a graphics renderer and image decoder still need to be implemented.

PDF files remain PDF files on the calculator. No page image export or photo-taking is involved.

## Build on WSL Ubuntu

Install fxSDK/gint and standard build tools first. From the repository root:

    sh scripts/bootstrap-pdf-engine.sh
    fxsdk build-cg

The first command downloads tspdf v0.5.1 source and generates a local amalgamated C source under .deps. The PDF engine is compiled into the add-in; it is not installed separately on the calculator.

The resulting add-in is named CG50PDF.g3a in the fxSDK build output.

## Host tests

    sh tests/run-host-tests.sh

This runs PDF header validation, storage path tests, and a real parser/text extraction test using tests/fixtures/minimal.pdf.

## Install on the fx-CG50

1. Build CG50PDF.g3a.
2. Connect the calculator in USB Flash mode.
3. Copy CG50PDF.g3a and your .pdf files to the calculator storage root.
4. Safely eject and launch PDF Reader from the main menu.

## Controls

| Key | Action |
|---|---|
| EXE on home | Browse PDF files |
| UP / DOWN | Select file |
| EXE on selected file | Open PDF |
| LEFT / RIGHT | Previous / next page |
| UP / DOWN in reader | Scroll text vertically |
| F1 | Jump to page |
| EXIT | Back / close |

## Project layout

- src/main.c — calculator UI and controls.
- src/storage/ — PDF file discovery and path handling.
- src/pdf/pdf_reader.c — parser adapter and page text access.
- src/pdf/pdf_document.c — PDF header validation helper.
- .deps/tspdf/ — downloaded build-only parser dependency (ignored).
- tests/ — host tests and sample PDF.

## Third-party license

tspdf v0.5.1 is MIT-licensed. See THIRD_PARTY_NOTICES.md.
