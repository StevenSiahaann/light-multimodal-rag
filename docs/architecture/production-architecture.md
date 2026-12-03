# Deliverable B: Production Scaling & Deployment Architecture

![Production Scaling & Deployment Architecture](./production-architecture.svg)

This document specifies how **Light Multimodal Legal RAG** scales from a single-node Docker Compose deployment to a national-scale production platform indexing tens of thousands of scanned Indonesian statutory PDFs (JDIH BPK, Sekretariat Negara, Ministries, and Regional Governments).

---

## 1. Core Architectural Pillars

1. **CQRS Read/Write Separation (Decoupled Ingestion vs. Online Query):**
   - **Write Path (Scanned PDF Ingestion):** Compute-heavy operations (200–300 DPI `pypdfium2` rasterization, parallel Vision-LLM structured JSON extraction, bounding-box cropping, and LightRAG graph indexing) run asynchronously via `POST /api/v1/documents/*` (`202 Accepted` + `GET /api/v1/jobs/{job_id}`). In production, jobs flow through **Kafka / GCP PubSub** with a **Transactional Outbox** and **KEDA queue-lag autoscaling**.
   - **Read Path (Online Multimodal Query):** Stateless FastAPI pods behind Kubernetes **HPA** serve hybrid retrieval, persistent multi-turn chat sessions, and VLM-enhanced synthesis (`p95 < 2.2s`) completely isolated from batch ingestion spikes.

2. **Zero-Hardcoded-Intent 3-Channel Reciprocal Rank Fusion (RRF, $k=60$):**
   - Indonesian legal queries require exact statutory matching (`"Pasal 20"`, `"UU Nomor 25 Tahun 2009"`), cross-article semantic reasoning, and physical/visual authenticity checks (*Garuda emblem, promulgation signatures, wet institutional stamps, tables*).
   - Instead of brittle hardcoded intent keywords, three independent channels run in parallel and merge via RRF:
     1. **Native Multimodal Dense Retrieval** (`gemini-embedding-2` 768d unit-normalized vectors embedding both legal clauses and cropped visual PNGs in one unified space)
     2. **Okapi BM25 Lexical Retrieval** (exact statutory numbers, names, and terms)
     3. **LightRAG Structured Knowledge Graph (`aquery_data`)** with explicit `file_paths` provenance
   - A **page-level diversity cap** ($\le 2$ chunks/page) prevents multi-chunk pages from monopolizing `top_k`, and the top-3 retrieved scanned page PNGs are automatically attached to the VLM (*RAG-Anything* `aquery_vlm_enhanced` pattern).

3. **Clean Storage Evolution (Lightweight Local → Distributed Production):**
   - Because all storage sits behind `HybridKnowledgeIndexPort` and `DocumentRepositoryPort` (`apps/api/src/lex_rag/application/ports.py`), migrating from local `NanoVectorDB` + compressed NumPy `.npz` (`< 50k` chunks, `< 2ms` exact scan) to **PostgreSQL 16 + `pgvector` (HNSW) / Qdrant**, **Neo4j**, **Redis 7**, and **S3/GCS** requires swapping only the infrastructure adapters—zero domain or use-case rewrites.

4. **Cloud-to-On-Prem Sovereign Model Gateway:**
   - Through `MultimodalModelPort` (and **LiteLLM Router** in production), institutions can run **Google Gemini API** (`gemini-3.5-flash` / `gemini-3.1-flash-lite` with automatic `503/429` failover + `gemini-embedding-2`) or switch via a single environment variable (`LLM_PROVIDER=local_openai`) to an air-gapped **vLLM GPU cluster** (`Qwen2.5-VL` + `Qwen3-Embedding`) for full data sovereignty.

---

## 2. Production Sequence Flows (Async Ingestion & Multi-Turn Query)

