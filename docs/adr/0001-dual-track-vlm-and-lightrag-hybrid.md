# ADR 0001: Dual-Track Vision-OCR, Indonesian Lex-Aware Chunking, and LightRAG Hybrid Graph

- **Status:** Accepted
- **Date:** 2026-12-03

## Context
Indonesian statutory PDFs hosted on JDIH portals (such as *Peraturan Presiden Nomor 76 Tahun 2013*) are predominantly rasterized page scans (`1 full-page bitmap/page`) containing either no text layer or heavily corrupted legacy OCR (e.g., `bcrz pada tanggai diund:g~·-`, `negLrmasi birokrasi`, `Bistok-Suil bolon`, and omitted Presidential Garuda headers). Furthermore, legal analysts need to verify **visual authenticity markers**—such as the Garuda Pancasila emblem, promulgation signatures, wet institutional stamps, and tabular appendices—while keeping local developer setup fast and free of multi-gigabyte CUDA dependencies.

## Decision
1. **High-DPI Page Rasterization (`pypdfium2` + `Pillow`):** Render every page to crisp PNGs and compute an automated **Embedded OCR Scan-Noise Score** (`0.0–1.0`).
2. **Structured Vision-LLM Extraction (`Gemini 3.5 Flash` default + `Local OpenAI/LiteLLM` switch):** Extract both corrected Indonesian legal Markdown and typed `VisualElement` records (`garuda_emblem`, `letterhead`, `table`, `diagram_flowchart`, `signature_block`, `official_stamp`, `salinan_seal`) with normalized `[0..1000]` bounding boxes cropped into visual thumbnails.
3. **Zero-Hardcoded-Intent Reciprocal Rank Fusion (RRF):** Segment text along canonical Indonesian statutory boundaries (`Konsiderans`, `BAB`, `Bagian`, `Pasal`, `Ayat`, `Pengesahan`) plus dedicated `visual_artifact` chunks, fusing **LightRAG `aquery_data` Knowledge Graph**, **native multimodal image+text embeddings (`gemini-embedding-2`)**, and **Okapi BM25** via RRF ($k=60$).

## Consequences
- Dependency installation completes in `< 5 seconds` via `uv sync` with zero PyTorch/MinerU bloat.
- Switching between Google Gemini API and self-hosted local LLMs (`LiteLLM` / `vLLM` / `Ollama`) requires changing a single `.env` variable (`LLM_PROVIDER=local_openai`), with provider-scoped vector directories preventing embedding dimension collisions.

