# Light Multimodal Legal RAG (`light-multimodal-rag`)

A lightweight, production-grade **Multimodal Retrieval-Augmented Generation (RAG)** system designed to extract, index, and reason over **both visual and textual elements** in **scanned Indonesian legal PDFs** (JDIH regulations such as *Peraturan Presiden Nomor 76 Tahun 2013*).

---

## Why Multimodal Vision + Graph RAG for Indonesian Legal PDFs?

Official Indonesian statutory PDFs (*UU, PP, Perpres, Permen*) published on JDIH repositories are typically **full-page rasterized scans** with missing headers, visual authenticity seals, and corrupted legacy OCR layers.

Running a deterministic scan audit (`make eval`) on the sample document **[Perpres Nomor 76 Tahun 2013](https://peraturan.bpk.go.id/Download/262265/Perpres%2076%202013.pdf)** (14 scanned pages) reveals why text-only `pypdf` pipelines fail:

| Scanned Page | What Text-Only `pypdf.extract_text()` Sees | What `light-multimodal-rag` Extracts (Vision + Lex Parser) |
| :--- | :--- | :--- |
| **Page 1** | Starts abruptly at `"tclah ... 2. Undang-Undang Nomor 32 Tahun 2004"` — **completely drops** the Garuda emblem, regulation title, and *Menimbang* recitals. | Detects **`garuda_emblem`** (*Lambang Negara Garuda Pancasila*) + **`letterhead`** bounding boxes and reconstructs the full title & *Konsiderans*. |
| **Page 4** | Scrambled reading order & mangled words: `"pendayagunaan aparatur negLrmasi birokrasi, BAB II ... 11."` | Reconstructs clean *Pasal 1 angka 11* & *BAB II* in exact reading order. |
| **Page 13** | Mangled promulgation clause: `"Peraturan Presiden ini mulai bcrz pada tanggai diund:g~·-"` | Faithfully transcribes *Pasal 21* enactment, date (*5 Desember 2013*), and signatories (*Susilo Bambang Yudhoyono*, *Amir Syamsuddin*). |
| **Page 14** | Mangled signature & stamp: `",/. / ,:r1 Bistok-Suil bolon / Salinan sesuai dengan aslinya"` | Extracts **`official_stamp`** (wet seal of *Sekretariat Kabinet RI*) + **`signature_block`** (*Bistok Simbolon*, Deputi Bidang Polhukam) with cropped visual evidence. |

---

## Key Capabilities

1. **Dual-Track Multimodal Extraction (`pypdfium2` + Vision-LLM):**
   - Renders scanned PDF pages at 200 DPI into crisp PNGs, crops detected visual regions (`garuda_emblem`, `letterhead`, `table`, `diagram_flowchart`, `signature_block`, `official_stamp`, `salinan_seal`) using normalized `[0..1000]` bounding boxes, and transcribes clean Indonesian legal Markdown.
2. **Indonesian Lex-Aware Statutory Segmentation:**
   - Preserves canonical Indonesian legal hierarchy (`Konsiderans Menimbang/Mengingat` → `BAB` → `Bagian` → `Pasal` → `Ayat` → `Pengesahan`) alongside dedicated `visual_artifact` chunks.
3. **Tri-Modal Reciprocal Rank Fusion (`LightRAG aquery_data` + Native Multimodal Dense + BM25):**
   - Fuses **LightRAG** structured Knowledge Graph (`aquery_data` with `file_paths` provenance), **native multimodal image+text embeddings** (`gemini-embedding-2` in a single unified vector space with L2 normalization), and **Okapi BM25** via **Reciprocal Rank Fusion (RRF, $k=60$)** with **zero hardcoded intent keyword lists**, then attaches top-ranked scanned page PNGs directly to the VLM (*RAG-Anything* `aquery_vlm_enhanced` pattern).
4. **1-Line Provider Switch: Google Gemini (Default) ↔ Local LLM (`LiteLLM` / `vLLM` / `Ollama`):**
   - Configured out-of-the-box for **Google Gemini (`gemini-3.5-flash` + `gemini-embedding-2`)**, with built-in OpenAI-compatible adapter (`LLM_PROVIDER=local_openai`) supporting local self-hosted models (including self-signed SSL certificates) and provider-scoped vector directories.
5. **Tactile "Meja Baca JDIH" Web Studio (`apps/web`):**
   - React 19 + TypeScript + Tailwind CSS v4 split-pane legal workbench with **side-by-side scanned page inspection**, interactive bounding-box overlays, and a **VLM Clean Text vs. Corrupted Raw OCR** comparison view.

---

## Repository Structure

```text
light-multimodal-rag/
├── apps/
│   ├── api/                        # Python 3.12 Clean Architecture FastAPI Backend
│   │   ├── src/lex_rag/
│   │   │   ├── domain/             # Entities (LegalDocument, VisualElement, UUIDv7), Result<T,E>, Lex Parser
│   │   │   ├── application/        # Ports & Use-Cases (IngestScannedPdfUseCase, QueryMultimodalRagUseCase)
│   │   │   └── infrastructure/     # Gemini & Local OpenAI/LiteLLM adapters, LightRAG Hybrid Index, FastAPI HTTP
│   │   └── tests/                  # Pytest Arrange-Act-Assert (AAA) unit & integration test suite
│   └── web/                        # React 19 + Vite + Tailwind CSS v4 ("Meja Baca JDIH" Studio UI)
│       └── src/                    # Workspace RAG Chat, Side-by-Side Scan Inspector, Library, Graph Explorer
├── data/
│   └── samples/                    # Cached Perpres_76_2013.pdf + SHA-256 integrity metadata
├── docs/
│   ├── DESIGN.md                   # Tactile Solid-Surface UI Design System (Anti-Glassmorphism)
│   ├── architecture/
│   │   ├── production-architecture.svg # Deliverable B: High-Resolution Production Scaling Diagram
│   │   └── production-architecture.md  # Deliverable B: Deep-Dive Production Scaling & Security Spec
│   └── adr/
│       └── 0001-dual-track-vlm-and-lightrag-hybrid.md
├── scripts/
│   ├── download_sample.py          # SSRF-guarded downloader for Perpres 76 Tahun 2013
│   ├── cli_rag.py                  # Terminal CLI for ingestion, single queries, and interactive chat
│   ├── evaluate_pipeline.py        # Scan-noise audit & 6-case Multimodal Indonesian Legal QA benchmark
│   └── verify.sh                   # 5-Gate deterministic verification harness
├── docker-compose.yml              # Multi-container API + Web Studio stack
├── Makefile                        # Developer workflow shortcuts
└── .env.example                    # Configuration template (Gemini default + Local LLM option)
```

---

## Quick Start & Setup

### Prerequisites
- **Python 3.11–3.13** with [`uv`](https://docs.astral.sh/uv/) (`brew install uv`)
- **Node.js 20+** & `npm`
- *(Optional)* Docker & Docker Compose for containerized execution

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

Run the FastAPI backend and React Web Studio in two terminals:

```bash
# Terminal 1 — Start FastAPI server (reads API_PORT from .env, default 8000; Swagger at /api/docs)
make dev-api

# Terminal 2 — Start Meja Baca JDIH Web Studio (reads WEB_PORT from .env, default 5175)
make dev-web
```

Open `http://localhost:5175` (or your custom `WEB_PORT` in `.env`):
1. Go to **Pustaka Peraturan** and click **Ingest Perpres 76/2013** (or upload any scanned Indonesian legal PDF).
2. Switch to **Tanya Hukum & Scan** to ask statutory or visual questions.
3. Click any citation badge (`Hal.1`, `Hal.14`) to inspect the rendered scanned page, interactive visual bounding boxes, cropped seals/signatures, and the **VLM vs. Raw Corrupted OCR** diff tab.

### Mode 2: Command-Line Interface (`scripts/cli_rag.py`)

```bash
# 1. Ingest Perpres 76 Tahun 2013 into LightRAG + Visual Store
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

## Testing, Benchmark Evaluation, & Verification

```bash
# Run full 5-Gate Verification Suite (Secret scan, UI invariants, Ruff, Pytest, TypeScript, Vitest, Build)
make verify

# Run deterministic scan-corruption audit on Perpres_76_2013.pdf (no API key required)
make eval

# Run live 6-question Multimodal Benchmark (3 statutory Pasal cases + 3 visual/seal cases)
make eval-live
```

---

## Deliverable B: Production Scaling & Deployment Architecture

![Production Scaling & Deployment Architecture](./docs/architecture/production-architecture.svg)

For full architectural rationale—including **CQRS Read/Write separation**, **KEDA queue-driven GPU autoscaling**, **Dead-Letter Queue poison-pill quarantine**, **PostgreSQL 16 (`pgvector`) + BM25 + Neo4j hybrid indexing**, **Cloud-to-On-Prem sovereign LLM routing**, and **OWASP Web + LLM Top 10 controls**—see **[docs/architecture/production-architecture.md](./docs/architecture/production-architecture.md)**.

