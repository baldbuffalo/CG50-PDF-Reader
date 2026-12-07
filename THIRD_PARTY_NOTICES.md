# Third-party notices

This project builds the pure-C11 reader and page renderer from [NanoPDF](https://github.com/lighttransport/nanopdf), pinned to commit `27a0582456509df1f6995ae5467ccfa52e689446` (2026-09-26). The NanoPDF source is licensed under Apache License 2.0; the full license text is included at [LICENSES/Apache-2.0.txt](LICENSES/Apache-2.0.txt).

The selected NanoPDF C11 source set also includes or uses the following third-party components:

- **miniz 3.0.0** — Rich Geldreich; public domain / Unlicense. The attribution and dedication are retained in the upstream source.
- **stb_truetype 1.26** — Sean Barrett and contributors; MIT / public domain. Its license terms are retained at the end of the upstream header.\n- **stb_image 2.30** — Sean Barrett and contributors; MIT / public domain. The JPEG decoder is compiled into NanoPDF's DCT decoder, and its license terms are retained in the upstream header.
- **CCITT Fax decoder** — ported from PDFium; The PDFium Authors / Foxit Software Inc.; BSD-3-Clause and Apache-2.0. The relevant SPDX and attribution notices are retained in the upstream source.

The app itself does not bundle PDF files supplied by users. User PDFs remain user data and are not modified by the reader.
