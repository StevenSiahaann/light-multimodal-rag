# Deliverable B: Production Scaling & Deployment Architecture

![Production Scaling Architecture](./production-architecture.svg)

Dokumen ini menjelaskan rancangan arsitektur produksi dari **Light Multimodal Legal RAG** ketika ditingkatkan skalanya dari prototipe monorepo menjadi sistem nasional pemrosesan ratusan ribu dokumen hukum hasil scan (*JDIH BPK, Sekretariat Negara, Kementerian, dan Pemerintah Daerah*).

---

## 1. Prinsip Arsitektur Utama

1. **Pemisahan Jalur Tulis vs Jalur Baca (CQRS Multimodal):**
   - **Jalur Tulis (*Ingestion Path*)** bersifat berat pada komputasi CPU/GPU (rasterisasi 200–300 DPI + ekstraksi Vision-LLM per halaman + konstruksi Knowledge Graph). Jalur ini dipisahkan sepenuhnya melalui **Event Stream (Kafka / Google Cloud Pub/Sub)** dengan pola **Transactional Outbox** dan penskalaan otomatis berbasis panjang antrean (**KEDA**).
   - **Jalur Baca (*Online Query Path*)** berjalan pada **Stateless FastAPI Pods (Kubernetes HPA)** yang bebas blokir sehingga lonjakan unggahan ribuan PDF tidak pernah meningkatkan latensi tanya-jawab pengguna (`p95 < 2.2 detik`).
2. **Pencarian Tiga-Kanal Hibrida (*Tri-Modal Retrieval Fusion*):**
   - Dokumen hukum Indonesia menuntut **ketepatan leksikal eksak** (mis. `"Pasal 12 ayat (1)"`, `"UU Nomor 25 Tahun 2009"`, `"Lembaran Negara Nomor 191"`), **pemahaman semantik lintas-istilah**, relasi antar-peraturan (**Knowledge Graph**: *mengingat, mengubah, mencabut*), serta **atribut visual fisik** (*kop Garuda, stempel Sekretariat Kabinet, tanda tangan pejabat, tabel lampiran*).
   - Di lingkungan produksi, ketiganya digabungkan melalui **Dense HNSW (`pgvector` / Qdrant)** + **BM25 Sparse Index** + **Neo4j / PostgreSQL Graph** + **Cross-Encoder Reranker (`bge-reranker-v2-m3`)**.
3. **Kedaulatan Data (*Cloud-to-On-Prem Sovereign Switch*):**
   - Melalui **LiteLLM Inference Gateway**, instansi dapat menggunakan **Google Gemini API (`gemini-3.5-flash` + `gemini-embedding-2`)** pada fase awal/cloud maupun beralih ke **klaster GPU lokal (`vLLM` dengan `Qwen2.5-VL` + `Qwen3-Embedding`)** di pusat data dalam negeri (*air-gapped*) cukup melalui konfigurasi environment tanpa mengubah kode aplikasi.

---

## 2. Alur Sekuens Produksi (Ingestion & Online Query)

