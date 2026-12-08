# CG50 PDF Reader

A native PDF page viewer for the Casio fx-CG50. Copy ordinary `.pdf` files to calculator storage, open the app, and it searches the accessible storage for them. The reader renders the PDF page itself; it does not display extracted text as a substitute for the page and does not create or require separate page-image files.

## Current implementation

- Scans all accessible calculator storage mounts recursively, including nested directories.
- Lists up to 128 discovered PDFs using their full paths, and opens each file in place.
- Renders the visible section of the original PDF page using the pinned NanoPDF pure-C11 renderer.
- Displays text, vector artwork and supported embedded images together as one page.
- Renders in the fx-CG50's native RGB565 full-colour format (65,536 possible colours), without reducing pages to a small fixed palette.
- Scrolls vertically through long pages and moves between PDF pages.
- Saves the last opened file and page in `CG50PDF.BMK`.
- Renders only the visible part of a page at a time to limit temporary framebuffer memory.
- Leaves the original PDF file unchanged.

The app searches `/storage`, `/fls0` and `/`, merging accessible results and removing duplicate paths when mounts overlap. Directory recursion is limited to 12 levels and the library stores up to 128 results. There is no hard-coded PDF file-size limit. The reader currently loads the complete source PDF into memory because the NanoPDF parser uses an in-memory document buffer. To make this practical on the fx-CG50, the app registers an additional 3.125 MiB DRAM arena with gint's allocator, using only the hardware-verified DRAM region `0x8C4E0000`–`0x8C800000` (P1 mapping). The lower DRAM ranges are deliberately excluded because they contain OS data, the add-in stack/scratch area, and the OS heap. This is in addition to the standard heap; actual usable space is still shared by the PDF source buffer, parser objects, decoded streams, and renderer.

## Display fidelity and PDF support

The viewer uses the PDF page's coordinates and layout, then rasterizes the visible portion at the calculator's 384 × 216 screen resolution. It renders to the fx-CG50's native 16-bit RGB565 display format, which supports 65,536 colours. Pages are scaled to fit the screen, and source colours are rounded to the closest colour the display can represent.

The renderer supports ordinary PDF text, vector paths, common image XObjects and several PDF image encodings. Some advanced PDF features are not fully rendered, including advanced transparency and patterns; JPEG2000 (JPX) decoding is limited to single-tile images, and XFA forms are unsupported. Password-protected/encrypted PDFs and unusual font/image combinations may also fail. Complex or very large documents may exceed the calculator's available working memory even though there is no artificial file-size threshold.

## Build on WSL Ubuntu

Install fxSDK/gint, CMake, Git and a C toolchain first. From the repository root:

    sh scripts/bootstrap-pdf-engine.sh
    fxsdk build-cg

The bootstrap script downloads the pinned NanoPDF source revision into the ignored `.deps/nanopdf` folder. The PDF renderer is compiled into the add-in and does not need to be installed on the calculator separately.

The resulting add-in is named `CG50PDF.g3a` in the fxSDK build output.

## Host tests

    sh tests/run-host-tests.sh

The host tests cover PDF validation, recursive discovery of PDFs in nested directories, page parsing, viewport rasterization and scrolling.

## Install on the fx-CG50

1. Build `CG50PDF.g3a`.
2. Connect the calculator in USB Flash mode.
3. Copy `CG50PDF.g3a` and your original `.pdf` files anywhere in accessible calculator storage. Subfolders are searched too.
4. Safely eject and launch PDF Reader from the main menu.

You do not need a special PDF folder and do not need to convert PDFs to images.

## Controls

| Key | Action |
|---|---|
| EXE on home | Scan calculator storage |
| UP / DOWN in library | Select a PDF |
| EXE on selected PDF | Open it |
| LEFT / RIGHT in viewer | Previous / next page |
| UP / DOWN in viewer | Scroll the current page |
| F1 | Jump to a page number |
| EXIT | Back / close |

## Project layout

- `src/main.c` — calculator UI, display and controls.
- `src/storage/file_browser.c` — recursive full-mount PDF discovery.
- `src/pdf/pdf_reader.c` — NanoPDF parser adapter, viewport renderer and RGB565 conversion.
- `src/pdf/pdf_document.c` — PDF header validation helper.
- `.deps/nanopdf/` — pinned build-only third-party renderer source (ignored).
- `tests/` — host tests and a sample PDF.

## Third-party licenses

The NanoPDF renderer is Apache-2.0 licensed. Its required license text is included in `LICENSES/Apache-2.0.txt`. See `THIRD_PARTY_NOTICES.md` for bundled dependency attributions.
