# Example sources

The MIT license covers the pycomerge software. The source documents have
their own reuse terms.

## Workshop tutorial

`workshop/workshop-a.txt` and `workshop/workshop-b.txt` are original fictional notices for the
[CLI guide](../DOCUMENTATION.md).

## Jin2023

Jiaye Jin, Toshiki Wulf, Marcel Jorewitz, Thomas Heine, and Knut R. Asmis, “Vibrational spectroscopy of Cu⁺(H₂)₄: about anharmonicity and fluxionality,”
*Physical Chemistry Chemical Physics* **25** (2023), 5262–5270.
[Original article](https://doi.org/10.1039/D2CP05802B) · [CC BY 4.0 International](https://creativecommons.org/licenses/by/4.0/).

The files reproduce the four archived OCR/LLM-assisted readings of an
excerpt. Transcription and formatting may differ from the original. Each
input adds an attribution header to the preserved reading. The shared input header
records the citation, CC BY 4.0 license, and transcription changes.
Generated comparisons include the header.

## Frankenstein

The Frankenstein comparison uses the complete creation chapter from Mary
Wollstonecraft Shelley's English editions: volume I, chapter IV (1818) and
chapter V (1831). The historical novel text is public domain
in the United States and Germany. The digital readings were prepared by
Greg Weeks, Mary Meehan, and the Online Distributed Proofreading Team. The
1818 ebook also credits Richard Tonsing for revision.

The example files reproduce the historical text with the supplied fixed-width
line breaks. Modern transcriber notes and ebook packaging were omitted.
The eBook numbers and source links appear in the files. See [1818](https://www.gutenberg.org/ebooks/41445),
[1831](https://www.gutenberg.org/ebooks/42324), and [Project Gutenberg's redistribution terms](https://www.gutenberg.org/policy/license.html).

## NIST

The NIST readings are variations of the checklist on printed pages v–vi
of [NIST SP 811, 2008 edition](https://doi.org/10.6028/NIST.SP.811e2008).

Republished courtesy of the National Institute of Standards and Technology.
The [NIST Technical Series Publications reuse terms](https://www.nist.gov/open/license) apply.
These modified OCR and LLM-assisted transcriptions may contain errors and
are not official NIST publications.

## Transcription workflow

- **Jin2023.** The first page was extracted to Markdown using PyMuPDF4LLM and rasterised with PyMuPDF. OCR on the rasterised page was performed using ocrmypdf.
- **NIST.** Pages v and vi (PDF pages 7 and 8) were extracted to Markdown using PyMuPDF4LLM and rasterised with PyMuPDF. OCR on the rasterised pages was performed using ocrmypdf. Each NIST file concatenates the two separately processed pages.
- **Both sets.** Inference was performed with llama.cpp 1.1.0 at temperature 0 with context shifting disabled.

## Per-reading model provenance

The Jin2023 and NIST sets use the same model downloads and inference settings
for corresponding readings. The input headers record the source and reuse terms.

- **Gemma** ([Jin2023](jin2023/Jin2023-gemma.txt), [NIST](nist/nist-gemma.txt)). [Gemma 4 12B IT Q4_K_M](https://huggingface.co/unsloth/gemma-4-12b-it-GGUF/resolve/main/gemma-4-12b-it-Q4_K_M.gguf), downloaded 2026-11-28.
  SHA-256 `0a270ec9fe6b34f4a0d33992b6135117b484ebc4766ab76b51d4ae8c457e4c42`.
  Model inputs: Extracted Markdown, OCR text, and the rasterised page.
- **Granite** ([Jin2023](jin2023/Jin2023-granite.txt), [NIST](nist/nist-granite.txt)). [IBM Granite 4.2 8B Q4_K_M](https://huggingface.co/ibm-granite/granite-4.2-8b-GGUF/resolve/main/granite-4.2-8b-Q4_K_M.gguf), downloaded 2026-12-23.
  SHA-256 `16a9369d0805f80b7377d25d87f937a90c05dc04ad79173a52001e42c9aab311`.
  Model inputs: Extracted Markdown and OCR text.
- **Ornith** ([Jin2023](jin2023/Jin2023-ornith.txt), [NIST](nist/nist-ornith.txt)). [Ornith 1.5 9B Q4_K_M](https://huggingface.co/ornith-ai/Ornith-1.5-9B-GGUF/resolve/main/Ornith-1.5-9B-Q4_K_M.gguf), downloaded 2026-12-14.
  SHA-256 `70c112196e0b7023803c9762752e46d29e612a92c83f995bc3ba1ceb07e8fab6`.
  Model inputs: Extracted Markdown and OCR text.
- **Quark** ([Jin2023](jin2023/Jin2023-quark.txt), [NIST](nist/nist-quark.txt)). [FirstPrinciplesLabs Quark](https://huggingface.co/shunju26/quark-Q4_K_M-GGUF/resolve/main/quark-q4_k_m.gguf), downloaded 2026-12-23.
  SHA-256 `f6bd649f973853f9c0a9993e7e39e47d19d981c41ef36f846e7217faeac77a32`.
  Model inputs: Extracted Markdown and OCR text.

The [mock Jin review](jin-review/README.md) combines the four Jin2023
transcriptions under the same CC BY 4.0 attribution above. It changes
formatting, paragraph order and selected readings, and removes OCR debris.

The Alder catchment survey in water-report/ is original fictional test
data. Its measurements, stations and QC records have no observational basis.
