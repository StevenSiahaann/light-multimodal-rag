# Light Multimodal Legal RAG (`light-multimodal-rag`)

> **Live Production Demo:** https://lightrag.lewie.co (pre-indexed with *Peraturan Presiden Nomor 76 Tahun 2013* — 14 scanned pages, 56 legal & visual chunks, 26 cropped visual artifacts)

A lightweight, production-grade **Multimodal Retrieval-Augmented Generation (RAG)** system that extracts, indexes, and reasons over **both visual and textual elements** in **scanned Indonesian legal PDFs** (JDIH regulations such as *Peraturan Presiden Nomor 76 Tahun 2013*). Inspired by [RAG-Anything](https://github.com/HKUDS/RAG-Anything) and built on [LightRAG](https://github.com/HKUDS/LightRAG), engineered with Clean Architecture, zero hardcoded intent routing, persistent multi-turn chat memory, and a 1-line switch between **Google Gemini API** and **self-hosted Local LLMs**.

---

## Why Multimodal Vision + Graph RAG for Scanned Indonesian Legal PDFs?

Official Indonesian statutory PDFs (*UU, PP, Perpres, Permen*) hosted on JDIH portals are predominantly **full-page rasterized scans** with missing headers, visual authenticity seals, and heavily corrupted legacy OCR layers.

Running our deterministic scan audit (`make eval`) on the sample document **[Perpres Nomor 76 Tahun 2013](https://peraturan.bpk.go.id/Download/262265/Perpres%2076%202013.pdf)** (14 scanned pages) proves why text-only `pypdf` pipelines fail:

| Scanned Page | What Text-Only `pypdf.extract_text()` Sees | What `light-multimodal-rag` Extracts (Vision + Lex Parser) |
| :--- | :--- | :--- |
| **Page 1** | Starts abruptly at `"tclah ... 2. Undang-Undang Nomor 32 Tahun 2004"` — **completely drops** the Garuda emblem, regulation title, and *Menimbang* recitals. | Detects **`garuda_emblem`** + **`letterhead`** bounding boxes (`0..1000`), crops PNG thumbnails, and reconstructs the full title & *Konsiderans*. |
| **Page 4** | Scrambled reading order & mangled words: `"pendayagunaan aparatur negLrmasi birokrasi, BAB II ... 11."` | Reconstructs clean *Pasal 1 angka 11* (with cross-page `Pasal 1` carry-over) & *BAB II* in exact reading order. |
| **Page 13** | Mangled promulgation clause: `"Peraturan Presiden ini mulai bcrz pada tanggai diund:g~·-"` | Faithfully transcribes *Pasal 20–21* transitional & enactment rules without OCR typos. |
| **Page 14** | Mangled signature & stamp: `",/. / ,:r1 Bistok-Suil bolon / Salinan sesuai dengan aslinya"` | Extracts **`signature_block`** (*Presiden Susilo Bambang Yudhoyono*, *Menkumham Amir Syamsudin*), **`salinan_seal`** (*Bistok Simbolon*), and **`official_stamp`** (*Sekretariat Kabinet RI*) with cropped visual evidence. |

---

## Key Capabilities

1. **Dual-Track Multimodal Extraction (`pypdfium2` + Structured Vision-LLM):**
   - Renders scanned PDF pages at 200 DPI, computes embedded OCR scan-noise scores, extracts clean Indonesian legal Markdown via Structured JSON Vision-OCR, and crops detected visual regions (`garuda_emblem`, `letterhead`, `table`, `diagram_flowchart`, `signature_block`, `official_stamp`, `salinan_seal`) using normalized `[0..1000]` bounding boxes.
2. **Stateful Indonesian Lex-Aware Chunking:**
   - Preserves canonical Indonesian statutory hierarchy (`Konsiderans` → `BAB` → `Bagian` → `Pasal` → `Ayat` → `Pengesahan`) with **cross-page `current_pasal` carry-over** (so long articles spanning multiple pages retain exact statutory metadata) plus first-class `visual_artifact` chunks.
3. **Zero-Hardcoded-Intent 3-Channel Reciprocal Rank Fusion (RRF, $k=60$):**
   - Fuses **Native Multimodal Dense Embeddings** (`gemini-embedding-2` 768d unit-normalized text + cropped image PNGs in one vector space), **Okapi BM25** (exact statutory numbers & names), and **LightRAG Structured Knowledge Graph (`aquery_data`)** with a **page-level diversity cap** ($\le 2$ chunks/page), then automatically attaches the top-3 retrieved scanned page PNGs to the VLM (*RAG-Anything* `aquery_vlm_enhanced` pattern).
4. **Persistent Multi-Turn Chat Memory & Async Ingestion Jobs:**
   - Server-side durable chat sessions (`GET/DELETE /api/v1/sessions`) with 6-turn sliding-window memory, XML boundary isolation (`OWASP LLM01`), and follow-up retrieval enrichment.
   - Non-blocking `202 Accepted` ingestion jobs (`GET /api/v1/jobs/{job_id}`) with real-time per-page progress tracking and `Idempotency-Key` replay safety.
5. **1-Line Provider Switch: Google Gemini (Default) ↔ Local LLM (`LiteLLM` / `vLLM` / `Ollama`):**
   - Default configured for **Google Gemini** (`gemini-3.5-flash` / `gemini-3.1-flash-lite` with automatic `503/429` failover + `gemini-embedding-2`), with built-in OpenAI-compatible adapter (`LLM_PROVIDER=local_openai`, supporting self-signed SSL) and provider-scoped index directories (`<provider>_<dim>`).
6. **Tactile "Meja Baca JDIH" Web Studio (`apps/web`):**
   - React 19 + TypeScript + Tailwind CSS v4 split-pane legal workbench featuring sanitized Markdown rendering (`DOMPurify`), left-rail persistent chat history, **side-by-side scanned page inspection** with interactive bounding-box overlays, and a **VLM Clean Text vs. Raw Corrupted OCR** diff tab.

---

## Repository Structure

```text
light-multimodal-rag/
├── apps/
│   ├── api/                        # Python 3.12 Clean Architecture FastAPI Backend
│   │   ├── src/lex_rag/
│   │   │   ├── domain/             # Entities (LegalDocument, VisualElement, UUIDv7), Result<T,E>, Stateful Lex Parser
│   │   │   ├── application/        # Ports & Use-Cases (IngestScannedPdfUseCase, QueryMultimodalRagUseCase)
│   │   │   └── infrastructure/     # Gemini & Local OpenAI adapters, LightRAG 3-Channel RRF Index, FastAPI HTTP
│   │   └── tests/                  # Pytest Arrange-Act-Assert (AAA) unit & integration suite (13 tests)
│   └── web/                        # React 19 + Vite + Tailwind CSS v4 ("Meja Baca JDIH" Studio UI)
│       └── src/                    # Workspace Chat, Left-Rail Session Memory, Scanned Page Inspector, Library, Graph
├── data/
│   └── samples/                    # Cached Perpres_76_2013.pdf + SHA-256 integrity metadata
├── docs/
│   ├── architecture/
│   │   ├── production-architecture.svg # Deliverable B: High-Resolution Production Scaling Diagram
│   │   └── production-architecture.md  # Deliverable B: Deep-Dive Production Scaling, Capacity & Security Spec
│   └── adr/
│       ├── 0001-dual-track-vlm-and-lightrag-hybrid.md
│       ├── 0002-zero-hardcoded-intent-rrf-and-vector-store-evolution.md
│       └── 0003-persistent-sliding-window-chat-memory-and-async-ingestion.md
├── scripts/
│   ├── download_sample.py          # SSRF-guarded downloader for Perpres 76 Tahun 2013
│   ├── cli_rag.py                  # Terminal CLI for ingestion, single queries, and interactive chat
│   ├── evaluate_pipeline.py        # Scan-noise audit & 6-case Multimodal Indonesian Legal QA benchmark
│   └── verify.sh                   # 5-Gate deterministic verification harness
├── docker-compose.yml              # Local development stack (API + Web Studio)
├── docker-compose.prod.yml         # Hardened non-root production Compose stack
├── Makefile                        # Developer workflow shortcuts (reads ports dynamically from .env)
└── .env.example                    # Configuration template (Gemini default + Local LLM option)
```

---

## Quick Start & Setup

### Prerequisites
- **Python 3.11–3.13** with [`uv`](https://docs.astral.sh/uv/) (`brew install uv`)
- **Node.js 20+** & `npm`
- *(Optional)* Docker & Docker Compose

### 1. Install Dependencies & Download Sample PDF

```bash
# Install backend (.venv in <5s) and frontend packages
make setup

# Download & verify Perpres 76 Tahun 2013 sample PDF (cached in data/samples/)
make download-sample
```

### 2. Configure `.env` (Gemini Default or Local LLM)

```bash
cp .env.example .env
```

**Option A — Google Gemini API (Default):**
Set `GEMINI_API_KEY` in `.env` (obtain a key from [Google AI Studio](https://aistudio.google.com/apikey)):
```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-gemini-api-key
GEMINI_LLM_MODEL=gemini-3.5-flash
GEMINI_VISION_MODEL=gemini-3.5-flash
GEMINI_FALLBACK_MODEL=gemini-3.1-flash-lite
GEMINI_EMBEDDING_MODEL=gemini-embedding-2
GEMINI_EMBEDDING_DIM=768
```

**Option B — Local LLM (`LiteLLM` / `vLLM` / `Ollama`):**
Switch `LLM_PROVIDER=local_openai` in `.env`:
```env
LLM_PROVIDER=local_openai
LOCAL_LLM_BASE_URL=https://192.168.178.170:4000/v1
LOCAL_LLM_API_KEY=sk-local-litellm-key
LOCAL_LLM_MODEL=llm-fast
LOCAL_VISION_MODEL=qwen2.5-vl-7b-instruct
LOCAL_EMBEDDING_MODEL=qwen3-embedding
LOCAL_EMBEDDING_DIM=1024
LOCAL_LLM_VERIFY_SSL=false
```

---

## Running the Multimodal RAG Pipeline

### Mode 1: Full Interactive Web Studio (Recommended)

```bash
# Terminal 1 — Start FastAPI server (reads API_PORT from .env, default 8000; Swagger at /api/docs)
make dev-api

# Terminal 2 — Start Meja Baca JDIH Web Studio (reads WEB_PORT from .env, default 5175)
make dev-web
```

Open `http://localhost:5175` (or your custom `WEB_PORT` in `.env`):
1. Go to **Pustaka Peraturan** and click **Ingest Perpres 76/2013** (or upload any scanned Indonesian legal PDF) to watch real-time per-page extraction progress.
2. Switch to **Tanya Hukum & Scan** to ask statutory or visual questions, with multi-turn session history persisted in the left rail.
3. Click any citation badge (`Hal.1`, `Hal.5`, `Hal.14`) to inspect the rendered scanned page, interactive visual bounding boxes, cropped seals/signatures, and the **VLM vs. Raw Corrupted OCR** diff tab.

### Mode 2: Command-Line Interface (`scripts/cli_rag.py`)

```bash
# 1. Ingest Perpres 76 Tahun 2013 into LightRAG + Multimodal Vector Store
make ingest-sample

# 2. Run a single multimodal query (VLM-enhanced + citations)
apps/api/.venv/bin/python scripts/cli_rag.py \
  --query "Siapa pejabat yang mengesahkan salinan pada Halaman 14 beserta stempel instansinya, dan apa kewajiban penyelenggara pada Pasal 3?"

# 3. Launch interactive terminal chat
make chat
```

### Mode 3: Docker Compose

```bash
docker compose up --build
```
- Web Studio: `http://localhost:5175` (override via `WEB_PORT` in `.env`)
- FastAPI OpenAPI Docs: `http://localhost:8000/api/docs` (override via `API_PORT` in `.env`)

---

## Testing, Benchmark Results, & Verification

```bash
# Run full 5-Gate Verification Suite (Secret scan, UI invariants, Ruff, 13 Pytest, tsc, 3 Vitest, Build)
make verify

# Run deterministic scan-corruption audit on Perpres_76_2013.pdf (offline, no API key required)
make eval

# Run live 6-question Multimodal Benchmark (3 statutory Pasal cases + 3 visual/seal cases)
make eval-live
```

### Verified Extraction & Benchmark Summary (`Perpres_76_2013.pdf`)
- **Vision-LLM Extraction:** `14/14` pages extracted (`status: READY`), **56 structured clauses**, **26 cropped visual artifacts** (Garuda emblems, Presidential letterheads, Presidential & Menkumham signature blocks, *Salinan Sesuai Aslinya*, and *Sekretariat Kabinet* wet stamp), plus **48 nodes & 49 edges** in the LightRAG Knowledge Graph.
- **3-Channel RRF Retrieval (Zero Hardcoded Intent):** **3/3 (100%)** page recall across all visual/seal/promulgation benchmark cases (`VISION-01`, `VISION-02`, `VISION-03`), automatically attaching the matching scanned page PNGs to the VLM.
- **Automated Verification (`make verify`):** `13/13` backend Pytest AAA tests passed (including async `202` jobs, `Idempotency-Key` replay, OWASP LLM01/A10 guards, cross-page `Pasal` carry-over, and persistent chat memory), `3/3` frontend Vitest tests passed, `0` Ruff / TypeScript errors.

---

## Deliverable B: Production Scaling & Deployment Architecture

![Production Scaling & Deployment Architecture](./docs/architecture/production-architecture.svg)

For full architectural rationale—including **CQRS Read/Write separation**, **KEDA queue-driven GPU autoscaling**, **Dead-Letter Queue poison-pill quarantine**, **PostgreSQL 16 (`pgvector`) + BM25 + Neo4j hybrid indexing**, **Cloud-to-On-Prem sovereign LLM routing**, and **OWASP Web + LLM Top 10 controls**—see:
- **[docs/architecture/production-architecture.md](./docs/architecture/production-architecture.md)**
- **[ADR 0001](./docs/adr/0001-dual-track-vlm-and-lightrag-hybrid.md)** — Dual-Track Vision-OCR & LightRAG Hybrid Graph
- **[ADR 0002](./docs/adr/0002-zero-hardcoded-intent-rrf-and-vector-store-evolution.md)** — Zero-Hardcoded-Intent 3-Channel RRF & Vector Store Evolution
- **[ADR 0003](./docs/adr/0003-persistent-sliding-window-chat-memory-and-async-ingestion.md)** — Persistent Sliding-Window Chat Memory, Async Jobs & Model Failover
