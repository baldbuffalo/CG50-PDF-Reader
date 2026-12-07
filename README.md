# CG50 PDF Reader

A native PDF-reader add-in for the Casio fx-CG50.

The goal is to open **actual PDF files stored on the calculator**. The document stays in PDF format; pages will be parsed and drawn to the calculator display as you read them. This project is not a PDF-to-image converter.

## Current status

This repository is at the initial development stage.

Implemented in the starter app:
- fx-CG50 .g3a add-in project using fxSDK and gint.
- On-calculator browser for PDF files in the calculator's storage root.
- PDF signature and version validation, plus file-size reporting.
- Host-side tests for the PDF validator and storage-path helper.

Not implemented yet:
- PDF object and cross-reference parsing.
- Compressed stream decoding.
- Page tree traversal and page counting.
- Text, vector, and embedded-image rendering.
- Page navigation, zoom, search, and bookmarks.

The current app is a development foundation, **not yet a usable PDF reader**. The next milestone is a real PDF parser and a first text-only page renderer.

## Build requirements

- fxSDK with the fx-CG toolchain.
- gint 2.9 or newer.
- CMake (fxSDK invokes it with the correct cross-compilation toolchain).

The fxSDK supports the fx-CG50 and provides the fxsdk build-cg command for producing a .g3a add-in.

## Build

From the repository root, in an environment where fxSDK and gint are installed:

    fxsdk build-cg

The add-in is generated as CG50PDF.g3a in the build output directory.

## Host-side tests

The PDF header validator and storage-path helper have small host tests that do not need the fxSDK:

    sh tests/run-host-tests.sh

## Install on the calculator

1. Build CG50PDF.g3a.
2. Connect the fx-CG50 to the computer and select its USB Flash/storage connection.
3. Copy CG50PDF.g3a to the calculator drive root.
4. Safely eject the calculator. **PDF Reader** should appear in the calculator's main menu.

For the current file-browser prototype, copy test PDFs to the calculator's storage root. The app checks the common gint storage mount paths.

## Controls (current prototype)

- EXE: open the selected PDF or activate the highlighted action.
- UP / DOWN: move through the PDF list.
- EXIT: go back or leave the add-in.

## Development plan

1. **Native shell and storage** — add-in target, calculator UI, PDF discovery, and file validation.
2. **PDF structure** — safe file reader, object/xref lookup, trailer/catalog, page tree, and explicit handling of unsupported/encrypted files.
3. **First page renderer** — content-stream parsing and text layout for a documented subset of PDFs.
4. **Graphics and fonts** — common font encodings, vector paths, and image XObjects.
5. **Reader features** — page navigation, zoom/pan, search, bookmarks, and resume position.
6. **Compatibility and performance** — test on real fx-CG50 hardware and expand the supported PDF subset without exhausting calculator memory.

The PDF engine will be designed around bounded memory use: it should read and process one page at a time instead of loading an entire document into RAM.

## Project layout

- src/main.c — add-in entry point and screens.
- src/storage/ — calculator storage discovery and PDF listing.
- src/pdf/ — PDF document validation and, in future milestones, parsing/rendering.
- assets-cg/ — fx-CG50 main-menu icons.
- docs/ARCHITECTURE.md — technical design notes.
- tests/ — host-side tests and PDF fixtures.

## References

- [fxSDK](https://github.com/Insoft-UK/fxSDK) — build system and toolchain integration.
- [gint](https://github.com/Insoft-UK/gint) — calculator runtime, display, keyboard, and filesystem APIs.
- [fx-CG50 file-system example](https://github.com/varunaditya-plus/cg50-filesystem) — a small reference for storage access from an add-in.