```mermaid
sequenceDiagram
    autonumber
    actor Analyst as Legal Analyst / Client
    participant GW as API Gateway + WAF
    participant API as FastAPI Service (HPA)
    participant Obj as S3 / GCS Object Store
    participant Bus as Kafka / PubSub Outbox
    participant Worker as KEDA Raster + VLM Fleet
    participant Store as pgvector + BM25 + Neo4j + Sessions
    participant Router as LiteLLM Router (Gemini / vLLM)

    Note over Analyst,Router: A. Asynchronous Scanned PDF Ingestion (Write Path)
    Analyst->>GW: POST /api/v1/documents/upload (Idempotency-Key, async_mode=true)
    GW->>API: Forward Verified Request + W3C traceparent
    API->>Obj: Store Raw PDF (SHA-256 Content-Addressed)
    API->>Bus: Publish DocumentIngestRequested
    API-->>Analyst: HTTP 202 Accepted (job_id, trace_id)
    Bus->>Worker: Consume Page Batch (Page-Level SHA-256 Dedup)
    Worker->>Obj: Render 200 DPI Page PNGs & Normalized Visual Crops
    Worker->>Router: Parallel Vision-OCR Structured JSON Extraction (Auto-Failover)
    Worker->>Store: Upsert Stateful Lex-Hierarchy Clauses + Visual Vectors + Graph Edges

    Note over Analyst,Router: B. Multi-Turn VLM-Enhanced Query (Read Path)
    Analyst->>GW: POST /api/v1/query (session_id, OWASP LLM01 Guard)
    GW->>API: Forward Query
    API->>Store: Load Sliding-Window Session (Last 6 Turns) & Run 3-Channel RRF
    Store-->>API: Top-K Diverse Clauses + Visual Evidence Metadata + Graph Context
    API->>Obj: Fetch Top-3 Scanned Page PNGs
    API->>Router: Synthesize Grounded Answer (XML-Isolated Context + History + PNGs)
    Router-->>API: Cited Markdown Answer ([Pasal X - Hal. Y] + Visual Findings)
    API->>Store: Persist Turn to Session Memory
    API-->>Analyst: HTTP 200 { data, meta } + Clickable Page Citations
```

---

## 3. Autoscaling, Resilience, & Target SLOs

| Component | Autoscaling Policy | Resilience Pattern | Target SLO |
| :--- | :--- | :--- | :--- |
| **FastAPI Online Query Tier** | Kubernetes **HPA** (CPU 65% / RPS, 3–30 replicas multi-AZ) | `/livez` & `/readyz`, `SIGTERM` drain, Redis semantic cache (jittered TTL) | `p95 < 2.2s`, `99.95%` availability |
| **Rasterizer & VLM Worker Fleet** | **KEDA** scaled on Kafka/PubSub page queue lag (0–64 pods) | Page SHA-256 dedup, exponential backoff + full jitter, **Poison-Pill DLQ** | `>= 10,000` scanned pages/hour |
| **PostgreSQL 16 (`pgvector`) & Neo4j** | Primary + Read Replicas, PgBouncer pooling, partitioned HNSW | Continuous PITR (`RPO < 5m`), strict `3s` statement timeout, RLS tenancy | Hybrid retrieval `p95 < 120ms` |
| **LiteLLM Sovereign Gateway** | Regional quota balancing across Gemini & self-hosted vLLM | Rolling-window Circuit Breaker + automatic `503/429` model failover | Inference error rate `< 0.1%` |

---

## 4. Security & Governance (OWASP Web & LLM Top 10)

- **OWASP LLM01 (Prompt Injection):** Heuristic override filter + strict XML boundary isolation (`<retrieved_legal_context>`, `<conversation_history>`, `<untrusted_user_query>`).
- **OWASP LLM02 (Insecure Output Handling):** Placeholder-first Markdown parser + strict **`DOMPurify`** allowlist sanitization before DOM rendering.
- **OWASP LLM03 & A10 (RAG Poisoning & SSRF):** `%PDF-` magic-byte verification, upload size ceiling, SHA-256 checksums, JDIH HTTPS hostname allowlist, and private/cloud-metadata IP blocking (`169.254.169.254`, RFC 1918).
- **OWASP LLM04 & LLM06 (DoS & PII Disclosure):** Query length caps, sliding-window session truncation, token output caps, and automated NDJSON log scrubbing for API keys (`AIza`, `sk-`, `AQ.`, `Bearer`) and 16-digit Indonesian NIKs.