```mermaid
sequenceDiagram
    autonumber
    actor Analyst as Legal Analyst / Client
    participant GW as API Gateway + WAF
    participant API as FastAPI Service
    participant Obj as S3 / GCS Object Store
    participant Bus as Kafka / PubSub Queue
    participant Worker as KEDA Raster + VLM Worker
    participant Store as pgvector + BM25 + Neo4j
    participant Router as LiteLLM Router (Gemini / vLLM)

    Note over Analyst,Router: A. Asynchronous Scanned PDF Ingestion (Write Path)
    Analyst->>GW: POST /api/v1/documents/upload (Idempotency-Key)
    GW->>API: Forward Verified Request + W3C traceparent
    API->>Obj: Store Raw PDF (SHA-256 Content-Addressed)
    API->>Bus: Publish DocumentIngestRequested (Transactional Outbox)
    API-->>Analyst: HTTP 202 Accepted (job_id, trace_id)
    Bus->>Worker: Consume Page Batch
    Worker->>Obj: Render 200 DPI Page PNGs & Visual BBox Crops
    Worker->>Router: Parallel Vision-OCR Structured Extraction
    Worker->>Store: Upsert Indonesian Lex Clauses + Visual Artifacts + Graph Edges

    Note over Analyst,Router: B. Low-Latency VLM-Enhanced Legal Query (Read Path)
    Analyst->>GW: POST /api/v1/query (OWASP LLM01 Checked)
    GW->>API: Forward Query
    API->>Store: Parallel Hybrid Search (Dense Vector + Pasal BM25 + Graph)
    Store-->>API: Top-K Ranked Clauses + Visual Evidence Metadata
    API->>Obj: Fetch Top-3 Scanned Page PNGs / Visual Crops
    API->>Router: Synthesize Grounded Answer (<retrieved_legal_context> + PNGs)
    Router-->>API: Cited Answer ([Pasal X - Hal. Y] + Visual Findings)
    API-->>Analyst: HTTP 200 { data, meta } + Clickable Page Citations
```

---

## 3. Strategi Penskalaan, Ketahanan, & Estimasi Kapasitas

| Komponen | Strategi Autoscaling | Mekanisme Resiliensi | Target SLO |
| :--- | :--- | :--- | :--- |
| **FastAPI Online Query Tier** | Kubernetes **HPA** (CPU 65% / RPS) — 3 s.d. 30 replika lintas *Availability Zone*. | `/livez` & `/readyz` probes, `SIGTERM` *connection draining*, Redis semantic cache (TTL *jitter*). | Latensi `p95 < 2.2s`, Availability `99.95%` |
| **Rasterizer & VLM Worker Fleet** | **KEDA** berdasarkan *consumer lag* topik halaman PDF (0 s.d. 64 worker). | *Page-level SHA-256 deduplication*, *Exponential Backoff + Full Jitter* (maks. 5 percobaan), **Dead-Letter Queue (DLQ)** untuk halaman korup. | Throughput `>= 10.000` halaman scan/jam |
| **PostgreSQL 16 (`pgvector`) & Neo4j** | Primary + *Read Replicas* dengan *PgBouncer connection pooling* & partisi indeks HNSW per jenis peraturan. | Backup PITR berkelanjutan (`RPO < 5 menit`), *statement timeout* ketat (`3.000 ms`). | Latensi retrieval hibrida `p95 < 120 ms` |
| **LiteLLM Inference Gateway** | *Multi-endpoint load balancing* antara kuota regional Gemini / klaster GPU `vLLM` multi-node. | *Rolling-Window Circuit Breaker* otomatis mengalihkan trafik ke *fallback model* saat terjadi `429`/`503`. | Error rate inferensi `< 0.1%` |

---

## 4. Keamanan & Tata Kelola Produksi (OWASP Web & LLM Top 10)

- **OWASP LLM01 (Prompt Injection):** Isolasi ketat *system instruction* dari kueri pengguna menggunakan pembatas XML `<untrusted_user_query>` dan `<retrieved_legal_context>`, ditambah detektor heuristik injeksi instruksi.
- **OWASP LLM02 (Insecure Output Handling):** Sanitasi `DOMPurify` pada sisi klien sebelum merender kutipan dan format jawaban LLM ke DOM.
- **OWASP LLM03 & A10 (RAG Poisoning & SSRF):** Validasi tanda tangan biner `%PDF-`, batas ukuran unggahan, *checksum* SHA-256, dan *allowlist* domain resmi JDIH (`peraturan.bpk.go.id`, `jdih.setneg.go.id`, `peraturan.go.id`) disertai pemblokiran alamat IP privat/metadata cloud (`169.254.169.254`, RFC 1918).
- **OWASP LLM06 (Sensitive Data Disclosure):** Penyensoran otomatis kunci rahasia dan 16-digit NIK pada log terstruktur NDJSON ber-korelasi `trace_id`.

