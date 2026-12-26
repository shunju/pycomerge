# Example sources

The MIT license covers the pycomerge software. The source documents have
their own reuse terms.

## Jin2023

Jiaye Jin, Toshiki Wulf, Marcel Jorewitz, Thomas Heine, and Knut R. Asmis, “Vibrational spectroscopy of Cu⁺(H₂)₄: about anharmonicity and fluxionality,”
*Physical Chemistry Chemical Physics* **25** (2023), 5262–5270.
[Original article](https://doi.org/10.1039/D2CP05802B) · [CC BY 4.0 International](https://creativecommons.org/licenses/by/4.0/).

The files reproduce the four archived OCR/LLM-assisted readings of an
excerpt. Transcription and formatting may differ from the original. Each
input adds an attribution header to the preserved reading. The shared input header
records the citation, CC BY 4.0 license, and transcription changes.
Generated comparisons include the header.

## Transcription workflow

The first page was extracted to Markdown using PyMuPDF4LLM and rasterised with PyMuPDF. OCR on the rasterised page was performed using ocrmypdf. Inference was performed with llama.cpp 1.1.0 at temperature 0 with context shifting disabled.

## Per-reading model provenance

- **Gemma** ([reading](Jin2023-gemma.txt)). [Gemma 4 12B IT Q4_K_M](https://huggingface.co/unsloth/gemma-4-12b-it-GGUF/resolve/main/gemma-4-12b-it-Q4_K_M.gguf), downloaded 2026-11-28.
  SHA-256 `0a270ec9fe6b34f4a0d33992b6135117b484ebc4766ab76b51d4ae8c457e4c42`.
  Model inputs: Extracted Markdown, OCR text, and the rasterised page.
- **Granite** ([reading](Jin2023-granite.txt)). [IBM Granite 4.2 8B Q4_K_M](https://huggingface.co/ibm-granite/granite-4.2-8b-GGUF/resolve/main/granite-4.2-8b-Q4_K_M.gguf), downloaded 2026-12-23.
  SHA-256 `16a9369d0805f80b7377d25d87f937a90c05dc04ad79173a52001e42c9aab311`.
  Model inputs: Extracted Markdown and OCR text.
- **Ornith** ([reading](Jin2023-ornith.txt)). [Ornith 1.5 9B Q4_K_M](https://huggingface.co/ornith-ai/Ornith-1.5-9B-GGUF/resolve/main/Ornith-1.5-9B-Q4_K_M.gguf), downloaded 2026-12-14.
  SHA-256 `70c112196e0b7023803c9762752e46d29e612a92c83f995bc3ba1ceb07e8fab6`.
  Model inputs: Extracted Markdown and OCR text.
- **Quark** ([reading](Jin2023-quark.txt)). [FirstPrinciplesLabs Quark](https://huggingface.co/shunju26/quark-Q4_K_M-GGUF/resolve/main/quark-q4_k_m.gguf), downloaded 2026-12-23.
  SHA-256 `f6bd649f973853f9c0a9993e7e39e47d19d981c41ef36f846e7217faeac77a32`.
  Model inputs: Extracted Markdown and OCR text.
